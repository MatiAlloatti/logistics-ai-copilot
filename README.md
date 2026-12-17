# Logistics AI Copilot

A cloud-native reference implementation of an AI-assisted shipment consolidation workflow on Microsoft Azure. The application combines retrieval-augmented generation (RAG), tool calling through the Model Context Protocol (MCP), persistent agent orchestration, human approval, operational dashboards, and evaluation tooling.

> Status: deployed and functionally validated as a development/demo environment. Not a production-ready logistics optimization system. Full clean-room infrastructure reconstruction has not yet been tested.

## Overview

Logistics teams need to identify shipment consolidation opportunities while respecting operational policies and approval requirements. This project demonstrates how an AI agent can retrieve relevant policies, inspect scheduled shipments, propose consolidations, and pause for a human decision before recording that decision in persistent storage.

The demo contains eight scheduled shipments across three routes. Consolidation proposals use a simplified rule-based grouping and a synthetic 25% savings assumption, not a transportation optimization solver. Approval records a decision; it does not dispatch trucks or alter shipment execution state.

### Application workspaces

| Workspace | Purpose | Data source |
|---|---|---|
| Operations | Shipment inventory, routes, proposal history and status | Azure Table Storage |
| AI Copilot | Policy questions, shipment inspection, proposal generation and review | Azure AI Foundry, Azure AI Search, MCP, Cosmos DB |
| Observability | Workflow events, latency, token usage and tool calls | Azure Monitor / Log Analytics |
| Evaluations | Deterministic, retrieval, semantic and HITL evaluation results | Historical JSON snapshot packaged with the application |

## Architecture

```mermaid
flowchart TD
    U[Browser] -->|HTTPS / IP allowlist| A[Agent Container App]
    subgraph ACA[Azure Container Apps Environment]
        A --> UI[React static frontend]
        A --> API[FastAPI]
        API --> G[LangGraph agent]
        G -->|Streamable HTTP / internal ingress| M[MCP Container App]
    end
    G -->|Chat inference and embeddings| F[Azure AI Foundry]
    G -->|Hybrid retrieval| S[Azure AI Search]
    G <-->|Durable checkpoints| C[Cosmos DB]
    M <-->|Read / write| T[Azure Table Storage]
    API -->|Read only| T
    API -->|KQL queries| L[Log Analytics]
    A -->|Structured console logs| L
    M -->|Console logs| L
    API --> E[Packaged evaluation snapshots]
    B[Blob Storage: policies] --> I[Ingestion scripts]
    I -->|Generate embeddings| F
    I -->|Index policies| S
    R[Azure Container Registry] -.->|Image pull by digest| A
    R -.->|Image pull by digest| M
```

The frontend and API share one Container App and origin. React is compiled in a Node.js build stage and served by FastAPI in a non-root Python runtime. MCP runs independently with internal ingress. The two applications use separate user-assigned managed identities.

### Technology stack

- **Frontend:** React, TypeScript, Vite, Recharts, Lucide.
- **Backend:** Python 3.12, FastAPI, Uvicorn.
- **AI orchestration:** LangGraph, LangChain OpenAI integration, MCP SDK.
- **Models:** GPT-4.1-mini and text-embedding-3-small via Azure AI Foundry.
- **Retrieval:** Azure AI Search, HNSW vector indexing, cosine similarity, hybrid keyword/vector retrieval.
- **Persistence:** Azure Table Storage for business entities; Azure Cosmos DB for agent checkpoints; Blob Storage for policies.
- **Infrastructure:** Azure CLI, Bash, Docker, Azure Container Registry, Azure Container Apps.
- **Security:** Microsoft Entra ID, DefaultAzureCredential, managed identities, resource-scoped RBAC and restricted HTTPS ingress.
- **Quality and telemetry:** structured logging, Azure Monitor, KQL, deterministic tests, LLM-as-a-judge, Azure AI Evaluation SDK.

## Azure infrastructure baseline

The validated demo uses one resource group and the following twelve resources. Names and globally unique suffixes are environment-specific.

