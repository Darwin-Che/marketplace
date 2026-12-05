local:
	docker compose \
      --env-file .env.local \
      -f compose.yaml \
      -f compose.local.yaml \
      up -d --build --wait

# Remove the local containers and networks while preserving named volumes.
delete:
	docker compose \
      --env-file .env.local \
      -f compose.yaml \
      -f compose.local.yaml \
      down --remove-orphans

.PHONY: local delete
