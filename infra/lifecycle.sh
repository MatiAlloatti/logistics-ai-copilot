
#!/usr/bin/env bash

set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

MODE="${1:-status}"
ENV_FILE="${2:-$ROOT_DIR/.env.azure}"

fail() {
    printf '\nERROR: %s\n' "$*" >&2
    exit 1
}

log() {
    printf '\n[%s] %s\n' "$(date '+%H:%M:%S')" "$*"
}

# ==========================================
# Configuration
# ==========================================

case "$MODE" in
    status|demo|standby|stop|start)
        ;;
    *)
        fail "Usage: lifecycle.sh [status|demo|standby|stop|start]"
        ;;
esac

[[ -f "$ENV_FILE" ]] \
    || fail "Environment file not found"

source "$ENV_FILE"

[[ -n "${RG:-}" ]] \
    || fail "Missing resource group"

[[ -n "${AGENT_APP_NAME:-}" ]] \
    || fail "Missing Agent application name"

[[ -n "${MCP_APP_NAME:-}" ]] \
    || fail "Missing MCP application name"

SUBSCRIPTION="$(
    az account show --query id -o tsv
)"

if [[ -n "${AZURE_SUBSCRIPTION_ID:-}" \
    && "$SUBSCRIPTION" != "$AZURE_SUBSCRIPTION_ID" ]]; then

    fail "Azure subscription mismatch"

fi

APPS=("$MCP_APP_NAME" "$AGENT_APP_NAME")

# ==========================================
# Helper functions
# ==========================================

scale_app() {

    local app="$1"
    local replicas="$2"

    log "Setting $app minimum replicas to $replicas"

    az containerapp update \
        --name "$app" \
        --resource-group "$RG" \
        --min-replicas "$replicas" \
        --max-replicas 1 \
        --output none
}

app_action() {

    local app="$1"
    local action="$2"

    local resource_id

    resource_id="$(
        az containerapp show \
            --name "$app" \
            --resource-group "$RG" \
            --query id \
            --output tsv
    )"

    log "$action: $app"

    az rest \
        --method post \
        --uri "https://management.azure.com${resource_id}/${action}?api-version=2025-07-01" \
        --output none
}

start_if_stopped() {

    local app="$1"
    local state

    state="$(
        az containerapp show \
            --name "$app" \
            --resource-group "$RG" \
            --query properties.runningStatus \
            --output tsv
    )"

    if [[ "$state" == "Stopped" ]]; then
        app_action "$app" start
    fi
}

show_status() {

    log "Application lifecycle status"

    az containerapp list \
        --resource-group "$RG" \
        --query "[].{
            Name:name,
            State:properties.runningStatus,
            Min:properties.template.scale.minReplicas,
            Max:properties.template.scale.maxReplicas,
            Revision:properties.latestReadyRevisionName
        }" \
        --output table
}

# ==========================================
# Lifecycle operations
# ==========================================

case "$MODE" in

    status)

        show_status
        ;;

    demo)

        for app in "${APPS[@]}"; do
            start_if_stopped "$app"
            scale_app "$app" 1
        done

        log "Demo mode configured"

        show_status
        ;;

    standby)

        for app in "${APPS[@]}"; do
            start_if_stopped "$app"
            scale_app "$app" 0
        done

        log "Standby mode configured"

        show_status
        ;;

    stop)

        app_action "$AGENT_APP_NAME" stop
        app_action "$MCP_APP_NAME" stop

        log "Stop requested for both applications"

        show_status
        ;;

    start)

        start_if_stopped "$MCP_APP_NAME"
        start_if_stopped "$AGENT_APP_NAME"

        log "Start requested with existing scale configuration"

        show_status
        ;;

esac

printf '\nApplication URL: %s\n' "${APP_URL:-Not configured}"

