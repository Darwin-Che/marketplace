.DEFAULT_GOAL := local

# Shared command prefixes. Remote commands run on the VM, from this checkout.
REMOTE_ENV_FILE ?= /etc/marketplace/remote.env
LOCAL_GCS_COMPOSE = $(wildcard compose.gcs.local.yaml)
LOCAL_COMPOSE = docker compose -f compose.yaml -f compose.local.yaml$(if $(LOCAL_GCS_COMPOSE), -f $(LOCAL_GCS_COMPOSE))
REMOTE_COMPOSE = docker compose --env-file "$(REMOTE_ENV_FILE)" -f compose.yaml -f compose.remote.yaml
BACKEND_EXEC = $(LOCAL_COMPOSE) exec -T --user "$$(id -u):$$(id -g)" marketplace

LOCAL_SEED = $(LOCAL_COMPOSE) run --rm --no-deps -T marketplace python -m
REMOTE_SEED = $(REMOTE_COMPOSE) run --rm --no-deps --pull never -T --interactive=false marketplace python -m

# Container lifecycle (local)
.PHONY: local delete force-recreate setup-backend

local:
	$(LOCAL_COMPOSE) up -d --build --wait

# Preserve named volumes, including local database data.
delete:
	$(LOCAL_COMPOSE) down --remove-orphans

# Treat the remaining goals as service names only for this command.
ifneq ($(filter force-recreate,$(MAKECMDGOALS)),)
RECREATE_SERVICES := $(filter-out force-recreate,$(MAKECMDGOALS))
ifeq ($(strip $(RECREATE_SERVICES)),)
$(error Usage: make force-recreate <service> [service...])
endif
ifneq ($(filter-out web marketplace caddy dozzle postgres embeddings,$(RECREATE_SERVICES)),)
$(error Unknown service(s): $(filter-out web marketplace caddy dozzle postgres embeddings,$(RECREATE_SERVICES)))
endif
.PHONY: $(RECREATE_SERVICES)
$(RECREATE_SERVICES):
	@:
endif

force-recreate:
	$(LOCAL_COMPOSE) up -d --build --force-recreate --no-deps --wait $(RECREATE_SERVICES)

setup-backend:
	$(MAKE) force-recreate marketplace

# Database operations (local)
.PHONY: db-check db-migrate db-current db-seed db-seed-region db-seed-users db-seed-listings db-delete-volume print-seed-passcode

# Destructive: removes all database data, while preserving other service volumes.
db-delete-volume:
	$(LOCAL_COMPOSE) stop marketplace
	$(LOCAL_COMPOSE) rm --stop --force postgres
	docker volume rm marketplace_postgres_data

db-check:
	$(LOCAL_COMPOSE) exec marketplace python -m app.db

db-migrate:
	$(LOCAL_COMPOSE) exec marketplace python -m alembic upgrade head

db-current:
	$(LOCAL_COMPOSE) exec marketplace python -m alembic current

db-seed-region:
	$(LOCAL_SEED) seeds.regions

db-seed-users:
	$(LOCAL_SEED) seeds.users

print-seed-passcode:
	$(LOCAL_COMPOSE) exec -T postgres \
	  psql -U marketplace -d marketplace -c \
	  'SELECT u.username, c.passcode FROM seed_credentials c JOIN users u ON u.id = c.user_id ORDER BY u.username;'

db-seed-listings:
	$(LOCAL_SEED) seeds.listings

# Recipes keep the seed order intact even under make -j.
db-seed:
	$(MAKE) db-seed-region
	$(MAKE) db-seed-users
	$(MAKE) db-seed-listings

# Database operations (remote VM; uses the already-built production image)
.PHONY: db-seed-remote db-seed-region-remote db-seed-users-remote db-seed-listings-remote db-delete-volume-remote

# Pause the remote reconciler before deleting; see doc/gce.md.
db-delete-volume-remote:
	$(REMOTE_COMPOSE) stop marketplace
	$(REMOTE_COMPOSE) rm --stop --force postgres
	docker volume rm marketplace_postgres_data

db-seed-region-remote:
	$(REMOTE_SEED) seeds.regions

db-seed-users-remote:
	$(REMOTE_SEED) seeds.users

db-seed-listings-remote:
	$(REMOTE_SEED) seeds.listings

# Keep the same dependency order as local seeding, even under make -j.
db-seed-remote:
	$(MAKE) db-seed-region-remote
	$(MAKE) db-seed-users-remote
	$(MAKE) db-seed-listings-remote

# Formatting and lint
.PHONY: format format-web format-backend format-check format-check-web format-check-backend \
        lint lint-web lint-backend

format: format-web format-backend

format-web:
	npm --prefix services/web run format

format-backend:
	$(BACKEND_EXEC) sh -c 'python -m ruff check --fix . && python -m ruff format .'

# Check formatting and lint without changing files

format-check: format-check-web format-check-backend

format-check-web:
	npm --prefix services/web run format:check

format-check-backend:
	$(BACKEND_EXEC) sh -c 'python -m ruff check . && python -m ruff format --check .'

# Compatibility aliases for the combined checks

lint: format-check

lint-web: format-check-web

lint-backend: format-check-backend

# Type checking
.PHONY: typecheck typecheck-web

typecheck: typecheck-web

typecheck-web:
	npm --prefix services/web run typecheck

# Tests and combined checks
.PHONY: test test-web test-backend deploy-test test-deploy format-test check

test: test-web test-backend deploy-test

test-web:
	npm --prefix services/web test

test-backend:
	$(LOCAL_COMPOSE) exec -T --user "$$(id -u):$$(id -g)" \
	  -e SEARCH_EMBEDDING_BASE_URL= \
	  -e RUN_DATABASE_TESTS="$${RUN_DATABASE_TESTS:-0}" \
	  marketplace python -m unittest discover -s tests -v

# Finish formatting and lint fixes before starting tests, including with make -j.
format-test: format
	$(MAKE) test

deploy-test:
	$(BACKEND_EXEC) python -m unittest discover -s /deployment/scripts/tests -v

test-deploy: deploy-test

check: format-check typecheck test