| Resource | Configuration | Region |
|---|---|---|
| Azure AI Foundry account | AIServices, S0 | East US 2 |
| Foundry project | logistics-ai-copilot | East US 2 |
| Storage account | StorageV2, Standard LRS | East US 2 |
| Azure AI Search | Free, one partition and replica | East US |
| Azure Container Registry | Basic | East US 2 |
| Cosmos DB | NoSQL, serverless, Session consistency | East US 2 |
| Log Analytics workspace | PerGB2018, 30-day retention | East US 2 |
| Container Apps environment | Consumption | East US 2 |
| Agent Container App | 0.5 vCPU, 1 GiB, port 8080 | East US 2 |
| MCP Container App | 0.5 vCPU, 1 GiB, port 8000 | East US 2 |
| Agent managed identity | User-assigned | East US 2 |
| MCP managed identity | User-assigned | East US 2 |

AI Search was placed in East US because free-tier capacity was unavailable in East US 2 during the original deployment. Availability, quotas and model versions must be rechecked when recreating the environment.

| Model deployment | Model | Version | SKU | Capacity setting |
|---|---|---|---|---:|
| logistics-chat | gpt-4.1-mini | 2025-04-14 | GlobalStandard | 10 |
| logistics-embeddings | text-embedding-3-small | 1 | GlobalStandard | 10 |

Embedding dimension: 1536. Model names, deployment names and dimensions must remain consistent with the application and search index. Capacity values are Azure deployment settings, not a guarantee of throughput.

## AI workflow

```mermaid
flowchart TD
    START([Question]) --> R[Retrieve business policies]
    R --> A[Agent / LLM]
    A --> Q{Tool calls?}
    Q -->|No| END([Answer])
    Q -->|Yes| T[Execute allowed MCP tools]
    T --> P{New proposals?}
    P -->|No| A
    P -->|Yes| H[Persist checkpoint and interrupt]
    H --> D[Human approves or rejects]
    D --> W[Deterministically record decisions via MCP]
    W --> DONE([Completed])
```

1. A chat request creates a unique workflow thread.
2. The retrieval node obtains relevant policy documents from the hybrid search index.
3. The LLM receives policy context and schemas of permitted MCP tools.
4. Tool calls are routed through MCP to the business service.
5. If consolidation proposals are created, LangGraph interrupts the workflow and persists its state in Cosmos DB.
6. A human submits an approval or rejection for the pending batch.
7. A deterministic graph node records each decision through MCP; the decision tool is not exposed to autonomous LLM tool execution.
8. The review results are returned to the UI and reflected in Operations.

The graph uses a recursion limit and an explicit tool allowlist. These are useful guardrails, not a complete security boundary. The demo reviewer is simulated, and batch approval is not atomic.

### MCP tool catalog

| Tool | Purpose | Agent access |
|---|---|---|
| `get_shipments` | List shipment records | LLM tool |
| `get_shipment_details` | Retrieve a shipment by origin and ID | LLM tool |
| `propose_consolidation` | Create pending consolidation proposals | LLM tool |
| `record_proposal_decision` | Record approved/rejected status, reviewer and timestamp | Deterministic review node only |

Decision recording uses ETag-based optimistic concurrency to prevent stale updates to individual proposals. Duplicate generation and fully idempotent recovery are not implemented.

## Retrieval and data model

### Policy ingestion

The three source documents are stored in the `policies` Blob container:

- `approval_policy.md`
- `consolitadion_policy.md` (original filename retained for compatibility)
- `delivery_sla.md`

The ingestion scripts read policies, generate embeddings and populate `logistics-policies` in Azure AI Search. Each policy is indexed as one document with `id`, `source`, `content` and `content_vector` fields. Hybrid retrieval combines textual and vector queries using Azure AI Search ranking. The demo retrieves the top three results; the small corpus makes this a deliberately limited retrieval benchmark.

Policy context includes same-route consolidation, a 10,000 kg capacity limit, minimum 15% savings, cargo compatibility, delivery SLA requirements and human approval rules. Not all policy constraints are enforced deterministically by the simplified proposal generator; notably, actual SLA calculations and cost optimization are not implemented.

### Persistent business data

| Table | PartitionKey | RowKey | Purpose |
|---|---|---|---|
| Shipments | Origin | Shipment ID | Scheduled shipment records |
| Proposals | Origin | Proposal UUID | Proposed consolidations and review status |

