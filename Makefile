LOCAL_COMPOSE = docker compose -f compose.yaml -f compose.local.yaml
BACKEND_EXEC = $(LOCAL_COMPOSE) exec -T --user "$$(id -u):$$(id -g)" marketplace

#
# Docker Compose commands for bring up containers and deleting containers
#

local:
	docker compose \
      -f compose.yaml \
      -f compose.local.yaml \
      up -d --build --wait

# Preserve named volumes, including local database data.
delete:
	docker compose \
      -f compose.yaml \
      -f compose.local.yaml \
      down --remove-orphans

# Treat the remaining goals as service names only for this command.
ifneq ($(filter force-recreate,$(MAKECMDGOALS)),)
RECREATE_SERVICES := $(filter-out force-recreate,$(MAKECMDGOALS))
ifeq ($(strip $(RECREATE_SERVICES)),)
$(error Usage: make force-recreate <service> [service...])
endif
ifneq ($(filter-out web marketplace caddy dozzle postgres,$(RECREATE_SERVICES)),)
$(error Unknown service(s): $(filter-out web marketplace caddy dozzle postgres,$(RECREATE_SERVICES)))
endif
.PHONY: $(RECREATE_SERVICES)
$(RECREATE_SERVICES):
	@:
endif

force-recreate:
	docker compose \
      -f compose.yaml \
      -f compose.local.yaml \
      up -d --build --force-recreate --no-deps --wait $(RECREATE_SERVICES)

db-check:
	docker compose \
      -f compose.yaml \
      -f compose.local.yaml \
      exec marketplace python -m database

db-migrate:
	docker compose \
      -f compose.yaml \
      -f compose.local.yaml \
      exec marketplace python -m alembic upgrade head

db-current:
	docker compose \
      -f compose.yaml \
      -f compose.local.yaml \
      exec marketplace python -m alembic current

setup-backend:
	$(MAKE) force-recreate marketplace

#
# Formatting code
#

format: format-web format-backend

format-web:
	npm --prefix services/web run format

format-backend:
	$(BACKEND_EXEC) sh -c 'python -m ruff check --fix . && python -m ruff format .'

#
# Check formatting and lint without changing files
#

format-check: format-check-web format-check-backend

format-check-web:
	npm --prefix services/web run format:check

format-check-backend:
	$(BACKEND_EXEC) sh -c 'python -m ruff check . && python -m ruff format --check .'

#
# Compatibility aliases for the combined checks
#

lint: format-check

lint-web: format-check-web

lint-backend: format-check-backend

#
# Run Tests
#

test: test-web test-backend deploy-test

test-web:
	npm --prefix services/web test

test-backend:
	$(LOCAL_COMPOSE) exec -T --user "$$(id -u):$$(id -g)" \
	  -e RUN_DATABASE_TESTS="$${RUN_DATABASE_TESTS:-0}" \
	  marketplace python -m unittest discover -s tests -v

# Finish formatting and lint fixes before starting tests, including with make -j.
format-test: format
	$(MAKE) test

deploy-test:
	$(BACKEND_EXEC) python -m unittest discover -s /deployment/scripts/tests -v

test-deploy: deploy-test

check: format-check test

.PHONY: local delete force-recreate db-check db-migrate db-current setup-backend \
        format format-web format-backend format-check format-check-web format-check-backend \
        lint lint-web lint-backend test test-web test-backend deploy-test test-deploy format-test check
