# Azure CLI Cheatsheet

**Practical reference — Logistics AI Copilot and reusable Azure AI workloads**  
December 2026 · Bash / Zsh · Microsoft Entra ID authentication

This reference separates inspection commands from commands that change resources. It is based on the deployed demo, not a claim that every example has been tested on a fresh subscription. Run individual snippets, not the entire document as a script. Names and shell variables refer to your chosen environment.

## 1. Everyday essentials

```bash
az version
az login
az account list -o table
az account show --query '{Name:name,Subscription:id,Tenant:tenantId}' -o table
az account set --subscription "$AZURE_SUBSCRIPTION_ID"
az ad signed-in-user show --query id -o tsv
az extension list -o table
az extension show --name containerapp
az containerapp --help
```

Install or update an extension only when necessary: `az extension add --name containerapp` or `az extension update --name containerapp`. Pin a tested CLI/extension version for repeatable automation.

Project shortcut (from repository root):

```bash
source infra/load_env.sh cloud  # administration; not a private network tunnel
# or: source infra/load_env.sh local
```

### Output and JMESPath

```bash
az group list -o table
az resource list -g "$RG" -o json
az resource list -g "$RG" --query '[].{Name:name,Type:type,Region:location,Sku:sku.name}' -o table
az resource list -g "$RG" --query 'length(@)' -o tsv
az resource list -g "$RG" --query "[?type=='Microsoft.App/containerApps'].name" -o tsv
az group show -n "$RG" --query id -o tsv
```

`-g`: resource group; `-n`: name (where supported); `-o`: output format; `--query`: client-side JMESPath. Use `tsv` for scalar shell assignments, JSON for automation and table for humans. `--output none` suppresses normal output, not errors. `--debug` can expose sensitive request details; redact before sharing.

## 2. Resources and ARM

Inspection:

```bash
az group exists -n "$RG"
az group show -n "$RG"
az resource list -g "$RG" -o table
az resource show --ids "$STORAGE_ID"
az provider show -n Microsoft.App --query registrationState -o tsv
az account list-locations -o table
```

Provisioning (changes Azure state):

```bash
az provider register --namespace Microsoft.App --wait
az group create -n "$RG" -l "$LOCATION" --tags project=logistics-ai environment=dev
```

`az rest --method get --uri "https://management.azure.com${SEARCH_ID}?api-version=2023-11-01"` illustrates direct ARM access when CLI coverage is incomplete. PATCH/PUT/DELETE change resources; check the specific API version and schema first.

## 3. Identity and RBAC

```bash
az identity list -g "$RG" -o table
az identity show -g "$RG" -n id-logistics-agent \
  --query '{Resource:id,Principal:principalId,Client:clientId}' -o json
az role assignment list --assignee "$AGENT_PRINCIPAL_ID" --all \
  --query '[].{Role:roleDefinitionName,Scope:scope}' -o table
az role definition list --name 'Storage Table Data Reader' -o json
```

Create identity and grant one narrowly scoped role (changes state):

```bash
az identity create -g "$RG" -n id-logistics-agent -l "$LOCATION"
az role assignment create \
  --assignee-object-id "$AGENT_PRINCIPAL_ID" \
  --assignee-principal-type ServicePrincipal \
  --role 'Storage Table Data Reader' --scope "$STORAGE_ID"
```

Resource ID attaches the identity to an Azure resource; principal ID identifies the Entra object for role assignments; client ID selects the user-assigned identity in the SDK (`AZURE_CLIENT_ID`). Control-plane permissions do not automatically grant data-plane access. Use `DefaultAzureCredential` locally with Azure CLI and in ACA with the assigned identity. RBAC propagation can take time; check scope and principal before retrying. Do not grant Owner to fix a data-plane 403.

| Resource | Agent role | MCP role |
|---|---|---|
| ACR (RBAC registry) | AcrPull | AcrPull |
| Foundry | Cognitive Services OpenAI User | — |
| Search | Search Index Data Reader | — |
| Storage | Storage Table Data Reader | Storage Table Data Contributor |
| Cosmos | Native Built-in Data Contributor | — |
| Log Analytics | Log Analytics Reader | — |

ACR ABAC-enabled registries use different repository roles; inspect `roleAssignmentMode` before copying the role configuration.