Proposal records include shipment IDs, route, weight, original and proposed costs, estimated savings, status and optional review metadata. States: `pending_approval`, `approved`, `rejected`.

The seed dataset includes:

| Route | Shipments | Combined weight |
|---|---:|---:|
| Chicago → Detroit | 3 | 5,200 kg |
| Chicago → Boston | 2 | 3,900 kg |
| New York → Boston | 3 | 8,200 kg |

The initial synthetic scenario produces three opportunities with $7,550 combined original transportation cost and $1,887.50 estimated savings. Historical proposals may contain multiple copies of the same opportunity; their savings must not be summed as realized business value.

### Agent persistence

Cosmos DB database: `logistics-agent`; container: `checkpoints`; partition key: `/partition_key`. The LangGraph Cosmos DB checkpointer allows a workflow to persist across process and container restarts. Cross-process review and recovery after an MCP failure were demonstrated. Recovery in that failure scenario required direct graph invocation; a general recovery API is not implemented.

## Security model

The runtime uses Microsoft Entra authentication rather than embedded service keys or connection strings. Local development uses `DefaultAzureCredential` with an authenticated Azure CLI session; deployed services use their user-assigned managed identities through `AZURE_CLIENT_ID`.

| Resource | Agent identity | MCP identity |
|---|---|---|
| ACR | AcrPull | AcrPull |
| AI Foundry | Cognitive Services OpenAI User | — |
| AI Search | Search Index Data Reader | — |
| Storage account | Storage Table Data Reader | Storage Table Data Contributor |
| Cosmos DB | Native Built-in Data Contributor | — |
| Log Analytics | Log Analytics Reader | — |

Provisioning and ingestion use additional deployment-user permissions, including Blob and Table data contributor roles, Search management and index contributor roles, model inference and registry push access. Cosmos DB data-plane roles are assigned separately from Azure Resource Manager RBAC.

Storage, AI Search and Cosmos DB are configured without local/shared-key authentication in the demo. ACR admin access is disabled. Azure resource IDs identify resources, principal IDs identify RBAC subjects, and client IDs select user-assigned managed identities at runtime.

**Network boundary:** only the Agent app has optional external HTTPS ingress, protected by an IPv4 allowlist. MCP uses internal ingress and the hostname `http://app-logistics-mcp/mcp`. IP allowlisting is not individual authentication; all authorized visitors share application privileges and state. Internal ingress does not constitute service-to-service authentication. Do not expose this demo unrestricted to the internet.

## Repository layout

```text
.
├── services/
│   ├── logistics_agent/
│   │   ├── api.py
│   │   ├── graph.py
│   │   ├── retrieval.py
│   │   ├── tools.py
│   │   ├── checkpoint.py
│   │   ├── telemetry.py
│   │   ├── operations.py
│   │   ├── observability.py
│   │   └── evaluation_report.py
│   └── logistics_mcp/
│       └── server.py
├── frontend/
│   ├── src/
│   ├── package.json
│   └── package-lock.json
├── evaluations/          # Dataset, runners and historical results
├── scripts/              # Ingestion, seeding and validation
├── infra/
│   ├── config.env.example
│   ├── deploy.sh
│   ├── cleanup.sh
│   └── load_env.sh
├── docs/                 # Additional documentation
├── Dockerfile.agent
├── Dockerfile.mcp
├── requirements-agent.txt
├── requirements-mcp.txt
├── .env.example
├── .dockerignore
├── .gitignore
└── README.md
```

Generated directories (`.venv`, `node_modules`, `dist`, `evaluation_snapshot`) and environment-specific configuration are excluded from version control. The original policy directory is configured through `POLICIES_DIR`.

## Getting started

### Prerequisites

- An Azure subscription with sufficient quotas and permission to create resources and assign roles.
- Azure CLI with the Container Apps extension and supported Foundry commands.
- Python 3.12, Node.js 24, npm and Docker.
- Bash for infrastructure scripts; Bash or Zsh for the environment loader.
- An authenticated Azure CLI user with the required data-plane permissions.

