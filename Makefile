local:
	docker compose \
      --env-file .env.local \
      -f compose.yaml \
      -f compose.local.yaml \
      up -d --build --wait

.PHONY: local
