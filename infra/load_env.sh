
#!/usr/bin/env bash

# This script must be sourced, not executed.

if [ -n "${ZSH_VERSION:-}" ]; then

    SCRIPT_PATH="${(%):-%x}"

elif [ -n "${BASH_VERSION:-}" ]; then

    if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
        echo "Use: source infra/load_env.sh [local|cloud]"
        exit 1
    fi

    SCRIPT_PATH="${BASH_SOURCE[0]}"

else

    echo "Bash or Zsh is required"
    return 1

fi

ROOT_DIR="$(cd "$(dirname "$SCRIPT_PATH")/.." && pwd)"

ENV_FILE="$ROOT_DIR/.env.azure"

MODE="${1:-local}"

if [[ "$MODE" != "local" && "$MODE" != "cloud" ]]; then
    echo "Usage: source infra/load_env.sh [local|cloud]"
    return 1
fi

if [[ ! -f "$ENV_FILE" ]]; then

    echo "Missing environment file: $ENV_FILE"
    echo "Configure .env.azure or run infra/deploy.sh"

    return 1

fi

# ==========================================
# Load configuration
# ==========================================

set -a
source "$ENV_FILE"
set +a

# ==========================================
# Validate required configuration
# ==========================================

if [[ -z "${RG:-}" \
    || -z "${AZURE_OPENAI_BASE_URL:-}" \
    || -z "${AZURE_TABLE_ENDPOINT:-}" \
    || -z "${AZURE_SEARCH_ENDPOINT:-}" \
    || -z "${COSMOS_ENDPOINT:-}" \
    || -z "${LAW_CUSTOMER_ID:-}" ]]; then

    echo "ERROR: Required Azure configuration is missing"

    return 1

fi

# ==========================================
# Subscription safety check
# ==========================================

if ! command -v az >/dev/null; then
    echo "Azure CLI is required"
    return 1
fi

ACTIVE_SUBSCRIPTION="$(
    az account show --query id -o tsv
)" || return 1

if [[ -n "${AZURE_SUBSCRIPTION_ID:-}" \
    && "$ACTIVE_SUBSCRIPTION" != "$AZURE_SUBSCRIPTION_ID" ]]; then

    echo "ERROR: Active subscription does not match environment"
    return 1

fi

# ==========================================
# Configure execution mode
# ==========================================

export LOGISTICS_ENV_MODE="$MODE"

if [[ "$MODE" == "local" ]]; then

    if [[ ! -f "$ROOT_DIR/.venv/bin/activate" ]]; then

        echo "Missing Python virtual environment"

        return 1

    fi

    source "$ROOT_DIR/.venv/bin/activate"

    export SSL_CERT_FILE="$(python -m certifi)"

    export MCP_HOST="127.0.0.1"
    export MCP_PORT="${MCP_PORT:-8000}"

    export MCP_URL="http://127.0.0.1:${MCP_PORT}/mcp"

    export FRONTEND_DIR="$ROOT_DIR/frontend/dist"
    export EVALUATIONS_DIR="$ROOT_DIR/evaluations"

else

    export MCP_URL="${MCP_INTERNAL_URL:-http://${MCP_APP_NAME}/mcp}"

fi

# ==========================================
# Environment summary
# ==========================================

printf '\nLogistics AI Copilot environment loaded\n'
printf 'Mode:           %s\n' "$MODE"
printf 'Resource group: %s\n' "$RG"
printf 'MCP URL:        %s\n' "$MCP_URL"

if [[ "$MODE" == "local" ]]; then

    printf 'Python:         %s\n' "$(python --version)"
    printf 'Frontend:       %s\n' "$FRONTEND_DIR"
    printf 'Evaluations:    %s\n' "$EVALUATIONS_DIR"

else

    printf 'Application:    %s\n' "${APP_URL:-Not configured}"

fi

printf '\n'