```bash
az login
az account show --output table
az extension add --name containerapp --upgrade
```

### Provision a new environment (experimental)

```bash
cp infra/config.env.example infra/config.env
# Edit subscription, environment name, unique suffix and POLICIES_DIR.
# Leave external ingress disabled unless an explicit IP is configured.
bash -n infra/deploy.sh
bash infra/deploy.sh
```

The script provisions resources, configures identities and roles, initializes data, builds and publishes images, creates Container Apps, configures diagnostics and optionally enables restricted ingress. It exports `.env.azure` and applies the selected replica configuration.

**Important:** the original infrastructure was built and validated incrementally. The consolidated script has been syntax-checked in stages but has not been exercised end-to-end on a clean subscription. Review command compatibility, script configuration contracts, quotas, unique resource names and permissions before running it. Do not use it as an automatic reconciliation tool for an existing environment. Choose a new resource group/environment to avoid mixing resources with an existing deployment. The script can incur Azure charges.

### Local development against an existing environment

Populate `.env.azure` using the deployment-generated file or manually configure it from `.env.example`. Keep this file private; it contains environment-specific identifiers and endpoints. Do not overwrite a working configuration with the template.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-agent.txt -r requirements-mcp.txt azure-storage-blob
```

Terminal 1 — MCP:

```bash
source infra/load_env.sh local
python -m services.logistics_mcp.server
```

Terminal 2 — Agent:

```bash
source infra/load_env.sh local
python -m uvicorn services.logistics_agent.api:app --host 127.0.0.1 --port 8080
```

Terminal 3 — React development server:

```bash
cd frontend
npm ci
npm run dev
```

Open `http://127.0.0.1:5173`. Vite proxies `/api/*` to FastAPI. For a unified production-style local run, execute `npm run build` inside `frontend`, then restart FastAPI and open `http://127.0.0.1:8080/` instead.

The local agent uses cloud models and data services, so local requests can incur Azure charges and mutate the shared development dataset. Local console telemetry is not automatically exported to the deployed Container Apps Log Analytics workspace.

### Cloud administration

```bash
source infra/load_env.sh cloud
az containerapp list --resource-group "$RG" --output table
```

Cloud mode configures administrative environment variables; it does not provide a tunnel into the private Container Apps network.

## API reference

The backend preserves its original routes and exposes corresponding `/api/*` aliases for the frontend. FastAPI serves the compiled React application at `/`.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | Basic application health |
| GET | `/api/operations` | Shipment and proposal dashboard data |
| POST | `/api/chat` | Execute a new agent workflow |
| POST | `/api/review` | Resume a pending workflow with a human decision |
| GET | `/api/observability` | Aggregate cloud telemetry |
| GET | `/api/evaluations` | Read packaged evaluation results |

Example read-only chat request:

```bash
curl -fsS http://127.0.0.1:8080/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"question":"What are the shipment consolidation rules?"}'
```

Example review request (mutates the development dataset; requires a real pending thread ID):

```bash
curl -fsS http://127.0.0.1:8080/api/review \
  -H 'Content-Type: application/json' \
  -d '{"thread_id":"<pending-thread-id>","decision":"approved","reviewer":"demo-reviewer"}'
```

An interrupted chat returns a thread ID and review payload. Review resumes the persisted thread. Unknown threads and threads no longer awaiting review are handled as error cases. The frontend supports batch approval/rejection, not individual proposal selection.

## Container deployment

The MCP service uses its own Python image. The agent image uses a multistage Docker build: Node.js compiles React; Python serves the backend and static assets without a Node.js runtime. Both services run as non-root users.

The validated deployment used agent v4 and MCP v2, published through local Docker builds targeting `linux/amd64`. ACR Tasks was unavailable in the original subscription. Container Apps reference immutable SHA256 image digests rather than relying on mutable version tags.

The deployment process prepares `evaluation_snapshot/` from existing evaluation JSON files, builds both images, validates the agent image, pushes to ACR, resolves image digests and waits for the latest revision to become ready. For manual rebuilds, prepare the snapshot as specified in `Dockerfile.agent` before building.

