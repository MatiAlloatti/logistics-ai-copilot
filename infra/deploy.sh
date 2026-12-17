
#!/usr/bin/env bash

set -Eeuo pipefail

# ==========================================
# Bootstrap
# ==========================================

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INFRA_DIR="$ROOT_DIR/infra"

cd "$ROOT_DIR"

CONFIG_FILE="${1:-$INFRA_DIR/config.env}"

log() {
    printf '\n[%s] %s\n' "$(date '+%H:%M:%S')" "$*"
}

fail() {
    printf '\nERROR: %s\n' "$*" >&2
    exit 1
}

trap 'printf "\nDeployment failed at line %s\n" "$LINENO" >&2' ERR

[[ -f "$CONFIG_FILE" ]] || fail "Config not found: $CONFIG_FILE"

set -a
source "$CONFIG_FILE"
set +a

# ==========================================
# Prerequisites
# ==========================================

log "Checking prerequisites"

for command in az docker python3 openssl; do
    command -v "$command" >/dev/null \
        || fail "Missing command: $command"
done

az account show >/dev/null \
    || fail "Run az login first"

docker info >/dev/null 2>&1 \
    || fail "Docker is not running"

if [[ -n "${AZURE_SUBSCRIPTION_ID:-}" ]]; then
    az account set \
        --subscription "$AZURE_SUBSCRIPTION_ID"
fi

AZURE_SUBSCRIPTION_ID="$(
    az account show --query id -o tsv
)"

[[ -n "${RESOURCE_SUFFIX:-}" ]] \
    || fail "Configure RESOURCE_SUFFIX before deploying"

[[ "$RESOURCE_SUFFIX" =~ ^[a-z0-9]{6,12}$ ]] \
    || fail "RESOURCE_SUFFIX must be 6-12 lowercase alphanumeric characters"

# ==========================================
# Resource names
# ==========================================

RG="rg-${PROJECT_NAME}-${ENVIRONMENT}"

FOUNDRY_NAME="foundry-${PROJECT_NAME}-${ENVIRONMENT}-${RESOURCE_SUFFIX}"

STORAGE_NAME="stlogisticsai${RESOURCE_SUFFIX}"

SEARCH_NAME="search-${PROJECT_NAME}-${RESOURCE_SUFFIX}"

ACR_NAME="acrlogisticsai${RESOURCE_SUFFIX}"

COSMOS_NAME="cosmoslogisticsai${RESOURCE_SUFFIX}"

LAW_NAME="law-${PROJECT_NAME}-${ENVIRONMENT}"

ACA_ENV="env-${PROJECT_NAME}-${ENVIRONMENT}"

AGENT_APP_NAME="app-logistics-agent"
MCP_APP_NAME="app-logistics-mcp"

AGENT_IDENTITY_NAME="id-logistics-agent"
MCP_IDENTITY_NAME="id-logistics-mcp"

# ==========================================
# Safety confirmation
# ==========================================

log "Deployment configuration"

printf 'Subscription: %s\n' "$AZURE_SUBSCRIPTION_ID"
printf 'Resource group: %s\n' "$RG"
printf 'Primary region: %s\n' "$LOCATION"
printf 'Search region: %s\n' "$SEARCH_LOCATION"
printf 'Resource suffix: %s\n' "$RESOURCE_SUFFIX"

read -r -p "Type DEPLOY to continue: " CONFIRMATION

[[ "$CONFIRMATION" == "DEPLOY" ]] \
    || fail "Deployment cancelled"

# ==========================================
# Resource providers
# ==========================================

log "Registering resource providers"

for provider in \
    Microsoft.CognitiveServices \
    Microsoft.Storage \
    Microsoft.Search \
    Microsoft.ContainerRegistry \
    Microsoft.ManagedIdentity \
    Microsoft.App \
    Microsoft.DocumentDB \
    Microsoft.OperationalInsights \
    Microsoft.Insights
