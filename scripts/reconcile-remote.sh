#!/usr/bin/env bash

set -Eeuo pipefail

readonly SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/remote/common.sh"
source "${SCRIPT_DIR}/remote/state.sh"

main() {
  initialize_config
  check_prerequisites
  mkdir -p "${STATE_DIR}" "${RUNTIME_DIR}"

  if ! acquire_lock; then
    log "Another reconciliation is already running"
    return 0
  fi

  read_deployment_state
  if deployment_changed; then
    log "Reconciling ${CURRENT_SHA:-none} -> ${DESIRED_SHA}"
    git -C "${REPO_DIR}" reset --hard "${DESIRED_SHA}"
  else
    log "Checking runtime state for ${DESIRED_SHA}"
  fi

  # Load deployment behavior from the checked-out revision, after git reset.
  source "${REPO_DIR}/scripts/remote/deploy.sh"
  compose config --quiet
  if deployment_changed; then
    prepare_images
  fi
  ensure_database
  if deployment_changed; then
    run_migrations
  fi
  start_application
  record_deployment_state
  log "Successfully deployed ${DESIRED_SHA}"
}

main "$@"
