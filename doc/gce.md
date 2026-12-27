# Deploy Marketplace to a single GCE VM

This runbook provisions the Marketplace verification environment on one Google
Compute Engine VM. It assumes an Ubuntu 24.04 LTS VM and the repository
`Darwin-Che/marketplace`.

For development on your own computer, see [the local development guide](local-dev.md).

Shared configuration is fixed in `compose.yaml`; VM-specific behavior lives
in `compose.remote.yaml`. Compose reads the hostname,
database password, sign-in settings and search overrides from the protected
`/etc/marketplace/remote.env` file. Image versions, database name and username,
and the internal backend URL are fixed in Compose.

The backend receives PostgreSQL connection settings from Compose. Its
`PGPASSWORD` reuses `POSTGRES_PASSWORD` from the remote environment file;
no additional secret is required. Listing endpoints read PostgreSQL directly.
An unseeded database returns an empty listing page. Demo seeds remain explicit
one-off commands and are not run by deployment. Connection verification uses
`python -m app.db` inside the backend.

The remote stack currently contains:

- a Next.js frontend at `/`
- the `marketplace` FastAPI backend serving `/api/*`, with a diagnostic endpoint
  at `/api/hello` and docs at `/api/docs`
- Caddy on public ports 80 and 443
- Dozzle at `/ops/`, behind Caddy and password authentication
- PostgreSQL 17 with pg_search and pgvector on a persistent volume, published on TCP port 15432
- MiniLM served by `embeddings` on the backend network only