do
    az provider register \
        --namespace "$provider" \
        --wait \
        --output none
done

# ==========================================
# Resource group
# ==========================================

log "Creating resource group"

az group create \
    --name "$RG" \
    --location "$LOCATION" \
    --tags \
        project="$PROJECT_NAME" \
        environment="$ENVIRONMENT" \
        managedBy=logistics-deploy \
    --output none

# ==========================================
# AI Foundry
# ==========================================

log "Creating AI Foundry account"

if ! az cognitiveservices account show \
    --name "$FOUNDRY_NAME" \
    --resource-group "$RG" \
    >/dev/null 2>&1
then
    az cognitiveservices account create \
        --name "$FOUNDRY_NAME" \
        --resource-group "$RG" \
        --location "$LOCATION" \
        --kind AIServices \
        --sku "$FOUNDRY_SKU" \
        --custom-domain "$FOUNDRY_NAME" \
        --allow-project-management true \
        --assign-identity \
        --yes \
        --output none
fi

FOUNDRY_ID="$(
    az cognitiveservices account show \
        --name "$FOUNDRY_NAME" \
        --resource-group "$RG" \
        --query id \
        --output tsv
)"

log "Creating Foundry project"

if ! az cognitiveservices account project show \
    --name "$FOUNDRY_NAME" \
    --resource-group "$RG" \
    --project-name "$FOUNDRY_PROJECT" \
    >/dev/null 2>&1
then
    az cognitiveservices account project create \
        --name "$FOUNDRY_NAME" \
        --resource-group "$RG" \
        --project-name "$FOUNDRY_PROJECT" \
        --location "$LOCATION" \
        --output none
fi

# ==========================================
# Model deployments
# ==========================================

ensure_model() {

    local deployment="$1"
    local model="$2"
    local version="$3"
    local capacity="$4"

    log "Ensuring model deployment: $deployment"

    if ! az cognitiveservices account deployment show \
        --name "$FOUNDRY_NAME" \
        --resource-group "$RG" \
        --deployment-name "$deployment" \
        >/dev/null 2>&1
    then
        az cognitiveservices account deployment create \
            --name "$FOUNDRY_NAME" \
            --resource-group "$RG" \
            --deployment-name "$deployment" \
            --model-name "$model" \
            --model-version "$version" \
            --model-format OpenAI \
            --sku-name "$MODEL_SKU" \
            --sku-capacity "$capacity" \
            --output none
    fi
}

ensure_model \
    "$CHAT_DEPLOYMENT" \
    "$CHAT_MODEL" \
    "$CHAT_MODEL_VERSION" \
    "$CHAT_CAPACITY"

ensure_model \
    "$EMBEDDING_DEPLOYMENT" \
    "$EMBEDDING_MODEL" \
    "$EMBEDDING_MODEL_VERSION" \
    "$EMBEDDING_CAPACITY"

AZURE_OPENAI_BASE_URL="https://${FOUNDRY_NAME}.openai.azure.com/openai/v1/"

log "AI Foundry configuration completed"


# ==========================================
# Azure Storage Account
# ==========================================

log "Creating Storage Account"

if ! az storage account show \
    --name "$STORAGE_NAME" \
    --resource-group "$RG" \
    >/dev/null 2>&1
then
    az storage account create \
        --name "$STORAGE_NAME" \
        --resource-group "$RG" \
        --location "$LOCATION" \
        --sku "$STORAGE_SKU" \
        --kind StorageV2 \
        --allow-blob-public-access false \
        --allow-shared-key-access false \
        --https-only true \
        --min-tls-version TLS1_2 \
        --output none
fi

STORAGE_ID="$(
    az storage account show \
        --name "$STORAGE_NAME" \
        --resource-group "$RG" \
        --query id \
        --output tsv
)"

AZURE_STORAGE_ENDPOINT="https://${STORAGE_NAME}.blob.core.windows.net"