## 4. Microsoft Foundry / Azure OpenAI

```bash
az cognitiveservices account list -g "$RG" -o table
az cognitiveservices account show -g "$RG" -n "$FOUNDRY_NAME"
az cognitiveservices account project list -g "$RG" -n "$FOUNDRY_NAME" -o table
az cognitiveservices account deployment list -g "$RG" -n "$FOUNDRY_NAME" \
  --query '[].{Name:name,Model:properties.model.name,Version:properties.model.version,Sku:sku.name,Capacity:sku.capacity}' -o table
az cognitiveservices usage list -l "$LOCATION" -o table
```

Create a model deployment (requires model availability and quota; incurs usage charges):

```bash
az cognitiveservices account deployment create \
  -g "$RG" -n "$FOUNDRY_NAME" --deployment-name logistics-chat \
  --model-name gpt-4.1-mini --model-version 2025-04-14 \
  --model-format OpenAI --sku-name GlobalStandard --sku-capacity 10
```

Historical baseline: chat `gpt-4.1-mini` version `2025-04-14`; embeddings `text-embedding-3-small` version `1`, 1536 dimensions; both GlobalStandard capacity 10. Model availability and capacity units depend on model and region. Use deployment name, not model name, in inference requests. The project uses `https://${FOUNDRY_NAME}.openai.azure.com/openai/v1/` and token scope `https://cognitiveservices.azure.com/.default`.

## 5. Storage: Blob and Table

```bash
az storage account show -g "$RG" -n "$STORAGE_NAME" \
  --query '{Sku:sku.name,SharedKey:allowSharedKeyAccess,Endpoints:primaryEndpoints}' -o json
az storage container list --account-name "$STORAGE_NAME" --auth-mode login -o table
az storage blob list --account-name "$STORAGE_NAME" -c policies --auth-mode login -o table
az storage table list --account-name "$STORAGE_NAME" --auth-mode login -o table
az storage entity query --account-name "$STORAGE_NAME" --table-name Shipments \
  --auth-mode login --num-results 10 -o json
az storage entity show --account-name "$STORAGE_NAME" --table-name Shipments \
  --partition-key Chicago --row-key S001 --auth-mode login
```

Write examples (data changes):

```bash
az storage container create --account-name "$STORAGE_NAME" -n policies --auth-mode login
az storage blob upload --account-name "$STORAGE_NAME" -c policies \
  -n approval_policy.md --file "$POLICIES_DIR/approval_policy.md" --auth-mode login
az storage table create --account-name "$STORAGE_NAME" -n Proposals --auth-mode login
```

Blob stores policy documents. Tables store operational entities keyed by PartitionKey + RowKey. For this demo the partition is origin; proposal RowKey is a UUID. Do not reseed existing business data blindly. Use ETag conditional updates for concurrent decisions. `--auth-mode login` avoids account keys.

## 6. Azure AI Search

```bash
az search service list -g "$RG" -o table
az search service show -g "$RG" -n "$SEARCH_NAME" \
  --query '{Sku:sku.name,Region:location,LocalAuthDisabled:disableLocalAuth,Replicas:replicaCount,Partitions:partitionCount}' -o json
```

Create a free service if regional capacity permits (changes state):

```bash
az search service create -g "$RG" -n "$SEARCH_NAME" -l "$SEARCH_LOCATION" \
  --sku free --partition-count 1 --replica-count 1
```

Index and document operations in this project use the Python SDK, not ARM. Local initialization (writes index and consumes embedding tokens):

```bash
source infra/load_env.sh local
python -m scripts.create_search_index
python -m scripts.ingest_policies
python -m scripts.test_retrieval
```

Project baseline: East US (free capacity unavailable in East US 2 during setup), HNSW/cosine, 1536 dimensions, hybrid lexical/vector search with reciprocal rank fusion. Similar RRF scores are not cosine similarities or calibrated probabilities.

## 7. Cosmos DB NoSQL

