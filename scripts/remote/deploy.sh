#!/usr/bin/env bash
# Compose operations. This file is sourced after checking out the desired commit.

compose() {
  docker compose \
    --project-directory "${REPO_DIR}" \
    --env-file "${ENV_FILE}" \
    -f "${REPO_DIR}/compose.yaml" \
    -f "${REPO_DIR}/compose.remote.yaml" \
    "$@"
}

prepare_images() {
  log "Pulling service images and building the new application images"
  compose pull --ignore-buildable --policy always
  compose build --pull
}

ensure_database() {
  log "Ensuring PostgreSQL is healthy"
  compose up --detach --no-build --pull missing \
    --wait --wait-timeout 120 postgres
}

run_migrations() {
  log "Applying database migrations using the new backend image"
  compose run --rm --no-deps --pull never --no-tty --interactive=false \
    marketplace python -m alembic upgrade head
}

start_application() {
  log "Reconciling application containers and waiting for health checks"
  if deployment_changed; then
    compose up --detach --no-build --pull missing --no-deps \
      --force-recreate --remove-orphans --wait --wait-timeout 120 \
      web marketplace embeddings caddy dozzle
  else
    compose up --detach --no-build --pull missing --no-deps \
      --remove-orphans --wait --wait-timeout 120 \
      web marketplace embeddings caddy dozzle
  fi
}
