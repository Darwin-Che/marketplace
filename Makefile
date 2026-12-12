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

.PHONY: local delete format format-check test format-test check