```bash
az containerapp list --resource-group "$RG" \
  --query '[].{Name:name,Latest:properties.latestRevisionName,Ready:properties.latestReadyRevisionName}' \
  --output table
```

The latest revision should match the latest ready revision. This check alone does not establish functional correctness; run HTTP and end-to-end smoke tests as well.

## Observability

The agent writes structured JSON events to its console. Container Apps forwards console and system logs to Azure Monitor through environment diagnostic settings. The API queries `ContainerAppConsoleLogs` in Log Analytics using the Azure Monitor Query SDK and KQL.

| Event | Information |
|---|---|
| `workflow_started` | Workflow thread |
| `retrieval_completed` | Retrieval latency, document count and sources |
| `llm_completed` | Model, latency, input/output/total tokens, tool call count |
| `tool_completed` | Tool, latency and execution outcome |
| `human_review_requested` | Pending approval and proposal count |
| `human_review_received` | Review decision |
| `workflow_resumed` | Resumed workflow |
| `workflow_completed` | Completion phase and latency |
| `workflow_failed` | Error type and phase |

Example query:

```kusto
ContainerAppConsoleLogs
| where TimeGenerated > ago(24h)
| where ContainerAppName == 'app-logistics-agent'
| extend data = parse_json(Log)
| where isnotempty(data.event)
| summarize Events = count(),
    Tokens = sum(tolong(data.total_tokens)),
    LastEvent = max(TimeGenerated)
    by RevisionName, Event = tostring(data.event)
| order by LastEvent desc
```

The dashboard aggregates events from the last 24 hours, including average and p95 latency and input/output token distribution. It is near-real-time, subject to ingestion delay. Token counts represent logged agent LLM calls, not total Azure billing or embedding usage. Workflow event counts are not a unique-thread success rate, particularly when reviews are suspended and resumed.

A historical cloud smoke test recorded 3 initial workflows, 5 LLM calls, 2 MCP calls, 4,493 LLM tokens and approximately 5.40 seconds mean workflow latency. The sample is too small to establish a performance SLA. Later v4 testing confirmed fresh events and token counts were ingested and reflected in the dashboard.

## Evaluation framework

The project includes a small golden dataset and multiple evaluation layers:

| Layer | Confirmed historical result |
|---|---|
| Deterministic checks | 8/8 cases passed |
| Retrieval | Four labeled queries; P@1 = 1.0, R@1 = 1.0, MRR = 1.0 |
| LLM-as-a-judge | 8/8 passed; mean correctness, completeness and relevance = 5/5 |
| HITL | 2/2 scenarios, 18/18 assertions |
| Azure AI Evaluation | Native evaluators integrated; complete aggregate run not independently confirmed |
| Regression gate | Script prepared; execution result not independently confirmed |

Retrieval precision at K=2 and K=3 was 0.50 and approximately 0.33, respectively, with recall remaining 1.0. These measurements reflect a three-document corpus and limited labels. The custom semantic judge uses the same model family as the agent, so its scores are not independent proof of quality.

Run evaluations against a dedicated development/test dataset:

```bash
source infra/load_env.sh local
# Start the MCP service in another terminal first.
python -m evaluations.runner
python -m evaluations.retrieval_report
python -m evaluations.semantic_report
python -m evaluations.hitl_report
python -m evaluations.regression
```

Optional native evaluation (requires `azure-ai-evaluation`):

```bash
python -m pip install azure-ai-evaluation
python -m evaluations.export_foundry_dataset
python -m evaluations.foundry_report
```

These commands may consume model quota and incur costs. HITL tests create and modify proposals in the configured Azure tables. Native evaluation was adjusted to run sequentially after rate-limit errors. Inspect results and use isolated test resources before running against shared environments.

The Evaluation dashboard displays historical artifacts included in the agent image. Refresh rereads the snapshot; it does not rerun evaluations. The regression script checks stored results and is not yet a CI/CD promotion gate tied to an immutable build.

## Validation status