```bash
az cosmosdb show -g "$RG" -n "$COSMOS_NAME" \
  --query '{Endpoint:documentEndpoint,Capabilities:capabilities,DisableLocalAuth:disableLocalAuth}' -o json
az cosmosdb sql database list -g "$RG" -a "$COSMOS_NAME" -o table
az cosmosdb sql container list -g "$RG" -a "$COSMOS_NAME" -d logistics-agent -o table
az cosmosdb sql container show -g "$RG" -a "$COSMOS_NAME" -d logistics-agent -n checkpoints
az cosmosdb sql role assignment list -g "$RG" -a "$COSMOS_NAME" -o table
az cosmosdb sql role definition list -g "$RG" -a "$COSMOS_NAME" -o table
```

Native data-plane assignment (changes permissions):

```bash
az cosmosdb sql role assignment create -g "$RG" -a "$COSMOS_NAME" \
  --principal-id "$AGENT_PRINCIPAL_ID" \
  --role-definition-id "$COSMOS_ROLE_ID" --scope /
```

`COSMOS_ROLE_ID` is the account-scoped role definition ending in `00000000-0000-0000-0000-000000000002`. Prefer narrower scope in production when supported. This is not `az role assignment create`. Serverless charges for actual requests and storage; no fixed RU/s was provisioned. LangGraph stores checkpoints under `/partition_key`; use the SDK for item inspection.

## 8. Container Registry and Docker

```bash
az acr show -g "$RG" -n "$ACR_NAME" --query '{Server:loginServer,Sku:sku.name,Admin:adminUserEnabled,Mode:roleAssignmentMode}' -o json
az acr repository list -n "$ACR_NAME" -o table
az acr repository show-tags -n "$ACR_NAME" --repository logistics-agent -o table
az acr manifest show-metadata --registry "$ACR_NAME" --name logistics-agent:v4 --query digest -o tsv
```

Build and publish (changes local image and registry):

```bash
az acr login -n "$ACR_NAME"
docker build --platform linux/amd64 -f Dockerfile.agent -t "$ACR_SERVER/logistics-agent:v4" .
docker push "$ACR_SERVER/logistics-agent:v4"
AGENT_DIGEST=$(az acr manifest show-metadata --registry "$ACR_NAME" --name logistics-agent:v4 --query digest -o tsv)
```

Prepare `evaluation_snapshot/` from the historical JSON before building the agent. MCP uses `Dockerfile.mcp`. Validate the digest starts with `sha256:` and contains 64 hexadecimal characters before deploying. Tags are mutable; deploy by digest. ACR Tasks failed in this subscription, so local Docker was used. Never enable registry admin credentials merely to bypass a managed identity issue.

## 9. Azure Container Apps

```bash
az containerapp env list -g "$RG" -o table
az containerapp list -g "$RG" -o table
az containerapp show -g "$RG" -n "$AGENT_APP_NAME" \
  --query '{Latest:properties.latestRevisionName,Ready:properties.latestReadyRevisionName,State:properties.runningStatus,Image:properties.template.containers[0].image}' -o json
az containerapp revision list -g "$RG" -n "$AGENT_APP_NAME" -o table
az containerapp replica list -g "$RG" -n "$AGENT_APP_NAME" --revision "$REVISION" -o table
az containerapp ingress show -g "$RG" -n "$AGENT_APP_NAME"
```

Deploy immutable image (changes revision; use a new suffix if specifying one):

```bash
az containerapp update -g "$RG" -n "$AGENT_APP_NAME" \
  --image "$ACR_SERVER/logistics-agent@$AGENT_DIGEST" \
  --min-replicas 1 --max-replicas 1
```

Set additional environment variables without replacing all existing ones:

```bash
az containerapp update -g "$RG" -n "$AGENT_APP_NAME" \
  --set-env-vars LAW_CUSTOMER_ID="$LAW_CUSTOMER_ID"
```

Inspect recent logs and enter an active replica:

```bash
az containerapp logs show -g "$RG" -n "$AGENT_APP_NAME" --type system --tail 50
az containerapp logs show -g "$RG" -n "$AGENT_APP_NAME" --revision "$REVISION" --type console --tail 100
az containerapp logs show -g "$RG" -n "$AGENT_APP_NAME" --type console --follow
az containerapp exec -g "$RG" -n "$AGENT_APP_NAME" --command /bin/sh
```

Inside agent: `python -c 'import urllib.request; print(urllib.request.urlopen("http://127.0.0.1:8080/api/health").read())'`.

