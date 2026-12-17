## 1.1 Jerarquía: qué contiene a qué

```mermaid
flowchart TD
  T[Microsoft Entra tenant: directorio de identidades] --> M[Management groups: gobierno organizacional]
  M --> S[Subscription: Azure subscription 1]
  S --> R[Resource group: rg-logistics-ai-dev]
  R --> F[Foundry resource]
  F --> P[Foundry project]
  F --> D[Model deployments]
  R --> ST[Storage account]
  ST --> B[Blob service / policies]
  ST --> TB[Table service / Shipments / Proposals]
  R --> SE[AI Search service]
  SE --> I[Index logistics-policies]
  R --> C[Cosmos DB account]
  C --> DB[Database logistics-agent]
  DB --> CC[Container checkpoints]
```

## 2.1 Identidad vs Permiso

```mermaid
flowchart LR
  A[Usuario o Managed Identity] --> B[Entra ID: autenticación]
  B --> C[Access token]
  C --> D[API del recurso]
  E[Role assignment: principal + rol + scope] --> D
  D --> F{¿Operación permitida?}
  F -->|Sí| G[Datos o acción]
  F -->|No| H[403]
```

## 2.5 Iniciación vs Runtime

```mermaid
flowchart LR
  U[Usuario de deployment] -->|Escribe políticas| B[Blob]
  U -->|Construye índice| S[Search]
  U -->|Publica imágenes| R[ACR]
  A[Agent identity] -->|Lee índice| S
  A -->|Lee tablas| T[Table Storage]
  A -->|Invoca modelos| F[Foundry]
  A -->|Lee y escribe checkpoints| C[Cosmos]
  A -->|Consulta| L[Log Analytics]
  M[MCP identity] -->|Lee y escribe| T
  A -->|Pull| R
  M -->|Pull| R
```

# 3. Regiones, redes y disponibilidad

```mermaid
flowchart LR
  subgraph E2[East US 2]
    A[Agent / MCP]
    F[Foundry]
    D[Cosmos / Storage]
    L[Log Analytics / ACR]
  end
  subgraph E1[East US]
    S[AI Search Free]
  end
  A -->|HTTPS: consulta híbrida| S
  A --> F
  A --> D
  A --> L
```

# 4. Inventario y arquitectura

| Recurso confirmado | Qué hace | Región / tier |
|---|---|---|
| foundry-logistics-ai-dev | Cuenta AIServices, inferencia y deployments | East US 2 / S0 |
| logistics-ai-copilot (Foundry project) | Workspace de desarrollo de IA | East US 2 |
| stlogisticsaid0b782 | Blobs de políticas y tablas operativas | East US 2 / Standard_LRS |
| search-logistics-ai-823864 | Índice textual y vectorial | East US / Free |
| cosmoslogisticsaie8ea4a | Checkpoints de LangGraph | East US 2 / Serverless |
| acrlogisticsai148e4a | Imágenes Docker | East US 2 / Basic |
| env-logistics-ai-dev | Entorno de ejecución compartido | East US 2 |
| app-logistics-agent | React, FastAPI, LangGraph | East US 2 / 0,5 vCPU, 1 GiB |
| app-logistics-mcp | Herramientas de negocio MCP | East US 2 / 0,5 vCPU, 1 GiB |
| id-logistics-agent | Identidad del agente | East US 2 |
| id-logistics-mcp | Identidad de MCP | East US 2 |
| law-logistics-ai-dev | Logs consultables | East US 2 / PerGB2018 |

Los doce objetos aparecieron en `az resource list`; modelos, índices, tablas y otros objetos internos no se cuentan de la misma forma. El inventario confirmó una réplica mínima por app durante la demo; la configuración standby propuesta es 0–1. No doy por confirmado que ya se haya aplicado standby.

```mermaid
flowchart TD
  U[Browser] -->|HTTPS / IP allowlist| A[Agent Container App: React + FastAPI + LangGraph]
  A -->|Chat y embeddings| F[Foundry]
  A -->|Hybrid retrieval| S[AI Search]
  A -->|Read/write graph state| C[Cosmos checkpoints]
  A -->|Read operations| T[Table Storage]
  A -->|Streamable HTTP| M[MCP Container App]
  M -->|Read/write| T
  A -->|KQL| L[Log Analytics]
  A -.->|stdout/stderr + diagnostic settings| L
  M -.->|logs| L
  R[ACR] -.->|Image pull| A
  R -.->|Image pull| M
  B[Blob: policies] -->|Ingest script + embeddings| S
```

# 5.1 Foundry: modelos e inferencia

```mermaid
flowchart TD
  R[Foundry resource: S0] --> P[Project: logistics-ai-copilot]
  R --> D1[Deployment: logistics-chat]
  R --> D2[Deployment: logistics-embeddings]
  D1 --> M1[GPT-4.1-mini / 2025-04-14]
  D2 --> M2[text-embedding-3-small / v1]
  C[Python OpenAI client] -->|Endpoint + deployment name + token| R
```


# 6. Storage: blobs y tablas

