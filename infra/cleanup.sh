
#!/usr/bin/env bash

set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

MODE="${1:-preview}"
ENV_FILE="${2:-$ROOT_DIR/.env.azure}"

fail() {
    printf '\nERROR: %s\n' "$*" >&2
    exit 1
}

log() {
    printf '\n[%s] %s\n' "$(date '+%H:%M:%S')" "$*"
}

# ==========================================
# Validate arguments
# ==========================================

case "$MODE" in
    preview|destroy)
        ;;
    *)
        fail "Usage: cleanup.sh [preview|destroy] [env-file]"
        ;;
esac

[[ -f "$ENV_FILE" ]] \
    || fail "Environment file not found: $ENV_FILE"

source "$ENV_FILE"

command -v az >/dev/null \
    || fail "Azure CLI is required"

az account show >/dev/null \
    || fail "Run az login first"

# ==========================================
# Safety checks
# ==========================================

[[ -n "${RG:-}" ]] \
    || fail "RG is not configured"

[[ "$RG" == rg-logistics-ai-* ]] \
    || fail "Unexpected resource group: $RG"

CURRENT_SUBSCRIPTION="$(
    az account show --query id --output tsv
)"

TARGET_SUBSCRIPTION="${AZURE_SUBSCRIPTION_ID:-$CURRENT_SUBSCRIPTION}"

[[ "$CURRENT_SUBSCRIPTION" == "$TARGET_SUBSCRIPTION" ]] \
    || fail "Active Azure subscription does not match deployment"

EXISTS="$(
    az group exists \
        --name "$RG" \
        --subscription "$TARGET_SUBSCRIPTION"
)"

if [[ "$EXISTS" == "false" ]]; then
    log "Resource group does not exist. Nothing to clean up."
    exit 0
fi

[[ "$EXISTS" == "true" ]] \
    || fail "Unable to verify resource group"

# ==========================================
# Resource inventory
# ==========================================

printf '\n==========================================\n'
printf ' LOGISTICS AI COPILOT — CLEANUP\n'
printf '==========================================\n\n'

printf 'Mode:           %s\n' "$MODE"
printf 'Subscription:   %s\n' "$TARGET_SUBSCRIPTION"
printf 'Resource group: %s\n' "$RG"

log "Resource inventory"

az resource list \
    --resource-group "$RG" \
    --subscription "$TARGET_SUBSCRIPTION" \
    --query "[].{
        Name:name,
        Type:type,
        Location:location
    }" \
    --output table

RESOURCE_COUNT="$(
    az resource list \
        --resource-group "$RG" \
        --subscription "$TARGET_SUBSCRIPTION" \
        --query "length(@)" \
        --output tsv
)"

printf '\nResources listed: %s\n' "$RESOURCE_COUNT"

# ==========================================
# Preview mode
# ==========================================

if [[ "$MODE" == "preview" ]]; then

    log "Preview completed. No resources were modified."

    printf '\nTo permanently delete the environment:\n'
    printf 'bash infra/cleanup.sh destroy\n'

    exit 0

fi

# ==========================================
# Additional destruction safeguards
# ==========================================

[[ -n "${AZURE_SUBSCRIPTION_ID:-}" ]] \
    || fail "Explicit AZURE_SUBSCRIPTION_ID required for destruction"

printf '\nWARNING: This operation deletes the entire resource group.\n'
printf 'All applications, databases, images and stored data\n'
printf 'inside this resource group will be affected.\n\n'

read -r -p "Type the exact resource group name: " CONFIRMED_RG

[[ "$CONFIRMED_RG" == "$RG" ]] \
    || fail "Resource group confirmation mismatch"

read -r -p "Type DELETE to confirm: " CONFIRMATION

[[ "$CONFIRMATION" == "DELETE" ]] \
    || fail "Cleanup cancelled"

# ==========================================
# Delete resource group
# ==========================================

log "Deleting resource group: $RG"

az group delete \
    --name "$RG" \
    --subscription "$TARGET_SUBSCRIPTION" \
    --yes

# ==========================================
# Verify deletion
# ==========================================

EXISTS="$(
    az group exists \
        --name "$RG" \
        --subscription "$TARGET_SUBSCRIPTION"
)"

if [[ "$EXISTS" != "false" ]]; then
    fail "Resource group deletion could not be confirmed"
fi

log "Resource group deletion confirmed"

printf '\nLocal repository preserved.\n'
printf 'Local Docker images preserved.\n'
printf 'Environment file preserved for reference.\n'
printf 'Its Azure resource identifiers may no longer be valid.\n'

log "Cleanup completed"