| Validation | Status |
|---|---|
| Local RAG and MCP | Passed |
| Persistent checkpoint across processes | Passed |
| Cloud agent / MCP integration and review | Passed |
| Cloud v4 HTTP smoke tests (five endpoints) | Passed |
| Cloud browser acceptance and dynamic telemetry | Passed, user-confirmed |
| Infrastructure Bash syntax | Checked incrementally; rerun against final files |
| Cleanup preview | Passed; no deletion performed |
| Environment loader (local and cloud) | Passed |
| Full fresh deployment using consolidated script | Not executed |
| Automated CI/CD and comprehensive security tests | Not implemented |

## Operations and cost management

To reduce idle container compute consumption, set both applications to a minimum of zero replicas:

```bash
source infra/load_env.sh cloud
for app in "$AGENT_APP_NAME" "$MCP_APP_NAME"; do
  az containerapp update --name "$app" --resource-group "$RG" \
    --min-replicas 0 --max-replicas 1 --output none
done
```

HTTP traffic can wake the applications; browser health polling may prevent scale-to-zero while the application is open. Cold starts are expected. Scale-to-zero does not eliminate registry, storage, database, logging or model-related charges. Monitor Azure Cost Management and configured budgets. Budget alerts do not constitute a hard spending cap.

To restore warm replicas, use the same command with `--min-replicas 1`. Verify readiness before demos or interactive container execution.

### Cleanup

```bash
bash infra/cleanup.sh preview
```

Preview is read-only. The script checks the selected subscription and resource group and lists the resources. Only when intentionally retiring a deployment, use `bash infra/cleanup.sh destroy`, which requires explicit subscription configuration and two confirmations. This deletes the entire resource group and its active resources/data. Back up required data first; soft-delete retention and external resources can still exist. Do not run destructive cleanup merely to suspend the demo.

## Known limitations and future improvements

| Area | Current limitation | Future direction |
|---|---|---|
| Business logic | Repeated runs create duplicate proposals; shipments remain scheduled after approval | Idempotency keys, deduplication, reservation and execution state machine |
| Optimization | Synthetic cost reduction and simplified grouping | Real optimization, capacity/cargo checks, SLA feasibility and pricing |
| Approval | Batch review, simulated reviewer, non-atomic multi-proposal updates | Per-proposal review, verified reviewer identity, audit and recovery semantics |
| Access control | IP allowlist, shared app permissions | Microsoft Entra authentication, per-user roles, tenant isolation and service authentication |
| Persistence | Checkpoint recovery demonstrated but not fully automated | Idempotent side effects, explicit retry/recovery API and concurrency testing |
| RAG | Three whole-document policy records | Chunking strategy, richer corpus, metadata filters and larger relevance benchmark |
| Evaluations | Small historical snapshot, limited judge independence | Versioned Blob artifacts, independent judges, scheduled evaluations and CI quality gates |
| Telemetry | Delayed logs, small samples and incomplete distributed tracing | OpenTelemetry, correlated traces, alerts and reliable SLOs |
| Infrastructure | Imperative CLI scripts, untested clean-room deployment | Integration testing, drift detection, stronger idempotency and declarative IaC |
| Frontend | Shared state and no persistent client-side review navigation | User-scoped sessions, resumable reviews, better error handling and accessibility |

## Demonstration walkthrough

1. Open the protected cloud application and inspect the eight seeded shipments in Operations.
2. Ask Copilot for the consolidation rules and explain hybrid RAG.
3. Ask for scheduled shipments and explain MCP tool discovery and execution.
4. Generate proposals and show the pending review UI and persisted checkpoint.
5. Approve or reject the batch and show the resulting state in Operations.
6. Inspect Observability after log ingestion and explain the KQL aggregation.
7. Open Evaluations and explain the golden dataset, retrieval metrics, semantic judge and HITL tests, including their limitations.
8. Describe the managed identity boundaries, digest-based deployments and scale-to-zero strategy.

Use a dedicated demo dataset where possible. Proposal generation and review mutate the shared development state and consume model tokens.

## Key engineering takeaways

- Keep LLM reasoning separate from deterministic business side effects and human decisions.
- Persist workflow state independently of the application process.
- Separate runtime identities according to responsibilities and use data-plane permissions explicitly.
- Treat observability, evaluation and reproducibility as first-class engineering concerns.
- Validate the deployed artifact and ready revision, not just successful CLI command execution.
- Distinguish a working reference implementation from a production-certified system.
