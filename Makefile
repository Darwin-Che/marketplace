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

.PHONY: local delete
