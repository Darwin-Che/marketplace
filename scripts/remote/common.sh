#!/usr/bin/env bash
# Configuration and process-level helpers, sourced by reconcile-remote.sh.

initialize_config() {
  readonly REPO_DIR="${MARKETPLACE_REPO_DIR:-/opt/marketplace/repository}"
  readonly ENV_FILE="${MARKETPLACE_ENV_FILE:-/etc/marketplace/remote.env}"
  readonly STATE_DIR="${MARKETPLACE_STATE_DIR:-/var/lib/marketplace}"
  readonly RUNTIME_DIR="${MARKETPLACE_RUNTIME_DIR:-/run/marketplace}"
  readonly DEPLOY_BRANCH="${MARKETPLACE_DEPLOY_BRANCH:-deploy}"
  readonly DEPLOYMENT_STRATEGY_VERSION="3"
  readonly DEPLOYED_SHA_FILE="${STATE_DIR}/deployed-sha"
  readonly DEPLOYED_ENV_SHA_FILE="${STATE_DIR}/deployed-env-sha"
  readonly DEPLOYED_STRATEGY_VERSION_FILE="${STATE_DIR}/deployed-strategy-version"
  readonly LOCK_FILE="${RUNTIME_DIR}/reconcile.lock"
}

log() {
  printf '%s %s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" "$*"
}

require_command() {
  if ! command -v "$1" >/dev/null 2>&1; then
    log "Required command is missing: $1"
    exit 1
  fi
}

check_prerequisites() {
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
}

acquire_lock() {
  # The descriptor stays open in the parent shell for the entire deployment.
  if ! exec 9>"${LOCK_FILE}"; then
    log "Could not open reconciliation lock: ${LOCK_FILE}"
    exit 1
  fi
  flock -n 9
}