AZURE_TABLE_ENDPOINT="https://${STORAGE_NAME}.table.core.windows.net"

# Blob containers and tables will be initialized
# after RBAC permissions have been assigned.

log "Storage Account configuration completed"


# ==========================================
# Azure AI Search
# ==========================================

log "Creating Azure AI Search"

if ! az search service show \
    --name "$SEARCH_NAME" \
    --resource-group "$RG" \
    >/dev/null 2>&1
then
    az search service create \
        --name "$SEARCH_NAME" \
        --resource-group "$RG" \
        --location "$SEARCH_LOCATION" \
        --sku "$SEARCH_SKU" \
        --partition-count "$SEARCH_PARTITIONS" \
        --replica-count "$SEARCH_REPLICAS" \
        --output none
fi

SEARCH_ID="$(
    az search service show \
        --name "$SEARCH_NAME" \
        --resource-group "$RG" \
        --query id \
        --output tsv
)"

log "Configuring passwordless Search authentication"

az rest \
    --method patch \
    --uri "https://management.azure.com${SEARCH_ID}?api-version=2023-11-01" \
    --body '{"properties":{"disableLocalAuth":true,"authOptions":null}}' \
    --output none

AZURE_SEARCH_ENDPOINT="https://${SEARCH_NAME}.search.windows.net"

AZURE_SEARCH_INDEX="$SEARCH_INDEX"

log "Azure AI Search configuration completed"


# ==========================================
# Azure Cosmos DB
# ==========================================

log "Creating serverless Cosmos DB account"

if ! az cosmosdb show \
    --name "$COSMOS_NAME" \
    --resource-group "$RG" \
    >/dev/null 2>&1
then
    az cosmosdb create \
        --name "$COSMOS_NAME" \
        --resource-group "$RG" \
        --kind GlobalDocumentDB \
        --locations \
            regionName="$LOCATION" \
            failoverPriority=0 \
            isZoneRedundant=False \
        --capabilities EnableServerless \
        --default-consistency-level "$COSMOS_CONSISTENCY" \
        --disable-local-auth true \
        --output none
fi

COSMOS_ID="$(
    az cosmosdb show \
        --name "$COSMOS_NAME" \
        --resource-group "$RG" \
        --query id \
        --output tsv
)"

COSMOS_ENDPOINT="$(
    az cosmosdb show \
        --name "$COSMOS_NAME" \
        --resource-group "$RG" \
        --query documentEndpoint \
        --output tsv
)"

log "Creating Cosmos database"

if ! az cosmosdb sql database show \
    --account-name "$COSMOS_NAME" \
    --resource-group "$RG" \
    --name "$COSMOS_DATABASE" \
    >/dev/null 2>&1
then
    az cosmosdb sql database create \
        --account-name "$COSMOS_NAME" \
        --resource-group "$RG" \
        --name "$COSMOS_DATABASE" \
        --output none
fi

log "Creating checkpoint container"

if ! az cosmosdb sql container show \
    --account-name "$COSMOS_NAME" \
    --resource-group "$RG" \
    --database-name "$COSMOS_DATABASE" \
    --name "$COSMOS_CONTAINER" \
    >/dev/null 2>&1
then
    az cosmosdb sql container create \
        --account-name "$COSMOS_NAME" \
        --resource-group "$RG" \
        --database-name "$COSMOS_DATABASE" \
        --name "$COSMOS_CONTAINER" \
        --partition-key-path "$COSMOS_PARTITION_KEY" \
        --output none
fi

COSMOS_ROLE_ID="${COSMOS_ID}/sqlRoleDefinitions/00000000-0000-0000-0000-000000000002"

log "Cosmos DB configuration completed"


# ==========================================
# Azure Log Analytics
# ==========================================

log "Creating Log Analytics Workspace"

