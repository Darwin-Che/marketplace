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

format:
	npm --prefix services/web run format

format-check:
	npm --prefix services/web run format:check

test:
	npm --prefix services/web test

# Format first, then run all web unit tests.
format-test:
	npm --prefix services/web run format:test

check:
	npm --prefix services/web run check

.PHONY: local delete force-recreate format format-check test format-test check
