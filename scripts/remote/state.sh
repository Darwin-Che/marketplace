#!/usr/bin/env bash
# Desired revision and successful-deployment markers.

read_deployment_state() {
  log "Fetching origin/${DEPLOY_BRANCH}"
  git -C "${REPO_DIR}" fetch --prune origin "${DEPLOY_BRANCH}"

  DESIRED_SHA="$(git -C "${REPO_DIR}" rev-parse "origin/${DEPLOY_BRANCH}^{commit}")"
  readonly DESIRED_SHA
  local env_hash_output
  env_hash_output="$(sha256sum "${ENV_FILE}")"
  readonly DESIRED_ENV_SHA="${env_hash_output%% *}"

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
}

deployment_changed() {
  [[ "${DESIRED_SHA}" != "${CURRENT_SHA}" ||
     "${DESIRED_ENV_SHA}" != "${CURRENT_ENV_SHA}" ||
     "${DEPLOYMENT_STRATEGY_VERSION}" != "${CURRENT_STRATEGY_VERSION}" ]]
}

record_deployment_state() {
  # Stage each marker before replacing it so readers never see partial contents.
  printf '%s\n' "${DESIRED_SHA}" >"${DEPLOYED_SHA_FILE}.tmp"
  printf '%s\n' "${DESIRED_ENV_SHA}" >"${DEPLOYED_ENV_SHA_FILE}.tmp"
  printf '%s\n' "${DEPLOYMENT_STRATEGY_VERSION}" >"${DEPLOYED_STRATEGY_VERSION_FILE}.tmp"
  mv "${DEPLOYED_SHA_FILE}.tmp" "${DEPLOYED_SHA_FILE}"
  mv "${DEPLOYED_ENV_SHA_FILE}.tmp" "${DEPLOYED_ENV_SHA_FILE}"
  mv "${DEPLOYED_STRATEGY_VERSION_FILE}.tmp" "${DEPLOYED_STRATEGY_VERSION_FILE}"
}