Latest revision must match latest ready revision in our single-revision setup. Check replicas and actual API responses too. `exec` cannot wake a scaled-to-zero app; trigger authorized HTTP traffic or temporarily set minimum replicas to 1. Internal MCP URL is `http://app-logistics-mcp/mcp`; ingress routes to port 8000. Agent target port 8080.

## 10. Networking and access

Inspect rules first:

```bash
az containerapp ingress access-restriction list -g "$RG" -n "$AGENT_APP_NAME" -o table
```

Grant guest access (changes access policy; use a verified public IPv4):

```bash
az containerapp ingress access-restriction set -g "$RG" -n "$AGENT_APP_NAME" \
  --rule-name allow-guest-01 --ip-address "${GUEST_IP}/32" --action Allow
```

Enable external HTTPS only after verifying an allowlist is present:

```bash
az containerapp ingress update -g "$RG" -n "$AGENT_APP_NAME" \
  --type external --target-port 8080 --transport auto --allow-insecure false
APP_URL="https://$(az containerapp show -g "$RG" -n "$AGENT_APP_NAME" --query properties.configuration.ingress.fqdn -o tsv)"
curl -fsS "$APP_URL/api/health"
```

Revoke guest (keep at least one verified Allow rule or switch ingress internal FIRST; removing the last rule can open access):

```bash
az containerapp ingress access-restriction remove -g "$RG" -n "$AGENT_APP_NAME" --rule-name allow-guest-01
```

IP allowlisting is not user authentication. All authorized guests can mutate demo data and consume tokens. Never expose the MCP publicly. Use Entra authentication and application authorization for production.

## 11. Azure Monitor / Log Analytics

```bash
az monitor log-analytics workspace show -g "$RG" --workspace-name "$LAW_NAME" \
  --query '{Id:id,CustomerId:customerId,Retention:retentionInDays}' -o json
az monitor diagnostic-settings list --resource "$ACA_ENV_ID" -o json
az monitor diagnostic-settings categories list --resource "$ACA_ENV_ID" -o table
```

Our environment uses Azure Monitor destination and resource-specific diagnostic logs. Workspace resource ID is for ARM; customer ID is for querying logs.

```bash
az monitor log-analytics query --workspace "$LAW_CUSTOMER_ID" --analytics-query '
ContainerAppConsoleLogs
| where TimeGenerated > ago(24h)
| where ContainerAppName == "app-logistics-agent"
| extend data = parse_json(Log)
| where isnotempty(data.event)
| summarize Events=count(), Tokens=sum(tolong(data.total_tokens)), LastEvent=max(TimeGenerated)
    by RevisionName, Event=tostring(data.event)
| order by LastEvent desc
' -o table
```

Latency and ingestion diagnostics (KQL):

```kusto
ContainerAppConsoleLogs
| where TimeGenerated > ago(24h)
| where ContainerAppName == "app-logistics-agent"
| extend d = parse_json(Log)
| where isnotempty(d.event)
| extend latency = todouble(d.latency_ms)
| summarize Events=count(), AvgMs=avg(latency), P95Ms=percentile(latency,95)
    by Event=tostring(d.event)
```

```kusto
ContainerAppConsoleLogs
| where TimeGenerated > ago(24h)
| where ContainerAppName == "app-logistics-agent"
| project TimeGenerated, IngestedAt=ingestion_time(), RevisionName, Log
| order by TimeGenerated desc
| take 50
```

If JSON parsing yields no events, inspect raw Log before altering the query. CLI streaming logs can show an `F ` prefix which need not appear in stored Log Analytics rows. Logs are eventually ingested; local Uvicorn logs are not automatically collected. Token totals cover instrumented LLM calls only, not all Azure billing. Workflow start/completion event counts are not a reliable success rate for suspended HITL flows.

## 12. Troubleshooting quick reference