if ! az monitor log-analytics workspace show \
    --workspace-name "$LAW_NAME" \
    --resource-group "$RG" \
    >/dev/null 2>&1
then
    az monitor log-analytics workspace create \
        --workspace-name "$LAW_NAME" \
        --resource-group "$RG" \
        --location "$LOCATION" \
        --sku "$LAW_SKU" \
        --retention-time "$LAW_RETENTION_DAYS" \
        --output none
fi

LAW_ID="$(
    az monitor log-analytics workspace show \
        --workspace-name "$LAW_NAME" \
        --resource-group "$RG" \
        --query id \
        --output tsv
)"

LAW_CUSTOMER_ID="$(
    az monitor log-analytics workspace show \
        --workspace-name "$LAW_NAME" \
        --resource-group "$RG" \
        --query customerId \
        --output tsv
)"

log "Log Analytics configuration completed"

log "Data and observability infrastructure completed"



# ==========================================
# Python environment
# ==========================================

log "Preparing Python environment"

if [[ ! -d "$ROOT_DIR/.venv" ]]; then
    python3 -m venv "$ROOT_DIR/.venv"
fi

PYTHON="$ROOT_DIR/.venv/bin/python"

"$PYTHON" -m pip install \
    -r requirements-agent.txt \
    -r requirements-mcp.txt \
    azure-storage-blob

export SSL_CERT_FILE="$(
    "$PYTHON" -m certifi
)"


# ==========================================
# Export data-plane configuration
# ==========================================

export AZURE_OPENAI_BASE_URL
export AZURE_STORAGE_ENDPOINT
export AZURE_TABLE_ENDPOINT
export AZURE_SEARCH_ENDPOINT
export AZURE_SEARCH_INDEX

export CHAT_DEPLOYMENT
export EMBEDDING_DEPLOYMENT
export EMBEDDING_DIMENSIONS

export STORAGE_NAME
export POLICIES_CONTAINER

export COSMOS_ENDPOINT
export COSMOS_DATABASE
export COSMOS_CONTAINER

export LAW_CUSTOMER_ID


# ==========================================
# Retry helper
# ==========================================

retry() {

    local max_attempts=10
    local delay=30
    local attempt=1

    until "$@"; do

        if (( attempt >= max_attempts )); then
            fail "Command failed after $attempt attempts: $*"
        fi

        log "Attempt $attempt failed. Retrying in ${delay}s"

        sleep "$delay"

        attempt=$((attempt + 1))

    done
}


# ==========================================
# Blob Storage initialization
# ==========================================

log "Creating policies container"

retry az storage container create \
    --account-name "$STORAGE_NAME" \
    --name "$POLICIES_CONTAINER" \
    --auth-mode login \
    --public-access off \
    --output none

POLICY_PATH="$ROOT_DIR/$POLICIES_DIR"

[[ -d "$POLICY_PATH" ]] \
    || fail "Policies directory not found: $POLICY_PATH"

log "Uploading business policies"

for policy in \
    approval_policy.md \
    consolitadion_policy.md \
    delivery_sla.md
do

    [[ -f "$POLICY_PATH/$policy" ]] \
        || fail "Missing policy: $policy"

    retry az storage blob upload \
        --account-name "$STORAGE_NAME" \
        --container-name "$POLICIES_CONTAINER" \
        --name "$policy" \
        --file "$POLICY_PATH/$policy" \
        --auth-mode login \
        --overwrite true \
        --output none

done

log "Business policies uploaded"


# ==========================================
# Table Storage initialization
# ==========================================

log "Creating operational tables"

retry az storage table create \
    --account-name "$STORAGE_NAME" \
    --name "$SHIPMENTS_TABLE" \
    --auth-mode login \
    --output none

retry az storage table create \
    --account-name "$STORAGE_NAME" \
    --name "$PROPOSALS_TABLE" \
    --auth-mode login \
    --output none

log "Operational tables created"


# ==========================================
# Azure AI Search initialization
# ==========================================

