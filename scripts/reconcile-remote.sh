#!/usr/bin/env bash

set -Eeuo pipefail

readonly REPO_DIR="${MARKETPLACE_REPO_DIR:-/opt/marketplace/repository}"
readonly ENV_FILE="${MARKETPLACE_ENV_FILE:-/etc/marketplace/remote.env}"
readonly STATE_DIR="${MARKETPLACE_STATE_DIR:-/var/lib/marketplace}"
readonly RUNTIME_DIR="${MARKETPLACE_RUNTIME_DIR:-/run/marketplace}"
readonly DEPLOY_BRANCH="${MARKETPLACE_DEPLOY_BRANCH:-deploy}"
readonly DEPLOYMENT_STRATEGY_VERSION="2"
readonly DEPLOYED_SHA_FILE="${STATE_DIR}/deployed-sha"
readonly DEPLOYED_ENV_SHA_FILE="${STATE_DIR}/deployed-env-sha"
readonly DEPLOYED_STRATEGY_VERSION_FILE="${STATE_DIR}/deployed-strategy-version"
readonly LOCK_FILE="${RUNTIME_DIR}/reconcile.lock"

log() {
  printf '%s %s\n' "$(date --iso-8601=seconds)" "$*"
}

require_command() {
  if ! command -v "$1" >/dev/null 2>&1; then
    log "Required command is missing: $1"
    exit 1
  fi
}

require_command docker
require_command flock
require_command git
require_command sha256sum

if [[ ! -d "${REPO_DIR}/.git" ]]; then
  log "Repository not found at ${REPO_DIR}"
  exit 1
fi

if [[ ! -r "${ENV_FILE}" ]]; then
  log "Environment file is not readable: ${ENV_FILE}"
  exit 1
fi

mkdir -p "${STATE_DIR}" "${RUNTIME_DIR}"

exec 9>"${LOCK_FILE}"
if ! flock -n 9; then
  log "Another reconciliation is already running"
  exit 0
fi

log "Fetching origin/${DEPLOY_BRANCH}"
git -C "${REPO_DIR}" fetch --prune origin "${DEPLOY_BRANCH}"

readonly DESIRED_SHA="$(git -C "${REPO_DIR}" rev-parse "origin/${DEPLOY_BRANCH}^{commit}")"
ENV_HASH_OUTPUT="$(sha256sum "${ENV_FILE}")"
readonly DESIRED_ENV_SHA="${ENV_HASH_OUTPUT%% *}"
CURRENT_SHA=""
CURRENT_ENV_SHA=""
CURRENT_STRATEGY_VERSION=""
if [[ -r "${DEPLOYED_SHA_FILE}" ]]; then
  CURRENT_SHA="$(<"${DEPLOYED_SHA_FILE}")"
fi
if [[ -r "${DEPLOYED_ENV_SHA_FILE}" ]]; then
  CURRENT_ENV_SHA="$(<"${DEPLOYED_ENV_SHA_FILE}")"
fi
if [[ -r "${DEPLOYED_STRATEGY_VERSION_FILE}" ]]; then
  CURRENT_STRATEGY_VERSION="$(<"${DEPLOYED_STRATEGY_VERSION_FILE}")"
fi

PULL_ARGS=()
BUILD_ARGS=()
RECREATE_ARGS=()
if [[ "${DESIRED_SHA}" == "${CURRENT_SHA}" && \
  "${DESIRED_ENV_SHA}" == "${CURRENT_ENV_SHA}" && \
  "${DEPLOYMENT_STRATEGY_VERSION}" == "${CURRENT_STRATEGY_VERSION}" ]]; then
  log "Checking runtime state for ${DESIRED_SHA}"
else
  log "Reconciling ${CURRENT_SHA:-none} -> ${DESIRED_SHA}"
  git -C "${REPO_DIR}" reset --hard "${DESIRED_SHA}"
  PULL_ARGS=(--pull always)
  BUILD_ARGS=(--build)
  RECREATE_ARGS=(--force-recreate)
fi

compose=(
  docker compose
  --project-directory "${REPO_DIR}"
  --env-file "${ENV_FILE}"
  -f "${REPO_DIR}/compose.yaml"
  -f "${REPO_DIR}/compose.remote.yaml"
)

"${compose[@]}" config --quiet
"${compose[@]}" up \
  --detach \
  "${PULL_ARGS[@]}" \
  "${BUILD_ARGS[@]}" \
  "${RECREATE_ARGS[@]}" \
  --remove-orphans \
  --wait \
  --wait-timeout 120

printf '%s\n' "${DESIRED_SHA}" >"${DEPLOYED_SHA_FILE}"
printf '%s\n' "${DESIRED_ENV_SHA}" >"${DEPLOYED_ENV_SHA_FILE}"
printf '%s\n' "${DEPLOYMENT_STRATEGY_VERSION}" >"${DEPLOYED_STRATEGY_VERSION_FILE}"
log "Successfully deployed ${DESIRED_SHA}"