| Symptom | First check | Typical next step |
|---|---|---|
| 401 | CLI session / selected credential | Login again, inspect token audience without printing tokens |
| 403 | Principal, role and scope | Check data-plane RBAC and propagation |
| 429 | Model quotas / rate | Reduce concurrency, respect Retry-After, backoff |
| Search free SKU unavailable | Region and quota | Try permitted alternate region |
| ImagePullBackOff | ACR tag/digest, identity, registry role | Verify push and registry access |
| MANIFEST_UNKNOWN | Remote manifest | Push missing image; deploy verified digest |
| Latest != Ready | System logs / revisions | Fix startup, image or probes before promotion |
| No replica for exec | Scale configuration | Wake via HTTP or temporarily min=1 |
| MCP connection refused | Server status and URL | Distinguish localhost from internal ACA hostname |
| Local TLS verification error | Python trust store | Use certifi CA bundle, never disable verification |
| Observability appears frozen | Console logs then KQL then endpoint | Allow for ingestion; compare revision and timestamps |
| React blank page | Browser console / dependency tree | Check build, assets and duplicate React instances |
| Review conflict | Thread state and ETag | Inspect persistent checkpoint; do not blindly replay writes |

Useful ARM activity log inspection:

```bash
az monitor activity-log list --resource-group "$RG" --offset 24h --status Failed -o table
```

## 13. Costs and lifecycle

Read current scaling configuration:

```bash
az containerapp list -g "$RG" --query '[].{Name:name,Min:properties.template.scale.minReplicas,Max:properties.template.scale.maxReplicas}' -o table
```

Reduce idle compute (changes revisions; traffic can wake apps):

```bash
for app in "$AGENT_APP_NAME" "$MCP_APP_NAME"; do
  az containerapp update -g "$RG" -n "$app" --min-replicas 0 --max-replicas 1
done
```

For a true pause, close demo tabs (health polling can wake the agent) and consider `az containerapp stop -g "$RG" -n "$AGENT_APP_NAME"` and the same for MCP; resume with `az containerapp start`. Verify availability and running status after restarting. These commands do not delete data. ACR, storage, Cosmos, logs and other services can still incur charges. Use Azure Cost Management + Billing to check actual charges, budgets and alerts; budgets are not hard spending caps.

Safe inventory before removal:

```bash
bash infra/cleanup.sh preview
```

**Destructive:** `bash infra/cleanup.sh destroy` deletes the entire resource group after confirmation. Verify subscription, inventory and backups first. Soft-deleted resources may persist; do not purge automatically. Do not run destroy just to reduce idle compute.

## 14. Project-specific validation commands

```bash
bash -n infra/deploy.sh
bash -n infra/cleanup.sh
bash infra/cleanup.sh preview
source infra/load_env.sh local
# Run in separate terminals:
python -m services.logistics_mcp.server
python -m uvicorn services.logistics_agent.api:app --host 127.0.0.1 --port 8080
```

```bash
for path in / /api/health /api/operations /api/observability /api/evaluations; do
  curl -fsS -o /dev/null -w "$path %{http_code}\n" "$APP_URL$path"
done
curl -fsS "$APP_URL/api/chat" -H 'Content-Type: application/json' \
  -d '{"question":"What is the maximum truck capacity under our policy?"}'
```

Chat incurs tokens. Generating proposals and approving/rejecting changes Table Storage; avoid using those requests as read-only health checks. Evaluation dashboard is a historical snapshot. Full fresh-subscription deployment and comprehensive regression gating have not been certified.

## Official references

- [Azure CLI reference](https://learn.microsoft.com/cli/azure/)
- [Foundry resource setup](https://learn.microsoft.com/en-us/azure/foundry/tutorials/quickstart-create-foundry-resources)
- [Cognitive Services CLI](https://learn.microsoft.com/cli/azure/cognitiveservices/account)
- [Storage CLI](https://learn.microsoft.com/cli/azure/storage)
- [Search CLI](https://learn.microsoft.com/cli/azure/search)
- [Cosmos DB native RBAC](https://learn.microsoft.com/azure/cosmos-db/how-to-connect-role-based-access-control)
- [ACR manifests](https://learn.microsoft.com/cli/azure/acr/manifest)
- [Container Apps CLI](https://learn.microsoft.com/cli/azure/containerapp)
- [Container Apps deployment troubleshooting](https://learn.microsoft.com/en-us/azure/container-apps/troubleshoot-deployment-errors)
- [Container Apps access restrictions](https://learn.microsoft.com/en-us/cli/azure/containerapp/ingress/access-restriction)
- [Container Apps logs](https://learn.microsoft.com/cli/azure/containerapp/logs)
- [Monitor CLI](https://learn.microsoft.com/cli/azure/monitor)
