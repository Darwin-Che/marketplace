# Setting up a GCE instance for the Marketplace project

Install docker

Add deployment user
```
sudo useradd \
  --system \
  --create-home \
  --home-dir /home/marketplace \
  --shell /bin/bash \
  marketplace

sudo usermod -aG docker marketplace

sudo install -d \
  -o marketplace \
  -g marketplace \
  /opt/marketplace
```

Add SSH key for pulling from github
```
sudo -u marketplace ssh-keygen \
  -t ed25519 \
  -N "" \
  -f /home/marketplace/.ssh/id_ed25519

sudo cat /home/marketplace/.ssh/id_ed25519.pub

sudo -u marketplace ssh -T git@github.com
```

Clone repo
```
sudo -u marketplace git clone \
  --branch deploy \
  git@github.com:Darwin-Che/marketplace.git \
  /opt/marketplace/repository
```

Create config
```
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

sudo vim /etc/marketplace/remote.env
```

Create dozzle admin user
```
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

Install systemd service and timer
```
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

Check result
```
sudo systemctl status marketplace-reconcile.service
sudo journalctl -u marketplace-reconcile.service -n 100 --no-pager
sudo docker ps
```