log "Creating hybrid search index"

retry "$PYTHON" -m scripts.create_search_index

log "Generating embeddings and indexing policies"

retry "$PYTHON" -m scripts.ingest_policies

log "Testing retrieval"

retry "$PYTHON" -m scripts.test_retrieval


# ==========================================
# Seed operational data
# ==========================================

log "Checking existing shipments"

SHIPMENT_COUNT="$(
    az storage entity query \
        --account-name "$STORAGE_NAME" \
        --table-name "$SHIPMENTS_TABLE" \
        --auth-mode login \
        --num-results 1 \
        --query "length(items)" \
        --output tsv
)"

if [[ "$SHIPMENT_COUNT" == "0" ]]; then

    log "Seeding demo shipments"

    "$PYTHON" -m scripts.seed_shipments

else

    log "Shipments already exist. Skipping seed."

fi

log "Data initialization completed"


# ==========================================
# Evaluation snapshot
# ==========================================

log "Preparing evaluation snapshot"

mkdir -p "$ROOT_DIR/evaluation_snapshot"

for file in \
    dataset.json \
    results.json \
    semantic_results.json \
    hitl_results.json \
    foundry_results.json
do

    source_file="$ROOT_DIR/evaluations/$file"
    target_file="$ROOT_DIR/evaluation_snapshot/$file"

    if [[ -f "$source_file" ]]; then

        "$PYTHON" -m json.tool "$source_file" >/dev/null

        cp "$source_file" "$target_file"

        log "Included evaluation artifact: $file"

    else

        rm -f "$target_file"

        log "WARNING: Evaluation artifact unavailable: $file"

    fi

done


# ==========================================
# ACR authentication
# ==========================================

log "Authenticating Docker with ACR"

retry az acr login \
    --name "$ACR_NAME"


# ==========================================
# Container images
# ==========================================

AGENT_IMAGE="${ACR_SERVER}/logistics-agent:${AGENT_IMAGE_TAG}"

MCP_IMAGE="${ACR_SERVER}/logistics-mcp:${MCP_IMAGE_TAG}"


# ==========================================
# Build MCP image
# ==========================================

log "Building MCP image"

docker build \
    --platform "$DOCKER_PLATFORM" \
    --file "$ROOT_DIR/Dockerfile.mcp" \
    --tag "$MCP_IMAGE" \
    "$ROOT_DIR"


# ==========================================
# Build Agent image
# ==========================================

log "Building Agent image"

docker build \
    --platform "$DOCKER_PLATFORM" \
    --file "$ROOT_DIR/Dockerfile.agent" \
    --tag "$AGENT_IMAGE" \
    "$ROOT_DIR"


# ==========================================
# Validate Agent image
# ==========================================

log "Validating Agent production image"

docker run \
    --rm \
    --platform "$DOCKER_PLATFORM" \
    --entrypoint /bin/sh \
    "$AGENT_IMAGE" \
    -c '
        test -f /app/frontend/dist/index.html &&
        test -d /app/frontend/dist/assets &&
        test -d /app/evaluations &&
        test "$(id -u)" != "0"
    '


# ==========================================
# Publish images
# ==========================================

log "Publishing MCP image"

retry docker push "$MCP_IMAGE"

log "Publishing Agent image"

retry docker push "$AGENT_IMAGE"


# ==========================================
# Resolve immutable image digests
# ==========================================

resolve_digest() {

    local image="$1"
    local digest

    digest="$(
        az acr manifest show-metadata \
            --registry "$ACR_NAME" \
            --name "$image" \
            --query digest \
            --output tsv
    )" || return 1

    if [[ ! "$digest" =~ ^sha256:[a-f0-9]{64}$ ]]; then
        return 1
    fi

    printf '%s\n' "$digest"
}

log "Resolving MCP image digest"