Back up the database before changing images. The initial deployment downloads
model weights into the `search_models` volume. Check disk and memory capacity
before rolling out. The API serves keyword results while vectors are pending.
See [listing search](local-dev.md#listing-search) for architecture selection,
configuration and checks.

External database clients connect to `VM_PUBLIC_IP:15432`. Containers continue
to connect to `postgres:5432` on the backend Docker network.

## How the deployment pipeline works

```text
developer branch
      |
      | git push origin HEAD:deploy
      v
GitHub deploy branch
      |
      | systemd timer polls about every two minutes
      v
/opt/marketplace/repository on the VM
      |
      | scripts/reconcile-remote.sh
      v
Docker Compose: Next.js + FastAPI + Caddy + Dozzle + PostgreSQL + MiniLM

04:17 America/New_York every day:
GitHub Actions force-resets deploy to main
```

The timer runs `scripts/reconcile-remote.sh` as the dedicated `marketplace`
Linux user. The script:

1. takes a lock so two deployments cannot overlap;
2. fetches `origin/deploy`;
3. hard-resets the dedicated VM checkout to that commit when it changed;
4. detects changes to `/etc/marketplace/remote.env`;
5. validates the merged Compose configuration;
6. pulls service images and builds the new application images when the commit,
   environment, or deployment strategy changed;
7. ensures PostgreSQL is running and healthy;
8. runs `alembic upgrade head` in a one-off container from the newly built
   backend image when a deployment change is detected;
9. recreates the application services for a changed deployment and waits for
   their health checks; and
10. records the successfully deployed Git, environment, and strategy state.

It also runs Compose against unchanged revisions. This repairs a container that
was stopped or removed manually without restarting healthy containers. Unchanged
polls do not rebuild images or run migration containers. PostgreSQL is updated
only when its image or configuration requires recreation; it is not force-recreated
with the application after migrations. Named volumes, including PostgreSQL data
and Caddy's TLS state, are preserved. Updating application containers briefly
interrupts their services.

The entrypoint remains `scripts/reconcile-remote.sh`, used by the existing
systemd service. Its helpers live in `scripts/remote`:

| File | Responsibility |
| --- | --- |
| `common.sh` | Configuration, prerequisites, logging, and deployment lock |
| `state.sh` | Fetch desired revision, detect changes, and record successful state |
| `deploy.sh` | Compose commands, image preparation, database readiness, migrations, and application startup |

Deployment helpers are loaded after checkout so their behavior comes from the
desired revision. Strategy version `3` ensures an installation using the older
deployment sequence performs the migration stage on its next changed reconciliation.

Migration failures stop deployment before application replacement and before any
success markers are updated. Application health failures also leave success
markers unchanged. A migration that succeeds remains applied even if a later
deployment step fails. Keep schema changes compatible with the application
version that is still running; database downgrades are not automatic.

Run `make test-deploy` locally to check orchestration, failure handling, state
tracking, and concurrent-run locking with stubbed commands. These tests do not
contact GitHub or Docker. `.github/workflows/deployment-checks.yaml` runs them
and shell syntax checks on pushes and pull requests.

## 1. Prepare GitHub

The repository needs both `main` and `deploy` branches. Create `deploy` once if
it does not exist:

```sh
git fetch origin
git push origin origin/main:refs/heads/deploy
```

The workflow in `.github/workflows/reset-deploy.yaml` force-resets `deploy` to
`main` every day at 04:17 in `America/New_York`. It can also be run manually
from **GitHub > Actions > Reset deploy to main > Run workflow**.

Check these repository settings:

1. Under **Settings > Actions > General > Workflow permissions**, allow the
   workflow to write repository contents.
2. If `deploy` has a ruleset or branch protection rule, allow force pushes by
   this workflow. Keep `main` protected.
3. Keep `.github/workflows/reset-deploy.yaml` on `main`; scheduled workflows run
   from the default branch.

Do not store VM secrets in GitHub or in this repository. This deployment reads
them only from `/etc/marketplace/remote.env` on the VM.

## 2. Create or configure the GCE VM

Recommended starting configuration:

| Setting | Value |
| --- | --- |
| Name | `marketplace-staging` |
| OS | Ubuntu 24.04 LTS, x86-64 |
| Machine | `e2-medium` |
| Boot disk | At least 30 GB balanced persistent disk |
| Network tag | `marketplace-web` |
| External IPv4 | Static |

`e2-small` can work for a very light stack, but PostgreSQL, Docker image pulls,
and builds leave little memory headroom. Resize the VM if it begins swapping or
containers are killed for lack of memory.

### Reserve a static external IPv4 address

Keep the address stable so the DuckDNS hostname continues to point to this VM.
The TLS certificate identifies the hostname, rather than the IP address.

For an existing VM, open **VPC network > IP addresses > External IP addresses**
in Google Cloud Console and promote its ephemeral address to **Static**. Keep
the address in the same region as the VM.

For a new VM, reserve a regional address first and select it under the VM's
network interface when creating the VM. The equivalent `gcloud` commands are:

```sh
gcloud compute addresses create marketplace-staging-ip \
  --region=us-central1

gcloud compute addresses describe marketplace-staging-ip \
  --region=us-central1 \
  --format='value(address)'
```

Replace the example region with the VM's region. Record the resulting address
as `VM_PUBLIC_IP`; it is used in later steps.

### Configure the firewall

Allow these inbound ports to VMs with the `marketplace-web` network tag:

| Protocol | Port | Purpose |
| --- | --- | --- |
| TCP | 80 | HTTP redirect and ACME validation |
| TCP | 443 | HTTPS and ACME validation |
| UDP | 443 | HTTP/3; optional |

For the default VPC, this command creates the rule:

```sh
gcloud compute firewall-rules create marketplace-web-ingress \
  --network=default \
  --direction=INGRESS \
  --action=ALLOW \
  --rules=tcp:80,tcp:443,udp:443 \
  --source-ranges=0.0.0.0/0 \
  --target-tags=marketplace-web
```

If the VM already exists, attach the target tag to it:

```sh
gcloud compute instances add-tags marketplace-staging \
  --zone=us-central1-a \
  --tags=marketplace-web
```

Replace the example zone with the VM's zone.

Allow public database access on the published host port with a separate rule:

```sh
gcloud compute firewall-rules create marketplace-postgres-ingress \
  --network=default \
  --direction=INGRESS \
  --action=ALLOW \
  --rules=tcp:15432 \
  --source-ranges=0.0.0.0/0 \
  --target-tags=marketplace-web
```

PostgreSQL still listens on port 5432 inside its container; the host publishes
it as 15432. Do not open host port 5432, Dozzle port 8080, or Caddy's admin port 2019.
Restrict SSH to trusted source addresses or use Google Cloud IAP instead of
opening port 22 to the whole internet.

## 3. Install host dependencies

SSH into the VM. The following installation uses Docker's official Ubuntu APT
repository rather than Ubuntu's older `docker.io` package:

```sh
sudo apt-get update
sudo apt-get install -y \
  ca-certificates \
  curl \
  git \
  make \
  openssh-client \
  openssl \
  util-linux

sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
  -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc

sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF

sudo apt-get update
sudo apt-get install -y \
  docker-ce \
  docker-ce-cli \
  containerd.io \
  docker-buildx-plugin \
  docker-compose-plugin

sudo systemctl enable --now docker
sudo docker run --rm hello-world
docker compose version
```

If the VM already has conflicting Docker packages, follow Docker's official
uninstallation instructions before installing the packages above. Do not
delete `/var/lib/docker` on an existing deployment; it contains the named
volumes, including the PostgreSQL data.

## 4. Create the deployment user

Create a non-login-purpose account for reconciliation and give it access to
Docker:

```sh
sudo useradd \
  --system \
  --create-home \
  --home-dir /home/marketplace \
  --shell /bin/bash \
  marketplace

sudo usermod -aG docker marketplace

sudo install -d \
  -m 0755 \
  -o marketplace \
  -g marketplace \
  /opt/marketplace

sudo install -d \
  -m 0700 \
  -o marketplace \
  -g marketplace \
  /home/marketplace/.ssh
```

Membership in the `docker` group is effectively root access. Do not add normal
application users to it.

## 5. Add a read-only GitHub deploy key

Generate a key owned by the deployment user:

```sh
sudo -u marketplace ssh-keygen \
  -t ed25519 \
  -C marketplace-staging \
  -N "" \
  -f /home/marketplace/.ssh/id_ed25519

sudo cat /home/marketplace/.ssh/id_ed25519.pub
```

In GitHub, open **Repository > Settings > Deploy keys > Add deploy key**:

- use a recognizable title such as `marketplace-staging`;
- paste the public key printed above; and
- leave **Allow write access** unchecked.

Prime the GitHub host key and test access:

```sh
sudo -u marketplace ssh -T git@github.com
```

Confirm GitHub's host fingerprint before answering `yes`. A successful deploy
key test says authentication succeeded but shell access is unavailable; that
command can still return exit status 1.

Clone the remote deployment branch:

```sh
sudo -u marketplace git clone \
  --branch deploy \
  --single-branch \
  git@github.com:Darwin-Che/marketplace.git \
  /opt/marketplace/repository
```

Verify that the deployment script is executable:

```sh
sudo -u marketplace test -x \
  /opt/marketplace/repository/scripts/reconcile-remote.sh
```

## 6. Create the remote environment file

Create the configuration directory and copy the tracked template:

```sh
sudo install -d \
  -m 0750 \
  -o marketplace \
  -g marketplace \
  /etc/marketplace

sudo install \
  -m 0600 \
  -o marketplace \
  -g marketplace \
  /opt/marketplace/repository/remote.env.example \
  /etc/marketplace/remote.env
```

Generate a database password, then edit the file:

```sh
openssl rand -hex 32
sudoedit /etc/marketplace/remote.env
```

Set these two values; other service settings are fixed in the Compose files:

```dotenv
CADDY_PUBLIC_ADDRESS=flagcampmarketplace.duckdns.org
POSTGRES_PASSWORD=PASTE_THE_GENERATED_PASSWORD
```

Set the DuckDNS hostname's IPv4 address to `VM_PUBLIC_IP` in the DuckDNS dashboard.
Use the hostname without `http://`, `https://`, a path, or a port. Service image
versions are fixed in `compose.yaml`; update them there when intentionally upgrading.

Verify the permissions:

```sh
sudo stat -c '%U:%G %a %n' /etc/marketplace/remote.env
```

The expected result is:

```text
marketplace:marketplace 600 /etc/marketplace/remote.env
```

This simple secret model is appropriate for the current single-VM verification
environment: the file stays off Git and is readable only by the deployment
user. Anyone with root or Docker access can still retrieve container secrets.

Changing `POSTGRES_PASSWORD` later does not change the password already stored
inside an initialized PostgreSQL volume. Rotate it in PostgreSQL as well before
updating the environment file.

## 7. Create the Dozzle administrator

Generate Dozzle's password file without putting the password in shell history:

```sh
read -r -s -p "Dozzle admin password: " DOZZLE_ADMIN_PASSWORD
echo

sudo docker run --rm amir20/dozzle:v11.4.3 \
  generate admin \
  --password "${DOZZLE_ADMIN_PASSWORD}" \
  --name "Marketplace Admin" \
  | sudo tee /etc/marketplace/dozzle-users.yml >/dev/null

unset DOZZLE_ADMIN_PASSWORD
sudo chown marketplace:marketplace /etc/marketplace/dozzle-users.yml
sudo chmod 0600 /etc/marketplace/dozzle-users.yml
```

The remote Compose configuration refuses to start if this file is missing.
Generate it again to replace the administrator password.

## 8. Install and start the systemd reconciler

Install the units from the repository:

```sh
cd /opt/marketplace/repository

sudo install -m 0644 \
  deploy/systemd/marketplace-reconcile.service \
  /etc/systemd/system/marketplace-reconcile.service

sudo install -m 0644 \
  deploy/systemd/marketplace-reconcile.timer \
  /etc/systemd/system/marketplace-reconcile.timer

sudo systemctl daemon-reload
sudo systemctl enable --now marketplace-reconcile.timer
sudo systemctl start marketplace-reconcile.service
```

The oneshot service runs as `marketplace` and has a ten-minute timeout. The
timer first runs roughly 30 seconds after boot, then about every two minutes
with up to 15 seconds of randomized delay.

Changes to files under `deploy/systemd/` are not installed automatically. When
those files change, repeat the two `install` commands, run `daemon-reload`, and
restart the timer.

## 9. Verify the first deployment

Check the service, timer, and containers:

```sh
sudo systemctl status marketplace-reconcile.service --no-pager
sudo systemctl status marketplace-reconcile.timer --no-pager
sudo systemctl list-timers marketplace-reconcile.timer --all

sudo journalctl \
  -u marketplace-reconcile.service \
  -n 100 \
  --no-pager

sudo docker ps
```

Check the public endpoint using the literal static IP:

```sh
curl --fail --show-error https://flagcampmarketplace.duckdns.org/healthz
```

The response must be `ok`. Then open:

```sh
curl --fail --show-error https://flagcampmarketplace.duckdns.org/api/hello
```

The backend response must be `{"message": "Hello, world!"}`. Then open:

```text
https://flagcampmarketplace.duckdns.org/
```

The Next.js frontend should load through Caddy. The frontend container is not
published directly. Next.js server-side requests use the Docker-internal
`BACKEND_INTERNAL_URL`, while browser requests use the same-origin `/api`
prefix. Then open:

```text
https://flagcampmarketplace.duckdns.org/ops/
```

Log in with the Dozzle administrator created above. Dozzle shows container
status, resource use, and streaming logs. Actions such as restart and stop are
enabled; shell access and automatic container updates are disabled.

Check the version that the reconciler recorded:

```sh
sudo cat /var/lib/marketplace/deployed-sha
sudo -u marketplace git \
  -C /opt/marketplace/repository \
  rev-parse HEAD
```

The two commit hashes should match.

## TLS with DuckDNS

Point `flagcampmarketplace.duckdns.org` to `VM_PUBLIC_IP` in the DuckDNS dashboard
and set `CADDY_PUBLIC_ADDRESS=flagcampmarketplace.duckdns.org` in
`/etc/marketplace/remote.env`. When migrating an existing deployment, edit that
file rather than replacing it with the example, so its secrets are preserved.

`deploy/caddy/Caddyfile.remote` enables automatic HTTPS for this hostname. Caddy
obtains and renews a publicly trusted certificate and stores its ACME account,
certificates, and keys in the persistent `caddy_data` Docker volume. Inbound TCP
ports 80 and 443 must reach Caddy for validation and HTTPS traffic.

After deploying this configuration and updating the environment file, run:

```sh
sudo systemctl start marketplace-reconcile.service
curl -v https://flagcampmarketplace.duckdns.org/healthz
```

Use the hostname when browsing the app; connecting to the raw VM IP does not
match its TLS certificate. Configure Google OAuth's authorized JavaScript origin
as `https://flagcampmarketplace.duckdns.org` if using browser-based sign-in.
For redirect-based OAuth, register the app's exact HTTPS callback URL under this
hostname as an authorized redirect URI.

## Seeded-account sign-in for remote development

After deploying the revision containing migration `0008_seed_credentials`, edit
`/etc/marketplace/remote.env` and set:

```dotenv
AUTH_SEED_LOGIN=true
AUTH_JWT_SECRET=YOUR_EXISTING_SESSION_SECRET
```

Use an existing `AUTH_JWT_SECRET`, or generate one with `openssl rand -hex 32`.
Do not enable `AUTH_DEV_LOGIN`: that separate option allows passwordless login.
Apply the environment change, then seed the users using the deployed image:

```sh
sudo systemctl start marketplace-reconcile.service
cd /opt/marketplace/repository
sudo -u marketplace make db-seed-users-remote
```

The reconciler applies migrations before starting the updated application.
Read the generated passcodes over SSH or through your authenticated database
client; they are not printed during seeding:

```sh
sudo -u marketplace docker compose \
  --env-file /etc/marketplace/remote.env \
  -f compose.yaml -f compose.remote.yaml exec postgres \
  psql -U marketplace -d marketplace -c \
  'SELECT u.username, c.passcode FROM seed_credentials c JOIN users u ON u.id = c.user_id ORDER BY u.username;'
```

Use **Demo account sign-in** at `/signin`. Each selected user's passcode is a
random six-letter lowercase string and is replaced on every user seed run.
The separate `seed_credentials` table stores plaintext passcodes for direct SQL
editing. Passcode changes apply to new logins; existing sessions remain valid.
No rate limiting is implemented yet. Set `AUTH_SEED_LOGIN=false` and reconcile
to disable new seeded-account logins.

## Deploy a revision for remote verification

From a local checkout, push the revision to be tested to `deploy`:

```sh
git push origin HEAD:deploy
```

If `deploy` intentionally needs to jump to an unrelated commit, first fetch its
current state and use the safer force option:

```sh
git fetch origin deploy
git push --force-with-lease origin HEAD:deploy
```

The VM should pick it up within roughly two minutes. Follow the deployment:

```sh
sudo journalctl \
  -u marketplace-reconcile.service \
  --follow
```

To deploy immediately instead of waiting for the timer:

```sh
sudo systemctl start marketplace-reconcile.service
```

At 04:17 `America/New_York`, the GitHub workflow resets `deploy` to `main`.
The next reconciliation therefore restores the VM to `main`. This environment
is intentionally disposable and may be chaotic during the day.

## Routine operations

### Delete and recreate the development database

Run this on the VM to permanently delete all PostgreSQL data. The Make target
deletes immediately without a confirmation prompt and preserves Caddy and
Dozzle volumes. Pause the timer and stop any active reconciliation first so
deployment cannot recreate containers during deletion:

```sh
sudo systemctl stop marketplace-reconcile.timer
sudo systemctl stop marketplace-reconcile.service
cd /opt/marketplace/repository
sudo -u marketplace make db-delete-volume-remote
```

The target stops the backend, stops and removes the PostgreSQL container, and
deletes `marketplace_postgres_data`. Recreate PostgreSQL and apply migrations
using the existing backend image before resuming reconciliation:

```sh
remote_compose() {
  sudo -u marketplace docker compose \
    --env-file /etc/marketplace/remote.env \
    -f compose.yaml -f compose.remote.yaml "$@"
}

remote_compose up -d --no-build --wait postgres
remote_compose run --rm --no-deps --pull never -T --interactive=false \
  marketplace python -m alembic upgrade head
sudo systemctl start marketplace-reconcile.service
sudo systemctl start marketplace-reconcile.timer
sudo -u marketplace make db-seed-remote
```

The fresh database initializes its password from `/etc/marketplace/remote.env`.
Migrate explicitly as shown: an unchanged deployment normally skips migrations,
even after the database volume has been deleted.

### Connect to PostgreSQL externally

After deploying the remote port mapping and applying the firewall rule above:

```sh
psql -h VM_PUBLIC_IP -p 15432 -U marketplace -d marketplace -W
```

Enter the `POSTGRES_PASSWORD` configured in `/etc/marketplace/remote.env`.

### Seed the remote database

After a successful deployment has built the backend image and applied migrations,
run this on the VM:

```sh
cd /opt/marketplace/repository
sudo -u marketplace make db-seed-remote
```

This imports regions, demo users, and demo listings in order, including with
`make -j`. Each step runs in a disposable container using the remote Compose
configuration and `/etc/marketplace/remote.env`. PostgreSQL must already be
running. The command reuses the built backend image and disables image pulls,
matching the deployment's migration command; deploy fixture changes before
running it.

Individual steps are available as `db-seed-region-remote`, `db-seed-users-remote`,
and `db-seed-listings-remote`. To use a different environment file, pass
`REMOTE_ENV_FILE=/path/to/remote.env` to Make.

Reruns insert missing regions and import users and listings by their fixture IDs.
Existing demo users and listings are updated to match the fixtures, including
listing images and logistics. Rows absent from the fixtures are left in place.
Each step uses its own transaction; if a later step fails, earlier steps remain
committed and the command can be rerun after fixing the failure. Seeds remain
explicit and are not run by deployment or application startup.

### View the merged remote Compose configuration

```sh
sudo -u marketplace docker compose \
  --project-directory /opt/marketplace/repository \
  --env-file /etc/marketplace/remote.env \
  -f /opt/marketplace/repository/compose.yaml \
  -f /opt/marketplace/repository/compose.remote.yaml \
  config
```

### View container status and logs

```sh
sudo docker compose \
  --project-directory /opt/marketplace/repository \
  --env-file /etc/marketplace/remote.env \
  -f /opt/marketplace/repository/compose.yaml \
  -f /opt/marketplace/repository/compose.remote.yaml \
  ps

sudo docker logs marketplace-caddy-1 --tail 100
sudo docker logs marketplace-postgres-1 --tail 100
```

After deploying, backend logs include `request_latency` JSON messages through
Uvicorn's logger, with `method`, `path`, `status`, `duration_ms`, and `outcome`.
Uvicorn's default access log is disabled to avoid duplicate request entries;
startup and error logs remain enabled.
Timing covers application processing, the streamed response body, and response
background tasks, including for failed requests. Query strings, headers, and
request bodies are omitted. These logs include requests directly from Next.js:

```sh
sudo docker logs -f marketplace-marketplace-1 --tail 100
```

Caddy access logs are JSON. For frontend and `/api/*` requests, `duration` is
the total request time at the gateway in whole milliseconds (sub-millisecond
requests appear as `0`), `upstream_duration_ms`
is the proxy time including the upstream response body, and
`upstream_latency_ms` is the time to the upstream response headers. Direct
Next.js-to-backend requests bypass these logs. Deploy the updated shared Caddy
configuration, then follow timings with:

```sh
sudo docker logs -f marketplace-caddy-1 --tail 100
```

### Apply an environment-file change

Edit the file and trigger reconciliation. Its hash is tracked, so a Git commit
change is not required. An environment change rebuilds and recreates the same
stack as a Git change:

```sh
sudoedit /etc/marketplace/remote.env
sudo systemctl start marketplace-reconcile.service
sudo journalctl -u marketplace-reconcile.service -n 100 --no-pager
```

### Pause automatic repair for maintenance

The reconciler restores stopped or removed containers. Pause the timer before
intentional maintenance:

```sh
sudo systemctl stop marketplace-reconcile.timer
```

Resume it afterward and immediately reconcile:

```sh
sudo systemctl start marketplace-reconcile.timer
sudo systemctl start marketplace-reconcile.service
```

### Reboot the VM

Containers use `restart: unless-stopped`, Docker starts at boot, and the
persistent timer catches up after boot. After a reboot, verify with:

```sh
sudo systemctl status docker marketplace-reconcile.timer --no-pager
sudo docker ps
curl --fail https://flagcampmarketplace.duckdns.org/healthz
```

## Troubleshooting

### The VM did not deploy the latest `deploy` commit

Compare the local checkout, remote-tracking branch, and recorded deployment:

```sh
sudo -u marketplace git \
  -C /opt/marketplace/repository \
  rev-parse HEAD

sudo -u marketplace git \
  -C /opt/marketplace/repository \
  rev-parse origin/deploy

sudo cat /var/lib/marketplace/deployed-sha
sudo journalctl -u marketplace-reconcile.service -n 200 --no-pager
```

Manually test GitHub access if fetch failed:

```sh
sudo -u marketplace ssh -T git@github.com
sudo -u marketplace git \
  -C /opt/marketplace/repository \
  fetch origin deploy
```

### The checked-out Caddyfile is new but the container has the old one

Deployment strategy version 2 force-recreates the complete stack after a Git
or environment change, so a successfully reconciled deployment should not have
a stale Caddy config. Check that the updated reconciler has run:

```sh
sudo systemctl start marketplace-reconcile.service
sudo cat /var/lib/marketplace/deployed-strategy-version
sudo journalctl -u marketplace-reconcile.service -n 100 --no-pager
```

Inspect the file mounted in the running container:

```sh
sudo docker exec marketplace-caddy-1 \
  sed -n '1,30p' /etc/caddy/Caddyfile
```

If the mounted Compose config is still stale, force the complete stack to be
recreated once and inspect the reconciliation journal:

```sh
sudo -u marketplace docker compose \
  --project-directory /opt/marketplace/repository \
  --env-file /etc/marketplace/remote.env \
  -f /opt/marketplace/repository/compose.yaml \
  -f /opt/marketplace/repository/compose.remote.yaml \
  up -d --build --force-recreate --remove-orphans --wait --wait-timeout 120
```

### HTTPS returns a TLS internal error

Confirm all of the following:

1. the browser or `curl` uses the hostname from `CADDY_PUBLIC_ADDRESS`;
2. the DuckDNS hostname resolves to the VM's current external IPv4 address;
3. inbound TCP ports 80 and 443 are allowed and reach Caddy;
4. the running Caddy container has the updated hostname configuration; and
5. Caddy successfully obtained the certificate.

Inspect recent certificate and handshake logs:

```sh
sudo docker logs marketplace-caddy-1 --since 15m
curl -v https://flagcampmarketplace.duckdns.org/healthz
```

Successful issuance appears as `certificate obtained successfully` for the
hostname. Do not delete the Caddy data volume as a first troubleshooting step;
it contains the ACME account and issued certificates.

### Dozzle is unavailable

Check its health and authentication file:

```sh
sudo docker ps --filter name=marketplace-dozzle-1
sudo docker logs marketplace-dozzle-1 --tail 100
sudo stat -c '%U:%G %a %n' /etc/marketplace/dozzle-users.yml
```

The expected file mode is `marketplace:marketplace 600`. Use `/ops/` with the
trailing slash when opening the dashboard.

### PostgreSQL is unhealthy

```sh
sudo docker logs marketplace-postgres-1 --tail 200
sudo docker exec marketplace-postgres-1 \
  pg_isready -U marketplace -d marketplace
```

The PostgreSQL volume survives container recreation, Compose `down`, and VM
reboots. It does not survive deletion of the VM's boot disk.

## Data durability and backups

This repository does not yet configure automated PostgreSQL backups. The named
Docker volume protects against container replacement, not VM or disk loss.
Before storing important data, add scheduled `pg_dump` backups to storage
outside this VM and test restoration. Also consider GCE disk snapshots, but do
not treat crash-consistent disk snapshots as a substitute for a tested logical
database backup.

Never run `docker compose down --volumes` on this VM unless permanent deletion
of PostgreSQL data and Caddy state is intended.

## Important VM paths

| Path | Purpose |
| --- | --- |
| `/opt/marketplace/repository` | Dedicated checkout of `origin/deploy` |
| `/etc/marketplace/remote.env` | Remote configuration and secrets |
| `/etc/marketplace/dozzle-users.yml` | Dozzle users and password hashes |
| `/var/lib/marketplace/deployed-sha` | Last successfully deployed Git commit |
| `/var/lib/marketplace/deployed-env-sha` | Hash of the deployed environment file |
| `/var/lib/marketplace/deployed-strategy-version` | Last applied deployment behavior version |
| `/run/marketplace/reconcile.lock` | Prevents overlapping reconciliations |
| `/etc/systemd/system/marketplace-reconcile.*` | Installed service and timer |

## References

- [Install Docker Engine on Ubuntu](https://docs.docker.com/engine/install/ubuntu/)
- [Configure static external IP addresses on GCE](https://docs.cloud.google.com/compute/docs/ip-addresses/configure-static-external-ip-address)
- [Use Google Cloud VPC firewall rules](https://docs.cloud.google.com/firewall/docs/using-firewalls)
- [Manage GitHub deploy keys](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/managing-deploy-keys)
- [GitHub scheduled workflow behavior](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)
- [DuckDNS update API](https://www.duckdns.org/spec.jsp)
- [Caddy automatic HTTPS](https://caddyserver.com/docs/automatic-https)