```mermaid
flowchart TD
  A[Storage Account: stlogisticsaid0b782] --> B[Blob service]
  A --> T[Table service]
  B --> P[Container: policies]
  P --> F1[approval_policy.md]
  P --> F2[consolitadion_policy.md]
  P --> F3[delivery_sla.md]
  T --> S[Table: Shipments]
  T --> R[Table: Proposals]
  S --> E[Entities: PartitionKey + RowKey]
  R --> E2[Entities: PartitionKey + RowKey]
```

## 7.1 Esquema concreto

```mermaid
flowchart LR
  B[Blob: Markdown] --> I[ingest_policies.py]
  I -->|Texto| E[Foundry embedding deployment]
  E -->|Vector 1536| I
  I -->|id + source + content + vector| S[Search index]
  S --> H[HNSW / búsqueda textual]
```


# 8.1 Cosmos DB

```mermaid
flowchart TD
  A[Account: cosmoslogisticsaie8ea4a] --> D[Database: logistics-agent]
  D --> C[Container: checkpoints]
  C --> P[Partition key path: /partition_key]
  P --> I[Items: estado y metadata de checkpoints]
```

# 8.2 Checkpoints

```mermaid
sequenceDiagram
  participant A as Agent / LangGraph
  participant M as MCP
  participant T as Table Storage
  participant C as Cosmos checkpoints
  participant U as Usuario
  A->>M: propose_consolidation
  M->>T: Crear propuestas pendientes
  M-->>A: IDs y detalles
  A->>C: Persistir progreso y estado
  A-->>U: Solicitar aprobación + thread_id
  Note over A,C: Reinicio del proceso posible
  U->>A: review(thread_id, decisión)
  A->>C: Recuperar estado
  A->>M: record_proposal_decision
  M->>T: Escritura condicional con ETag
  A->>C: Persistir avance final
  A-->>U: Resultado
```


# 9. Container Apps: ejecutar software

```mermaid
flowchart TD
  R[ACR: image digest] --> A[Container App: app-logistics-agent]
  R --> M[Container App: app-logistics-mcp]
  E[Environment: env-logistics-ai-dev] --> A
  E --> M[Container App: app-logistics-mcp]
  A --> V[Revision v4]
  V --> P[Replica: 0 a 1 según configuración]
  P --> C[Container Python: 8080]
  C --> RE[React estático + API + grafo]
  M --> V2[Revision MCP v2-digest]
  V2 --> P2[Replica: 0 a 1]
  P2 --> C2[MCP Server: 8000]
```


# 10. Monitor & Log Analytics

```mermaid
flowchart LR
  G[Agent: log_event JSON] --> O[stdout/stderr]
  O --> A[Container Apps Environment]
  A -->|Diagnostic settings| L[Log Analytics Workspace]
  L -->|KQL| API[FastAPI /api/observability]
  API --> U[React dashboard]
```


# 11. Dónde vive cada dato

Esta tabla es el mapa de persistencia del proyecto. Si sólo recordás una sección, que sea ésta.

| Dato o artefacto | Ubicación real | Quién lo escribe | Quién lo lee |
|---|---|---|---|
| Políticas originales Markdown | Blob / policies | Usuario, bootstrap | Script de ingesta |
| Texto indexado y metadata de origen | Search / logistics-policies | Script de ingesta | Agent |
| Vectores de las políticas | Search / content_vector | Script de ingesta, tras inferencia de embeddings | Motor de búsqueda |
| Grafo HNSW y estructuras textuales | Search, estructuras internas del índice | Servicio Search | Servicio Search |
| Vector de la pregunta | Memoria de ejecución / request a Search | Agent, tras inferencia de embeddings | Search |
| Shipments | Table Storage / Shipments | Seed de datos | MCP, Agent Operations |
| Propuestas, decisiones, reviewer | Table Storage / Proposals | MCP | MCP, Agent Operations |
| Estado interrumpido y checkpoints | Cosmos / logistics-agent / checkpoints | LangGraph + CosmosDBSaver | Agent |
| Código fuente | Repositorio local/Git | Desarrollador | Build y mantenimiento |
| Imágenes versionadas | ACR | Docker push del usuario | Container Apps |
| React compilado | Imagen Agent, /app/frontend/dist | Docker build | FastAPI y navegador |
| Resultados de evaluación originales | evaluations/*.json en repositorio local | Runners de evaluación | API local, scripts de reporte |
| Snapshot desplegado de evaluación | Imagen Agent, /app/evaluations | Docker build | API cloud |
| Telemetría cloud | Log Analytics, ContainerAppConsoleLogs | Plataforma de ingesta a partir de logs de app | Agent Observability, operador |
| Telemetría local | stdout/stderr en la terminal | Agent local | Desarrollador |
| Configuración de recursos | ARM / propiedades de los servicios | Usuario o IaC | Portal, CLI, APIs administrativas |
| Identidades y roles | Entra ID, Azure RBAC y RBAC nativo Cosmos | Administrador autorizado | Sistemas de autorización |
| Variables de configuración locales | .env.azure (fuera de Git) | Usuario o deploy.sh | Python, CLI y scripts |
| Variables cloud | Configuración de Container Apps | Deployment | Runtime |
| Claves/credenciales del modelo | No guardamos API key para el acceso que usa nuestro código | Entra emite token temporal | SDK y servicio destinatario |