MCP_DIGEST="$(
    resolve_digest "logistics-mcp:${MCP_IMAGE_TAG}"
)" || fail "MCP image digest unavailable"

log "Resolving Agent image digest"

AGENT_DIGEST="$(
    resolve_digest "logistics-agent:${AGENT_IMAGE_TAG}"
)" || fail "Agent image digest unavailable"


# ==========================================
# Immutable image references
# ==========================================

MCP_IMAGE_REF="${ACR_SERVER}/logistics-mcp@${MCP_DIGEST}"

AGENT_IMAGE_REF="${ACR_SERVER}/logistics-agent@${AGENT_DIGEST}"

log "Container images published successfully"

printf 'MCP image:   %s\n' "$MCP_IMAGE_REF"
printf 'Agent image: %s\n' "$AGENT_IMAGE_REF"



# ==========================================
# Azure Container Apps Environment
# ==========================================

log "Creating Container Apps Environment"

if ! az containerapp env show \
    --name "$ACA_ENV" \
    --resource-group "$RG" \
    >/dev/null 2>&1
then
    az containerapp env create \
        --name "$ACA_ENV" \
        --resource-group "$RG" \
        --location "$LOCATION" \
        --logs-destination azure-monitor \
        --output none
fi

ACA_ENV_ID="$(
    az containerapp env show \
        --name "$ACA_ENV" \
        --resource-group "$RG" \
        --query id \
        --output tsv
)"

log "Container Apps Environment ready"


# ==========================================
# Azure Monitor diagnostic settings
# ==========================================

log "Configuring Azure Monitor integration"

az containerapp env update \
    --name "$ACA_ENV" \
    --resource-group "$RG" \
    --logs-destination azure-monitor \
    --output none

az monitor diagnostic-settings create \
    --name "diag-logistics-ai-${ENVIRONMENT}" \
    --resource "$ACA_ENV_ID" \
    --workspace "$LAW_ID" \
    --export-to-resource-specific true \
    --logs '[
        {
            "category": "ContainerAppConsoleLogs",
            "enabled": true
        },
        {
            "category": "ContainerAppSystemLogs",
            "enabled": true
        }
    ]' \
    --output none

log "Azure Monitor integration configured"


# ==========================================
# MCP Container App
# ==========================================

log "Deploying MCP Container App"

MCP_ENV_VARS=(
    "AZURE_CLIENT_ID=$MCP_CLIENT_ID"
    "AZURE_TABLE_ENDPOINT=$AZURE_TABLE_ENDPOINT"
    "MCP_HOST=0.0.0.0"
    "MCP_PORT=$MCP_PORT"
)

if ! az containerapp show \
    --name "$MCP_APP_NAME" \
    --resource-group "$RG" \
    >/dev/null 2>&1
then

    az containerapp create \
        --name "$MCP_APP_NAME" \
        --resource-group "$RG" \
        --environment "$ACA_ENV" \
        --image "$MCP_IMAGE_REF" \
        --user-assigned "$MCP_IDENTITY_ID" \
        --registry-server "$ACR_SERVER" \
        --registry-identity "$MCP_IDENTITY_ID" \
        --ingress internal \
        --target-port "$MCP_PORT" \
        --transport auto \
        --cpu "$MCP_CPU" \
        --memory "$MCP_MEMORY" \
        --min-replicas 1 \
        --max-replicas "$MAX_REPLICAS" \
        --revisions-mode single \
        --env-vars "${MCP_ENV_VARS[@]}" \
        --output none

else

    az containerapp update \
        --name "$MCP_APP_NAME" \
        --resource-group "$RG" \
        --image "$MCP_IMAGE_REF" \
        --cpu "$MCP_CPU" \
        --memory "$MCP_MEMORY" \
        --min-replicas 1 \
        --max-replicas "$MAX_REPLICAS" \
        --set-env-vars "${MCP_ENV_VARS[@]}" \
        --output none

fi

MCP_INTERNAL_URL="http://${MCP_APP_NAME}/mcp"

log "MCP Container App deployed"


# ==========================================
# Agent Container App
# ==========================================

log "Deploying Agent Container App"

AGENT_ENV_VARS=(
    "AZURE_CLIENT_ID=$AGENT_CLIENT_ID"
    "AZURE_OPENAI_BASE_URL=$AZURE_OPENAI_BASE_URL"
    "AZURE_SEARCH_ENDPOINT=$AZURE_SEARCH_ENDPOINT"
    "AZURE_SEARCH_INDEX=$AZURE_SEARCH_INDEX"
    "AZURE_TABLE_ENDPOINT=$AZURE_TABLE_ENDPOINT"
    "COSMOS_ENDPOINT=$COSMOS_ENDPOINT"
    "COSMOS_DATABASE=$COSMOS_DATABASE"
    "COSMOS_CONTAINER=$COSMOS_CONTAINER"
    "LAW_CUSTOMER_ID=$LAW_CUSTOMER_ID"
    "MCP_URL=$MCP_INTERNAL_URL"
    "FRONTEND_DIR=/app/frontend/dist"
    "EVALUATIONS_DIR=/app/evaluations"
)

if ! az containerapp show \
    --name "$AGENT_APP_NAME" \
    --resource-group "$RG" \
    >/dev/null 2>&1
then

    az containerapp create \
        --name "$AGENT_APP_NAME" \
        --resource-group "$RG" \
        --environment "$ACA_ENV" \
        --image "$AGENT_IMAGE_REF" \
        --user-assigned "$AGENT_IDENTITY_ID" \
        --registry-server "$ACR_SERVER" \
        --registry-identity "$AGENT_IDENTITY_ID" \
        --ingress internal \
        --target-port "$AGENT_PORT" \
        --transport auto \
        --cpu "$AGENT_CPU" \
        --memory "$AGENT_MEMORY" \
        --min-replicas 1 \
        --max-replicas "$MAX_REPLICAS" \
        --revisions-mode single \
        --env-vars "${AGENT_ENV_VARS[@]}" \
        --output none

else

    az containerapp update \
        --name "$AGENT_APP_NAME" \
        --resource-group "$RG" \
        --image "$AGENT_IMAGE_REF" \
        --cpu "$AGENT_CPU" \
        --memory "$AGENT_MEMORY" \
        --min-replicas 1 \
        --max-replicas "$MAX_REPLICAS" \
        --set-env-vars "${AGENT_ENV_VARS[@]}" \
        --output none

fi

log "Agent Container App deployed"


# ==========================================
# Revision readiness validation
# ==========================================

wait_for_revision() {

    local app_name="$1"
    local latest
    local ready
    local attempt=1

    log "Waiting for application readiness: $app_name"

    while (( attempt <= 60 )); do

        latest="$(
            az containerapp show \
                --name "$app_name" \
                --resource-group "$RG" \
                --query properties.latestRevisionName \
                --output tsv
        )"

        ready="$(
            az containerapp show \
                --name "$app_name" \
                --resource-group "$RG" \
                --query properties.latestReadyRevisionName \
                --output tsv
        )"

        if [[ -n "$latest" && "$latest" == "$ready" ]]; then

            log "Revision ready: $ready"

            return 0

        fi

        log "Waiting: latest=$latest ready=$ready"

        sleep 15

        attempt=$((attempt + 1))

    done

    fail "Container App failed to become ready: $app_name"
}

wait_for_revision "$MCP_APP_NAME"
wait_for_revision "$AGENT_APP_NAME"


# ==========================================
# Deployment summary
# ==========================================

az containerapp list \
    --resource-group "$RG" \
    --query "[].{
        Name:name,
        Revision:properties.latestReadyRevisionName,
        State:properties.runningStatus,
        External:properties.configuration.ingress.external
    }" \
    --output table

log "Container Apps deployment completed"


