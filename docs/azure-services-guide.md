# Azure de punta a punta
## Guía conceptual y práctica a partir de Logistics AI Copilot

**Edición:** diciembre de 2026 · Guía de estudio y referencia de arquitectura

Este documento no es otro tutorial de comandos. Su objetivo es que puedas explicar qué representa cada objeto de Azure, dónde vive cada dato, quién puede acceder a él, cómo se conectan los servicios y qué ocurriría si alguno fallara. Usamos el proyecto real como laboratorio. Los ejemplos marcados como «producción» son posibles evoluciones, no funcionalidades que ya hayamos implementado.

## Índice

1. [El modelo mental de Azure](#1-el-modelo-mental-de-azure)
2. [Identidad, permisos y seguridad](#2-identidad-permisos-y-seguridad)
3. [Regiones, redes y disponibilidad](#3-regiones-redes-y-disponibilidad)
4. [Inventario y arquitectura](#4-inventario-y-arquitectura)
5. [Foundry: modelos e inferencia](#5-foundry-modelos-e-inferencia)
6. [Storage: blobs y tablas](#6-storage-blobs-y-tablas)
7. [AI Search: índice y vectores](#7-ai-search-índice-y-vectores)
8. [Cosmos DB: estado durable](#8-cosmos-db-estado-durable)
9. [Container Registry y Container Apps](#9-container-registry-y-container-apps)
10. [Monitor y Log Analytics](#10-monitor-y-log-analytics)
11. [Dónde vive cada dato](#11-dónde-vive-cada-dato)
12. [Recorrido completo de una ejecución](#12-recorrido-completo-de-una-ejecución)
13. [Evaluaciones, despliegue y gobierno](#13-evaluaciones-despliegue-y-gobierno)
14. [Costos y operación](#14-costos-y-operación)
15. [Diagnóstico y ejercicios](#15-diagnóstico-y-ejercicios)
16. [El resto del ecosistema Azure](#16-el-resto-del-ecosistema-azure)
17. [Glosario y referencias](#17-glosario-y-referencias)

# 1. El modelo mental de Azure

Azure es un conjunto de servicios administrados bajo un sistema común de identidad, administración, facturación y gobierno. No es una computadora remota única. Cuando creamos una cuenta de Storage, un índice de búsqueda y una aplicación, estamos combinando servicios que tienen sus propios contratos, endpoints, límites y mecanismos de persistencia.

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

El gráfico mezcla jerarquía administrativa y contención lógica interna para mostrar cómo se navega por el proyecto. Un índice de Search o una entidad de Table Storage no es necesariamente un recurso ARM independiente. El tenant es el directorio asociado a la jerarquía de administración, no un Resource Group gigante.

| Concepto | Qué representa | Ejemplo nuestro |
|---|---|---|
| Billing account | Relación comercial y facturación | Cuenta de facturación personal |
| Tenant | Directorio de usuarios, grupos y aplicaciones de Entra ID | Directorio asociado a nuestra suscripción |
| Management group | Agrupación de suscripciones para gobierno y políticas | No configuramos uno propio |
| Subscription | Límite administrativo, de facturación y de muchas cuotas | Azure subscription 1 |
| Resource group (RG) | Agrupación de recursos con ciclo de vida compartido | rg-logistics-ai-dev |
| Resource | Instancia administrada de un tipo de servicio | search-logistics-ai-823864 |
| Child resource | Recurso subordinado a otro en ARM | Foundry project |
| Data-plane object | Objeto que maneja un servicio por su API de datos | Blob, entidad, documento indexado, checkpoint |
| Region | Ubicación geográfica de un servicio | eastus2 / eastus |
| SKU | Edición o modalidad comercial y técnica | Basic, Free, S0 |

Un RG no es una red, ni un servidor, ni una región obligatoria para todos sus recursos. Su propia ubicación determina dónde se administra su metadata; sus miembros pueden estar en regiones diferentes. Borrar el RG afecta a sus recursos, no a todo el tenant ni al repositorio Git.

## 1.2 Azure Resource Manager (ARM)

Portal, Azure CLI, SDK de administración, Bicep y Terraform son distintas maneras de solicitar cambios a la capa administrativa. ARM enruta la operación al resource provider correspondiente: `Microsoft.Storage`, `Microsoft.App`, `Microsoft.CognitiveServices`, etc. Registrar un provider habilita a la suscripción para trabajar con ese tipo de recurso; no concede permisos de usuario ni crea una instancia por sí solo.

Un Resource ID es la dirección administrativa completa, por ejemplo:

```
/subscriptions/<subscription-id>/resourceGroups/rg-logistics-ai-dev/providers/Microsoft.Storage/storageAccounts/stlogisticsaid0b782
```

No es el endpoint HTTP del servicio. Para administrar Storage usamos ARM; para leer un blob usamos `https://<account>.blob.core.windows.net`. El nombre, ID y endpoint cumplen funciones diferentes.

## 1.3 Control plane y data plane

| Operación | Plano | Ejemplo |
|---|---|---|
| Crear Storage Account | Control | az storage account create |
| Asignar un rol | Control | az role assignment create |
| Modificar minReplicas | Control | az containerapp update |
| Subir un archivo | Datos | BlobClient.upload_blob |
| Buscar documentos | Datos | SearchClient.search |
| Generar una respuesta | Datos | OpenAI client |
| Guardar estado del grafo | Datos | Cosmos SDK |

Tener Contributor sobre un recurso no implica automáticamente poder leer sus datos por Entra ID. Algunos roles administrativos permiten obtener claves si están habilitadas, lo que constituye un acceso indirecto que conviene controlar. Nuestra estrategia fue usar autenticación por token y roles específicos de datos.

## 1.4 IaaS, PaaS y serverless

Con una VM (IaaS) administrás el sistema operativo y tu runtime. Con PaaS Azure administra más capas: por ejemplo, Search administra el motor de búsqueda y sus índices. Serverless describe un modelo de operación y consumo, no la ausencia de servidores: Cosmos Serverless cobra por operaciones y almacenamiento; Container Apps puede reducir réplicas a cero. No todos los PaaS son serverless ni todos escalan a cero.

# 2. Identidad, permisos y seguridad

## 2.1 Identidad no es permiso

Microsoft Entra ID (antes Azure AD) autentica identidades. Azure RBAC decide qué operaciones pueden hacer sobre un scope determinado. Un token de acceso acredita una identidad ante una API; la API comprueba sus permisos. La red, por separado, decide si esa API es alcanzable.

| Concepto | Significado |
|---|---|
| User | Identidad humana, por ejemplo la usada con az login |
| Group | Conjunto de usuarios o identidades al que se pueden asignar roles |
| Application registration | Definición de una aplicación en Entra |
| Service principal | Identidad de una aplicación en un tenant |
| Managed identity | Identidad de servicio administrada por Azure, sin que nuestra app guarde un secreto de cliente |
| Role definition | Conjunto de acciones permitidas |
| Role assignment | Asociación de principal, rol y scope |
| Scope | Frontera donde aplica el rol y, normalmente, sus descendientes |
| Access token | Credencial temporal para una audiencia determinada |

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

Un 401 suele indicar falta de autenticación válida; un 403 suele indicar autorización insuficiente, aunque también puede deberse a reglas de red u otras políticas. No todo 403 se arregla asignando Contributor.

## 2.2 Los scopes de RBAC

Management group → subscription → resource group → resource. Una asignación en un nivel superior puede heredarse hacia abajo. Algunos servicios admiten scopes aún más granulares, como un container de Blob. El rol Owner permite administrar recursos y delegar acceso; Contributor administra recursos pero no concede por sí mismo roles RBAC; Reader permite leer configuración. Los roles de data plane agregan permisos sobre los datos concretos. Las definiciones incluyen Actions y DataActions, entre otras propiedades.

Principio de menor privilegio: asignar el rol mínimo, al principal correcto y en el scope más estrecho razonable. Azure Policy impone reglas de gobierno; RBAC determina quién puede actuar. Un resource lock protege contra determinadas operaciones administrativas, no sustituye el control de acceso a datos.

## 2.3 Cómo nos autenticamos durante el proyecto

Al desarrollar localmente, usamos `az login` y `DefaultAzureCredential` del SDK de Python. Esta clase intenta varias fuentes de credenciales; en nuestro entorno local funcionó mediante la sesión CLI. No es una garantía de que siempre use CLI: variables de entorno u otras credenciales pueden alterar la selección. En Container Apps asociamos una user-assigned managed identity y configuramos `AZURE_CLIENT_ID` para seleccionarla. Azure entrega tokens temporales; el código no guarda contraseñas ni API keys para esos accesos.

| ID de una Managed Identity | Para qué sirve |
|---|---|
| Resource ID | Asociar la identidad al Container App y configurar el acceso al registry |
| Principal ID / object ID | Identificar al principal al asignar roles |
| Client ID | Seleccionar la identidad al pedir un token desde el SDK |

Una system-assigned identity está ligada al ciclo de vida del recurso que la crea; una user-assigned identity es un recurso independiente y puede asignarse a más de un servicio. Creamos dos user-assigned para separar las responsabilidades del agente y MCP.

## 2.4 Matriz exacta de permisos de runtime

| Scope | Agente | MCP |
|---|---|---|
| ACR | AcrPull | AcrPull |
| Foundry | Cognitive Services OpenAI User | — |
| Search | Search Index Data Reader | — |
| Storage Account | Storage Table Data Reader | Storage Table Data Contributor |
| Log Analytics | Log Analytics Reader | — |
| Cosmos DB account | Built-in Data Contributor (RBAC nativo NoSQL) | — |

Estas ocho asignaciones fueron confirmadas en el inventario final (seis para agente, dos para MCP). En Cosmos el rol nativo tiene ID terminado en `00000000-0000-0000-0000-000000000002`; no es la misma API de asignación que Azure RBAC general. El scope usado fue la cuenta. El agente no tiene permiso directo para escribir las tablas; lo hace a través de las herramientas MCP. Esto reduce permisos de su identidad, pero no significa que MCP sea incapaz de recibir solicitudes indebidas: la API de herramientas requiere sus propios controles.

## 2.5 Permisos de inicialización vs runtime

El usuario humano necesitó roles de escritura de blobs, tablas e índice, administración del servicio Search, inferencia de Foundry y data contributor nativo de Cosmos. El script propuesto añade AcrPush y Log Analytics Reader para tareas de deployment; no certificamos todas esas asignaciones del usuario mediante el inventario final. No hace falta darle al agente esos permisos de bootstrap. Por ejemplo, el agente consulta el índice ya construido y nunca necesita subir las políticas originales durante una conversación.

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

## 2.6 Seguridad aplicada y límites

Deshabilitamos shared key en Storage, autenticación local en Search y Cosmos, y usuario administrador de ACR. Foundry se consume mediante Entra; no confirmamos que se hayan deshabilitado sus claves a nivel de cuenta. El agente tiene HTTPS externo restringido por IP; MCP tiene ingress interno. La allowlist no autentica personas: dos usuarios en una misma IP autorizada pueden acceder, y un invitado puede aprobar o rechazar propuestas. El `reviewer` es un valor simulado, no una identidad verificada.

No configuramos Private Endpoints, VNet dedicada, Key Vault, autenticación Entra de la aplicación ni autorización por tenant. Los endpoints de datos pueden ser públicamente alcanzables aunque requieran un token autorizado. Para producción: identidad de usuario verificada, autorización en API y herramientas, aislamiento de datos, reglas de red, auditoría, secretos fuera de código cuando sean inevitables, y pruebas de fuga entre tenants. No confundir RBAC sobre recursos Azure con row-level security de negocio.

# 3. Regiones, redes y disponibilidad

La región define dónde se provisiona un servicio regional. Una availability zone es una ubicación físicamente separada dentro de una región compatible. Geo-replicación, zonas y backups son mecanismos diferentes; usar dos regiones no crea redundancia automáticamente.

En nuestro proyecto elegimos East US 2 (`eastus2`) como región principal. Intentamos crear Search Free allí, pero no conseguimos capacidad disponible; lo creamos en East US (`eastus`). El SDK consulta Search mediante HTTPS usando su endpoint, por lo que ambos servicios pueden comunicarse pese a estar en regiones distintas.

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

Consecuencias: posibles latencia y cargos por transferencia interregional, dependencia de dos regiones y consideraciones de residencia de datos. No medimos separadamente esa latencia ni esos cargos. Los deployments de Foundry son GlobalStandard: la ubicación del recurso no garantiza que toda inferencia se procese exclusivamente en East US 2. Para requisitos estrictos de residencia hay que revisar la modalidad de deployment y condiciones específicas del modelo.

## Redes: los conceptos que conviene distinguir

| Concepto | Función |
|---|---|
| VNet / subnet | Red virtual y subdivisión de direcciones |
| NSG | Reglas de tráfico a nivel de red |
| Private Endpoint | Interfaz con IP privada para acceder a un servicio compatible |
| DNS | Traduce nombres de servicio a direcciones |
| Ingress | Entrada HTTP/TCP a una aplicación |
| Egress | Tráfico saliente de una aplicación |
| TLS | Cifrado de transporte |
| IP allowlist | Control de acceso por dirección de origen |

En nuestro caso el browser usa HTTPS:443, el ingress enruta al puerto 8080 del agente. El agente usa `http://app-logistics-mcp/mcp` (puerto HTTP implícito) y el ingress interno enruta al 8000. El hostname corto sólo tiene sentido dentro del entorno compatible. `0.0.0.0` es una dirección de escucha, no una URL a compartir. `127.0.0.1` es loopback del equipo o contenedor donde corre el proceso.

# 4. Inventario y arquitectura

| Tipo de recurso | Nombre del recurso | Qué hace | Región / tier |
| :--- | :--- | :--- | :--- |
| Azure AI Foundry Resource | foundry-logistics-ai-dev | Cuenta AIServices, inferencia y deployments de modelos | East US 2 / S0 |
| Azure AI Foundry Project | logistics-ai-copilot | Workspace de desarrollo y organización de soluciones de IA | East US 2 |
| Azure Storage Account | stlogisticsaid0b782 | Almacena documentos de políticas (Blob) y datos operativos (Table) | East US 2 / Standard_LRS |
| Azure AI Search | search-logistics-ai-823864 | Almacena el índice textual y vectorial para RAG | East US / Free |
| Azure Cosmos DB for NoSQL | cosmoslogisticsaie8ea4a | Persiste el estado del agente y los checkpoints de LangGraph | East US 2 / Serverless |
| Azure Container Registry (ACR) | acrlogisticsai148e4a | Almacena y distribuye las imágenes Docker | East US 2 / Basic |
| Azure Container Apps Environment | env-logistics-ai-dev | Entorno compartido de ejecución, networking y observabilidad | East US 2 |
| Azure Container App | app-logistics-agent | Ejecuta React, FastAPI, LangGraph y el cliente MCP | East US 2 / 0,5 vCPU, 1 GiB |
| Azure Container App | app-logistics-mcp | Ejecuta el servidor MCP y las herramientas de negocio | East US 2 / 0,5 vCPU, 1 GiB |
| User-assigned Managed Identity | id-logistics-agent | Identidad de autenticación del agente frente a los servicios de Azure | East US 2 |
| User-assigned Managed Identity | id-logistics-mcp | Identidad de autenticación del servidor MCP frente a los servicios de Azure | East US 2 |
| Log Analytics Workspace | law-logistics-ai-dev | Almacena logs y telemetría consultables mediante KQL | East US 2 / PerGB2018 |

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

Flechas continuas representan flujos funcionales, punteadas distribución de imágenes o telemetría. El script de ingesta se ejecuta aparte, no dentro de cada solicitud de Copilot. Foundry no hospeda nuestro grafo: ese código vive en Container Apps.

# 5. Foundry: modelos e inferencia

Foundry es la plataforma de Azure para desarrollar soluciones de IA y acceder a modelos y herramientas asociadas. La terminología evolucionó de Azure AI Studio a Azure AI Foundry y Microsoft Foundry; en ARM nuestra cuenta sigue siendo `Microsoft.CognitiveServices/accounts`, kind `AIServices`.

## 5.1 Conceptos que no deben confundirse

| Concepto | Qué representa | Ejemplo |
|---|---|---|
| Foundry resource | Frontera administrativa de configuración, seguridad y deployments de modelos | foundry-logistics-ai-dev |
| Foundry project | Espacio de trabajo para organizar el desarrollo de una solución | logistics-ai-copilot |
| Model catalog | Catálogo de modelos disponibles para desplegar | GPT, embeddings, otros proveedores |
| Model | Modelo base y sus capacidades | GPT-4.1-mini |
| Model version | Versión específica de ese modelo | 2025-04-14 |
| Deployment | Referencia lógica a un modelo con configuración de servicio y capacidad | logistics-chat |
| Endpoint | Dirección de la API para invocar deployments | https://foundry-logistics-ai-dev.openai.azure.com/openai/v1/ |
| SKU de cuenta | Tier del recurso | S0 |
| SKU de deployment | Modalidad de inferencia | GlobalStandard |
| Quota / capacity | Límite asignado de consumo o capacidad según modelo y modalidad | 10 por deployment en nuestro inventario |

```mermaid
flowchart TD
  R[Foundry resource: S0] --> P[Project: logistics-ai-copilot]
  R --> D1[Deployment: logistics-chat]
  R --> D2[Deployment: logistics-embeddings]
  D1 --> M1[GPT-4.1-mini / 2025-04-14]
  D2 --> M2[text-embedding-3-small / v1]
  C[Python OpenAI client] -->|Endpoint + deployment name + token| R
```

El proyecto es un espacio de organización; el deployment no es un contenedor que programamos nosotros. En nuestro caso las llamadas de inferencia van al endpoint de cuenta compatible con OpenAI, no al endpoint de proyecto ni a un agente administrado por Foundry. No entrenamos ni ajustamos el modelo, tampoco creamos un servidor GPU propio.

## 5.2 Qué desplegamos

| Propiedad | Chat | Embeddings |
|---|---|---|
| Deployment | logistics-chat | logistics-embeddings |
| Modelo | gpt-4.1-mini | text-embedding-3-small |
| Versión | 2025-04-14 | 1 |
| SKU | GlobalStandard | GlobalStandard |
| Capacity | 10 | 10 |
| Función | Generar texto y tool calls | Transformar texto en vectores de 1536 dimensiones |

Capacity 10 es el valor administrativo observado, no diez réplicas ni diez usuarios. La equivalencia en TPM/RPM depende del modelo y SKU. Los límites se comparten según la asignación de cuota aplicable. Un HTTP 429 puede surgir aunque el presupuesto monetario no esté agotado. En las evaluaciones nativas tuvimos 429 por concurrencia; pasamos a llamadas secuenciales. Backoff, control de concurrencia y medición de cuota son soluciones distintas de aumentar presupuesto.

## 5.3 Qué entra y qué sale

Chat recibe mensajes, instrucciones, contexto recuperado y esquemas de herramientas. Devuelve mensajes y, cuando corresponde, solicitudes de tool calling. El modelo no ejecuta Python ni escribe tablas por sí mismo: LangGraph interpreta el tool call, controla la allowlist y usa MCP. Embeddings recibe texto y devuelve un vector numérico; no es un repositorio de documentos. El vector se escribe en Search durante la ingesta. En runtime se calcula también el embedding de la pregunta, normalmente transitorio.

Alternativas: otros modelos administrados, modelos open source en infraestructura propia o managed compute, y servicios de agentes administrados de Foundry. Elegimos una API de modelos y LangGraph externo para controlar explícitamente el grafo, las herramientas y la persistencia. No usamos Foundry Agent Service como runtime del agente. El SDK Azure AI Evaluation es una herramienta de evaluación separada.

# 6. Storage: blobs y tablas

La misma Storage Account da acceso a distintos servicios de almacenamiento, cada uno con su endpoint y modelo de datos. No es una base de datos relacional única. La cuenta StorageV2 Standard_LRS usa almacenamiento estándar con redundancia local; LRS no equivale a backup geográfico. Otros servicios de una cuenta general-purpose incluyen Queue y File Storage; no los usamos.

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

## 6.1 Blob Storage

Blob significa Binary Large Object. Guarda objetos identificados por nombre dentro de containers; permite guardar texto, imágenes, PDFs, JSON, backups y otros archivos. Los directorios suelen ser prefijos de nombres salvo capacidades específicas de namespace jerárquico. Blob no hace joins ni ofrece por sí mismo una búsqueda vectorial de contenido.

**En nuestro proyecto:** container `policies`, tres archivos Markdown. Son las reglas originales de consolidación, SLA y aprobación. Durante la ingesta se leen, se generan embeddings y se indexan en Search. No guardamos los checkpoints ni los resultados de evaluación de v4 en Blob. Tampoco usamos Blob como base de datos transaccional de shipments.

Endpoint: `https://stlogisticsaid0b782.blob.core.windows.net`. El usuario de inicialización usa Storage Blob Data Contributor. Los dos runtimes no necesitan ese rol. La copia del texto indexado vive separadamente en Search: cambiar un blob no actualiza automáticamente el índice porque nuestra ingesta es explícita.

Otros conceptos: access tiers (hot/cool/cold/archive según soporte), lifecycle policies, versionado, soft delete y SAS (delegación de acceso de alcance y duración limitados). No configuramos esos mecanismos como parte del laboratorio. Un SAS no es equivalente a una Managed Identity.

## 6.2 Azure Table Storage

Es un almacén NoSQL de entidades con propiedades. La clave de cada entidad es la combinación `(PartitionKey, RowKey)`. La partición organiza acceso y escalabilidad; la clave completa identifica un registro. Las consultas por partición y clave suelen ser más eficientes que un recorrido amplio de la tabla. No hay joins SQL ni índices secundarios arbitrarios como los de una base relacional.

| Tabla | PartitionKey | RowKey | Contenido |
|---|---|---|---|
| Shipments | Origen | Shipment ID, p. ej. S001 | Destino, peso, costo, prioridad, estado y tipo de carga |
| Proposals | Origen | UUID de propuesta | Shipments asociados, ahorro estimado, peso, estado y datos de revisión |

Ejemplo lógico de una entidad de Shipments (simplificado):

```json
{"PartitionKey":"Chicago","RowKey":"S001","destination":"Detroit","weight_kg":1200,"status":"scheduled"}
```

Ejemplo lógico de Proposals: origen Chicago, destino Boston, S003 y S005, peso 3900 kg, costo original USD 2150, costo propuesto USD 1612,50 y ahorro USD 537,50, con status `pending_approval`, `approved` o `rejected`. Los detalles exactos del esquema pueden incluir un payload JSON serializado; Operations lo interpreta al leer. No es una tabla de SQL Server.

ETag es un identificador de versión de entidad que permite concurrencia optimista: al actualizar con IfNotModified, si otro proceso cambió la entidad desde nuestra lectura, la escritura condicional falla. Lo usamos para registrar decisiones sobre propuestas pendientes. No garantiza atomicidad de todas las propuestas en una aprobación grupal ni exactamente una ejecución del workflow. Aprobar tampoco cambia actualmente los shipments originales.

Endpoint: `https://stlogisticsaid0b782.table.core.windows.net`. Agent lee con Storage Table Data Reader; MCP modifica con Storage Table Data Contributor. El usuario de bootstrap crea tablas y carga datos. Las ocho cargas iniciales se agrupan en tres rutas. La lógica demo usa un ahorro fijo del 25%, no un optimizador real ni verificación integral de SLA.

## 6.3 Por qué no una única base para todo

Table Storage es suficiente para datos operativos simples y baratos. PostgreSQL o Azure SQL serían preferibles si necesitáramos integridad referencial, joins complejos y transacciones de negocio entre múltiples entidades. Cosmos NoSQL también podría guardar shipments, pero habría que decidir particiones, consistency, consultas y costos. Separar aquí Storage y Cosmos permitió practicar dos patrones de persistencia; no es una regla universal de arquitectura.

# 7. AI Search: índice y vectores

AI Search es un servicio de recuperación e indexación. No genera por sí solo las respuestas del chat. Nuestro índice `logistics-policies` vive dentro de `search-logistics-ai-823864` en East US. El servicio mantiene los datos indexados y estructuras de búsqueda; el proceso de Python construye los documentos y llama al modelo de embeddings.

| Concepto | Qué representa |
|---|---|
| Search service | Instancia administrada, endpoint, tier, capacidad |
| Index | Colección de documentos con esquema y configuración de búsqueda |
| Field | Campo de un documento, con tipo y atributos como searchable/filterable/retrievable |
| Document key | Identificador único del documento indexado |
| Vector field | Campo que contiene el embedding numérico |
| HNSW | Algoritmo de búsqueda aproximada de vecinos mediante un grafo |
| Vector search profile | Vincula campos vectoriales con configuración de algoritmo |
| BM25 | Ranking textual basado en términos y relevancia |
| RRF | Fusión de listas rankeadas, usada en búsqueda híbrida |
| Indexer / skillset | Automatización administrada de ingesta y enriquecimiento, que no usamos aquí |
| Semantic ranker | Re-ranking opcional basado en relevancia semántica; no confirmado en nuestro proyecto |

## 7.1 Esquema concreto

| Campo | Contenido |
|---|---|
| id | Clave de documento |
| source | Nombre de la política |
| content | Texto de la política |
| content_vector | Vector de 1536 dimensiones |

Tenemos tres documentos pequeños, uno por política. No hay una fragmentación compleja. En producción usaríamos chunk IDs, metadata, versiones, permisos, referencias al documento original y una política de actualización y eliminación.

```mermaid
flowchart LR
  B[Blob: Markdown] --> I[ingest_policies.py]
  I -->|Texto| E[Foundry embedding deployment]
  E -->|Vector 1536| I
  I -->|id + source + content + vector| S[Search index]
  S --> H[HNSW / búsqueda textual]
```

## 7.2 Cómo funciona una consulta

El agente crea un embedding de la pregunta. Search recibe consulta textual y vectorial, recupera candidatos con ambas estrategias y fusiona posiciones con RRF. La métrica del vector es coseno y el algoritmo configurado es HNSW. El agente recupera top 3, incorpora el contenido al contexto y llama al LLM. El texto original de Blob no se descarga en cada chat.

RRF combina rangos, no convierte el score final en una probabilidad de que un documento sea correcto. Si dos documentos tienen scores muy cercanos puede ser normal: con pocas entradas y rankings similares, la escala de RRF es estrecha. En un índice de tres documentos, recuperar top 3 garantiza incluir todos los documentos disponibles, pero no garantiza una buena respuesta. Precision@1, Recall@1 y posición del primer relevante son más informativos en este laboratorio. Los cuatro casos con relevancia etiquetada tuvieron MRR 1, pero la muestra es demasiado chica para generalizar.

## 7.3 Particiones, réplicas y cambios de datos

Particiones dividen capacidad de almacenamiento y procesamiento; réplicas proporcionan copias para disponibilidad y carga de consulta, según el tier. No confundir con las particiones de Table o Cosmos. Nuestro Free tier tiene una partición y una réplica, límites de capacidad y sin garantías de alta disponibilidad de un diseño productivo. El índice no está replicado en East US 2 por el mero hecho de que el agente viva allí.

Si cambia una política, hay que reingestar; si se borra del origen, hay que eliminar su documento indexado explícitamente. Blob es el origen y Search es una representación derivada.

Alternativas: PostgreSQL + pgvector, vector search en otros motores, Azure Cosmos DB con capacidades vectoriales compatibles, Databricks Vector Search. La elección depende de escala, filtros, búsqueda híbrida, operación, gobierno y costo. Search encaja muy bien cuando la recuperación textual y vectorial es una función diferenciada.

# 8. Cosmos DB: estado durable

Cosmos DB es una familia de bases administradas. Usamos la API NoSQL con documentos JSON, modalidad Serverless y consistencia Session. No usamos la API Table de Cosmos: nuestras tablas operativas son Azure Table Storage de una cuenta diferente.

```mermaid
flowchart TD
  A[Account: cosmoslogisticsaie8ea4a] --> D[Database: logistics-agent]
  D --> C[Container: checkpoints]
  C --> P[Partition key path: /partition_key]
  P --> I[Items: estado y metadata de checkpoints]
```

| Concepto | Significado |
|---|---|
| Account | Frontera de configuración, seguridad, consistencia y regiones |
| Database | Agrupación lógica de containers |
| Container | Colección de items con configuración de particionamiento |
| Item | Documento JSON identificado por id y partition key |
| Partition key | Valor usado para distribuir datos y localizar operaciones |
| RU | Request Unit, unidad de consumo de operaciones |
| Serverless | Pago por consumo de RUs y almacenamiento, sin throughput fijo provisionado |
| Session consistency | Garantías de sesión, incluyendo lectura de las propias escrituras bajo condiciones de sesión |

## 8.1 Qué guarda LangGraph

El checkpointer `CosmosDBSaver` persiste el estado del grafo y metadata necesaria para reanudar una ejecución. Nuestro `checkpoint.py` abre el cliente asíncrono de Cosmos y obtiene el container existente. No crea la infraestructura desde el runtime.

En el estado lógico de nuestro grafo existen mensajes, políticas recuperadas, propuestas pendientes, decisión de revisión y resultados. El checkpointer registra el progreso y permite recuperar un thread por `thread_id`. La representación física exacta de cada item y el valor que el saver usa para `partition_key` dependen de la biblioteca; no inspeccionamos todos sus documentos internos. No hay que asumir que el partition key sea literalmente igual al thread ID sin verificar el saver.

## 8.2 Checkpoint no es propuesta, ni backup, ni modelo

Cuando LangGraph llega a `interrupt()` en `human_review`, guarda estado durable y devuelve una solicitud de aprobación al frontend. El proceso Python puede terminar o reiniciarse. Cuando el usuario llama `/review`, FastAPI vuelve a construir el grafo, recupera la ejecución por thread ID y la reanuda con `Command(resume=...)`. Si ya se resolvió el interrupt y falló un nodo posterior, el mecanismo de recuperación puede ser distinto (en nuestro caso se reanudó con `ainvoke(None, config=...)`).

La propuesta de negocio existe en Table Storage, mientras que Cosmos contiene el estado del workflow que se refiere a ella. No son dos copias equivalentes ni se actualizan mediante una única transacción distribuida.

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

En el laboratorio reiniciamos el agente durante una aprobación; el estado sobrevivió. Luego encontramos que MCP todavía ejecutaba una revisión vieja que no tenía la herramienta de decisión. Al corregir la imagen, inspeccionamos el estado, comprobamos que las entidades seguían pendientes y reanudamos el nodo fallido. Eso demuestra recuperación durable, no exactly-once. Si una escritura externa se completa y el checkpoint siguiente falla, reintentar puede repetir el efecto. Para producción necesitamos claves de idempotencia, estados de negocio consistentes, reconciliación y manejo de fallos parciales.

Cosmos es adecuado para estado JSON flexible y acceso por clave, pero no reemplaza automáticamente una base relacional. Alternativas para checkpoints: PostgreSQL, otros savers persistentes o almacenamiento de estado administrado compatible. InMemorySaver funciona para pruebas de un proceso, no sobrevive reinicios.

# 9. Container Registry y Container Apps

## 9.1 ACR: guardar software empaquetado

ACR (`acrlogisticsai148e4a`, Basic) almacena imágenes OCI/Docker. No ejecuta los contenedores y no contiene las propuestas operativas. Un registry contiene repositorios, cada uno con manifests, layers y tags. Layers compartidas pueden reutilizarse. Tag es una referencia mutable; digest identifica contenido específico.

| Repositorio | Tag usado | Contenido |
|---|---|---|
| logistics-mcp | v2 | Runtime Python y herramientas MCP |
| logistics-agent | v4 | Runtime Python, FastAPI, LangGraph, React compilado y snapshot de evaluaciones |

Build local `linux/amd64` → push con autenticación CLI → consulta de digest en ACR → actualización del Container App por digest. Intentamos ACR Tasks, pero la suscripción no lo permitía. Las dos identidades tienen AcrPull; el usuario que publica necesita permisos de push apropiados. Admin user quedó deshabilitado.

El Dockerfile del agente tiene dos stages: Node compila React y Python sirve los archivos estáticos. No necesitamos Node en runtime. Ejecutamos como usuario no root. Los archivos `evaluation_snapshot` se copian dentro de la imagen; `node_modules`, `.venv` y archivos de entorno no se incluyen. No confundir digest inmutable con build completamente reproducible: tags de imágenes base pueden cambiar.

## 9.2 Container Apps: ejecutar software

| Concepto | Qué representa |
|---|---|
| Environment | Frontera compartida de ejecución, red y configuración de logs |
| Container App | Aplicación administrada con configuración de ingress, identidad y escalado |
| Revision | Versión de configuración de runtime y plantilla de contenedores |
| Replica | Instancia en ejecución de una revisión |
| Container | Proceso empaquetado que corre dentro de una réplica |
| Image | Artefacto a partir del cual se crea un contenedor |
| Ingress | Entrada gestionada y routing hacia el puerto target |
| Scale rule | Regla que determina cantidad de réplicas |
| Probe | Chequeo de startup, liveness o readiness según configuración |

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

Single revision mode simplifica tráfico entre versiones. `latestRevisionName` indica la última revisión creada; `latestReadyRevisionName` la última lista. En el proyecto no coincidieron cuando hubo `ImagePullBackOff` / `MANIFEST_UNKNOWN`. Un update exitoso de ARM no certifica que la imagen se pueda recuperar ni que el código funcione. Verificar tags y digest, estado de revisión, réplicas, logs y endpoints es esencial.

## 9.3 Runtime, networking y escalado

El agente expone 8080 internamente y HTTPS externo con IP allowlist; MCP escucha en 8000 y sólo tiene ingress interno. El frontend llama `/api/*` en el mismo origen. MCP usa Streamable HTTP. Cada servicio tiene 0,5 vCPU y 1 GiB. La app demo se desplegó con min 1, max 1; standby propone min 0, max 1. Con min 0 puede haber cold start al recibir tráfico. `az containerapp exec` necesita una réplica existente; no es un mecanismo para despertarla. Las solicitudes periódicas de health del navegador pueden impedir el scale-to-zero.

Una Container App es stateless respecto del filesystem local en el sentido operativo: no dependemos de que sus archivos mutables sobrevivan a un reemplazo. Los datos durables viven en Storage y Cosmos. Los archivos compilados y el snapshot de evaluación son parte de la imagen, no estado de negocio mutable. El grafo se construye al atender solicitudes y se conecta a servicios externos.

Alternativas: App Service para aplicaciones web administradas, Functions para ejecuciones orientadas a eventos, AKS si necesitáramos control Kubernetes, VMs para máximo control. Container Apps nos permitió ejecutar servicios HTTP personalizados sin gestionar un cluster completo. No usamos AKS ni Functions en este proyecto.

# 10. Monitor y Log Analytics

Azure Monitor reúne capacidades de observabilidad. Log Analytics Workspace es el destino y ámbito de consulta de logs. Diagnostic settings indica qué categorías de un recurso se exportan y a dónde. KQL es el lenguaje de consulta, no una base de datos que debamos desplegar aparte.

```mermaid
flowchart LR
  G[Agent: log_event JSON] --> O[stdout/stderr]
  O --> A[Container Apps Environment]
  A -->|Diagnostic settings| L[Log Analytics Workspace]
  L -->|KQL| API[FastAPI /api/observability]
  API --> U[React dashboard]
```

Workspace `law-logistics-ai-dev`, PerGB2018, retención configurada de 30 días. Environment configurado con destino `azure-monitor`; diagnostic setting exporta `ContainerAppConsoleLogs` y `ContainerAppSystemLogs` a tablas resource-specific. La ingesta de logs de consola quedó confirmada. El envío de la categoría de sistema quedó configurado; no certificamos aquí el contenido de todos sus eventos.

Eventos propios: `workflow_started`, `retrieval_completed`, `llm_completed`, `tool_completed`, `human_review_requested`, `human_review_received`, `workflow_resumed`, `workflow_completed`, `workflow_failed`. Cada uno puede incluir timestamp, thread ID, latencia y metadata específica. Los logs no son el estado canónico del workflow; son evidencia para observar su comportamiento.

Ejemplo de consulta de diagnóstico:

```kusto
ContainerAppConsoleLogs
| where TimeGenerated > ago(24h)
| where ContainerAppName == 'app-logistics-agent'
| extend data = parse_json(Log)
| where isnotempty(data.event)
| summarize Events=count(), Tokens=sum(tolong(data.total_tokens)),
    LastEvent=max(TimeGenerated) by RevisionName, Event=tostring(data.event)
```

En v4 vimos ocho inicios, trece llamadas al LLM, trece llamadas a herramientas y 11.004 tokens ya ingeridos en una consulta concreta. Una ejecución posterior emitió 1.829 tokens antes de que apareciera en Log Analytics. El dashboard finalmente se actualizó, confirmando que no eran valores fijos. La ventana es móvil, por lo que el total puede bajar cuando eventos antiguos salen de las últimas 24 horas.

La instrumentación mide tokens del chat registrados por el agente, no necesariamente embeddings, evaluaciones locales ni todos los cargos de Foundry. Los logs locales no llegan automáticamente al workspace. P95 de tres observaciones es poco robusto. Un workflow puede generar eventos iniciales y de reanudación, por lo que contar eventos no equivale siempre a contar threads únicos ni a medir éxito de negocio. Para producción: correlación por trace ID/thread ID, métricas de SLO, alertas, OpenTelemetry, Application Insights si corresponde, redacción de datos sensibles y política de retención. No implementamos trazas distribuidas completas ni Application Insights.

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

**Tres distinciones fundamentales:** el modelo genera vectores, pero Search los almacena; MCP modifica datos de negocio, pero Cosmos conserva el progreso del grafo; ACR almacena imágenes, pero Container Apps las ejecuta. El checkpoint del agente y el snapshot de evaluación son objetos distintos aunque ambos usen la palabra snapshot.

## 11.1 Qué pasa si perdemos un recurso

| Recurso eliminado | Consecuencia | Posible recuperación |
|---|---|---|
| Blob policies | Se pierde el origen en Azure | Reubicar Markdown del repositorio si está disponible |
| Search index | RAG no puede recuperar políticas | Recrear índice y reingestar desde Blob |
| Table Storage | Se pierden propuestas y shipments | Seed sólo recupera datos iniciales; decisiones requieren backup |
| Cosmos checkpoints | Se pierden threads y estado de ejecución | Requiere backup compatible; no se reconstruye sólo desde las propuestas |
| ACR | No se pueden recuperar imágenes para nuevos arranques | Reconstruir/publicar a partir del código; puede no ser byte a byte idéntico |
| Agent app | No hay frontend ni API | Redesplegar si persisten datos y dependencias |
| MCP app | Herramientas de negocio no funcionan | Redesplegar, revisar identidad y endpoint |
| Log Analytics | Se pierde acceso normal al histórico activo | Recuperación según política de retención y soft delete aplicable |
| Foundry deployment | No hay inferencia de ese modelo | Recrear si versión y cuota disponibles; validar comportamiento |

No diseñamos un plan de backup/restore certificado. Reconstruir infraestructura no equivale a restaurar información de negocio ni ejecuciones pendientes.

# 12. Recorrido completo de una ejecución

## 12.1 Pregunta sobre una política

1. Browser llama `POST /api/chat` con `question` por HTTPS al Agent.
2. FastAPI crea un thread ID y abre clientes de Cosmos y MCP; construye LangGraph.
3. Retrieval usa el deployment `logistics-embeddings` para la pregunta y consulta Search con búsqueda híbrida.
4. Search retorna documentos con source, contenido y ranking. El agente arma instrucciones y contexto.
5. `logistics-chat` devuelve una respuesta o tool calls. En una consulta puramente de políticas no es necesario modificar Table Storage.
6. El agente registra eventos y devuelve respuesta a React. El checkpointer conserva progreso según la ejecución del grafo.

```mermaid
sequenceDiagram
  participant U as React
  participant A as FastAPI/LangGraph
  participant F as Foundry
  participant S as Search
  U->>A: POST /api/chat
  A->>F: Embedding de pregunta
  F-->>A: Vector 1536
  A->>S: Texto + vector
  S-->>A: Top 3 políticas
  A->>F: Prompt + contexto + tools
  F-->>A: Respuesta
  A-->>U: Answer + thread ID
```

## 12.2 Pregunta sobre shipments

El flujo de recuperación inicial es el mismo. El LLM puede solicitar `get_shipments` o `get_shipment_details`. LangGraph valida que la herramienta esté permitida, el cliente MCP transmite el llamado al servidor interno, MCP usa Azure Table Storage con su propia identidad y devuelve datos estructurados. El agente vuelve a invocar el modelo para redactar la respuesta. Por eso una sola pregunta puede generar múltiples llamadas al LLM, y una operación de lectura no necesita que el agente tenga permisos de escritura.

## 12.3 Consolidación y aprobación

Las reglas demo agrupan envíos por origen y destino y generan propuestas pendientes. El LLM solicita la herramienta `propose_consolidation`, MCP guarda las propuestas, LangGraph interrumpe la ejecución y persiste su estado. React muestra tarjetas. El usuario aprueba/rechaza el grupo. La API recibe thread ID, decisión y reviewer; el nodo determinístico llama `record_proposal_decision`, comprueba estado y registra resultados. No se permite que la decisión dependa de una nueva inferencia libre del modelo.

La política de negocio exige origen/destino común, máximo 10.000 kg, ahorro mínimo 15%, restricciones de carga y SLA. La demo calcula 25% de ahorro fijo y no verifica exhaustivamente fechas/SLA. Tampoco deduplica propuestas: siete generaciones del mismo conjunto pueden producir 21 pendientes. El hecho de que Cosmos sobreviva a reinicios no corrige ese problema.

## 12.4 Las cuatro pantallas: cuatro fuentes

| Pantalla | Endpoint | Fuente |
|---|---|---|
| Operations | GET /api/operations | Shipments y Proposals en Table Storage |
| AI Copilot | POST /api/chat y /api/review | Foundry, Search, MCP, Cosmos |
| Observability | GET /api/observability | KQL sobre Log Analytics |
| Evaluations | GET /api/evaluations | Archivos JSON empaquetados en la imagen |

Operations es lectura de estado de negocio; Observability es lectura de evidencia operacional; Evaluations es lectura de una baseline histórica. No usar uno como sustituto de los otros. Los eventos pueden retrasarse; las propuestas pueden persistir aun cuando la respuesta del agente falle; las evaluaciones no se actualizan con mensajes normales.

# 13. Evaluaciones, despliegue y gobierno

## 13.1 Evaluación no es monitoreo

Una evaluación controlada compara resultados con expectativas. Observabilidad describe ejecuciones reales. Un regression gate decide si resultados cumplen umbrales antes de promover una versión; para ser confiable debe vincular datos y resultados a versión de código/modelo y ejecutarse en condiciones controladas.

| Evaluación realizada | Resultado confirmado | Qué no demuestra |
|---|---|---|
| Determinística | 8/8 | Cobertura exhaustiva |
| Retrieval | 4 casos etiquetados; P@1=1, P@2=0,5, P@3=0,3333; MRR=1 | Generalización a corpus grande |
| LLM-as-a-judge | 8/8, scores 5/5 observados | Verdad objetiva independiente; usamos el mismo modelo |
| HITL | 2/2, 18/18 assertions | Exactly-once, transacciones distribuidas |
| Azure AI Evaluation | Primer caso confirmado: relevance 5, coherence 4, completeness 5 | Suite completa certificada |
| Regression gate | Script propuesto | Ejecución final confirmada |

Azure AI Evaluation SDK se utilizó desde el entorno local, no es un servicio que nuestra app tenga que invocar en cada chat. El snapshot v4 se copia dentro de la imagen. Refresh vuelve a leer esos archivos. Para evolución independiente, publicar reportes inmutables por run en Blob, mantener un puntero latest, registrar versiones y usar un pipeline con identidad de escritura separada; dejamos esa mejora para después.

## 13.2 Infrastructure as Code (IaC)

IaC expresa infraestructura y configuración como código versionable. Bicep/ARM templates son declarativos para recursos Azure; Terraform usa providers y estado propio; Azure CLI + Bash es un enfoque imperativo que elegimos para preservar lo aprendido. Nuestro `deploy.sh` incluye providers, recursos, roles, seed, builds, push, apps y logs. Es una primera implementación, no un deployment limpio certificado. Los scripts de datos pueden asumir nombres fijos; parámetros, cuotas y disponibilidad requieren validación. `bash -n` verifica sintaxis, no que los argumentos de Azure sean correctos ni que el entorno sea reproducible.

`cleanup.sh preview` fue probado y no modifica recursos; destroy exige confirmaciones y elimina el RG. `load_env.sh` se probó en local/cloud; sólo prepara variables, no abre una red privada. `lifecycle.sh` fue propuesto para status/demo/standby/stop/start, pero su ejecución y conteo real de réplicas siguen sin confirmarse. No ejecutar deploy o destroy sobre el entorno actual sólo para estudiar.

## 13.3 Gobierno y seguridad empresarial

En una organización real separaríamos entornos y responsabilidades: subscriptions o RGs por entorno, management groups con políticas, tags de costo, budgets, locks, control de cambios, identidades de CI/CD con federación de workload identity, y acceso humano temporal cuando corresponda. El propósito es reducir blast radius, no acumular servicios porque sí. Azure Policy puede exigir tags o restricciones regionales; Entra y RBAC gestionan acceso; Defender for Cloud ayuda a evaluar postura de seguridad. No los desplegamos como parte de esta demo.

# 14. Costos y operación

Azure cobra por modalidades distintas. Un presupuesto es una alerta, no necesariamente un límite que corta la aplicación. Cost Management permite ver cargos por suscripción, RG y recurso; la información tiene demora. En la captura de diciembre de 2026 observamos USD 2,49 de costo acumulado y USD 5,55 de forecast. Es una lectura histórica de esa pantalla, no el costo final del mes ni una garantía futura. La captura decía Budget: None en el scope seleccionado; corresponde verificar el presupuesto a nivel de suscripción si se había configurado allí.

| Servicio | Unidad o driver principal |
|---|---|
| Foundry GlobalStandard | Tokens de entrada/salida y embeddings según tarifa del modelo |
| Search Free | Límites del tier gratuito; otros tiers cobran capacidad |
| Storage | Capacidad, operaciones y transferencia según servicio |
| Cosmos Serverless | RUs consumidas y almacenamiento |
| ACR Basic | Cargo recurrente del tier, almacenamiento/transferencia según condiciones |
| Container Apps Consumption | CPU, memoria, solicitudes y condiciones de uso |
| Log Analytics | Ingesta y retención según plan, con reglas y franquicias aplicables |
| Managed Identities, RG | Sin cargo directo por estos objetos |

El gráfico sugería un costo de ACR cercano a USD 0,17/día. Es una aproximación visual, no una tarifa verificada. Mantener la app en standby puede reducir cómputo, pero ACR y datos persistentes siguen existiendo. Cerrar tabs con health polling ayuda a permitir scale-to-zero. Demo con min 1 reduce cold starts; stop impide ejecución hasta reactivar; destroy elimina recursos y puede perder datos. Revisar réplicas reales y cargos posteriores en lugar de inferir ahorro sólo del valor de minReplicas.

# 15. Diagnóstico y ejercicios

## 15.1 Método de diagnóstico

Separá cinco planos: identidad y permiso, red, infraestructura/revisión, lógica de aplicación y datos. Si falla una petición, preguntá qué principal hizo qué operación sobre qué endpoint, qué revisión la ejecutó y qué estado persistente quedó. No empieces asignando roles amplios o reconstruyendo todo.

| Síntoma real o probable | Qué inspeccionar primero |
|---|---|
| 403 en Storage/Search/Cosmos | Identidad efectiva, audiencia, data-plane role, scope, propagación y reglas de red |
| 429 de Foundry | TPM/RPM, capacidad, concurrencia, Retry-After y logs |
| MCP connection refused | Proceso escuchando, hostname local/cloud, puerto target, ingress |
| ImagePullBackOff | Digest existente, AcrPull, registry identity, estado de revisión |
| Latest no coincide con Ready | Eventos de revisión y logs de sistema |
| Exec sin réplica | Conteo de réplicas; activar demo o provocar tráfico autorizado |
| SSL verification failed local | Trust store, certifi, cadena de certificados |
| Observability no cambia | Emitir evento, verificar logs de revisión, KQL, ingesta y endpoint |
| Propuesta duplicada | Identidad de negocio e idempotencia, no frontend ni RBAC |
| Interrupt ya resuelto | Inspeccionar estado persistido y efectos externos antes de reanudar |
| Índice desactualizado | Blob, última ingesta, versión de embeddings y documentos indexados |

## 15.2 Laboratorio de inspección (sólo lectura)

Desde el repositorio, `source infra/load_env.sh cloud`. Estos comandos no crean ni eliminan recursos. Las consultas a servicios de datos pueden consumir pequeñas unidades de operación; no compartir salidas con identificadores o información sensible sin revisar.

```bash
az account show --query '{Subscription:name,Tenant:tenantId}' -o table
az resource list -g "$RG" --query '[].{Name:name,Type:type,Region:location}' -o table
az cognitiveservices account deployment list -g "$RG" -n "$FOUNDRY_NAME" -o table
az storage blob list --account-name "$STORAGE_NAME" --container-name policies --auth-mode login --query '[].name' -o tsv
az storage entity query --account-name "$STORAGE_NAME" --table-name Shipments --auth-mode login --num-results 1 -o json
az cosmosdb sql container show -g "$RG" -a "$COSMOS_NAME" -d logistics-agent -n checkpoints --query resource.partitionKey -o json
az role assignment list --assignee "$AGENT_PRINCIPAL_ID" --all -o table
az cosmosdb sql role assignment list -g "$RG" -a "$COSMOS_NAME" -o table
az containerapp list -g "$RG" --query '[].{Name:name,Latest:properties.latestRevisionName,Ready:properties.latestReadyRevisionName}' -o table
az acr repository show-tags -n "$ACR_NAME" --repository logistics-agent -o table
```

En Portal: Storage Account → Containers/Tables; Search → Indexes → logistics-policies → Search explorer; Cosmos → Data Explorer → logistics-agent → checkpoints → Items; Container App → Revisions/Replicas/Log stream; Log Analytics → Logs. Las etiquetas de navegación pueden variar. En Search, la posibilidad de devolver el vector depende del esquema y atributos de campo; aunque no se muestre en un resultado, puede estar indexado. En Cosmos, no modificar documentos internos del saver manualmente.

## 15.3 Preguntas de autoevaluación

1. ¿Por qué no alcanza Contributor para leer un blob con Entra? Porque administración y acceso a datos son permisos diferentes.
2. ¿Quién crea los embeddings y quién los almacena? Foundry genera; Search almacena los vectores de documentos.
3. ¿Dónde está el estado pendiente de aprobación? Estado del grafo en Cosmos, entidad de negocio en Table Storage.
4. ¿Qué pasa si se reinicia el agente? Puede recuperar checkpoints; el estado del frontend y procesos transitorios pueden perderse.
5. ¿Para qué sirve el Foundry project si llamamos el endpoint de cuenta? Organiza desarrollo; no es el runtime de LangGraph.
6. ¿Por qué hay dos regiones? Falta de capacidad de Search Free en East US 2, no DR.
7. ¿Cómo se impide que el agente escriba tablas directamente? Su rol de runtime es Reader, aunque puede pedir operaciones al MCP autorizado.
8. ¿Qué diferencia hay entre container de Blob, container de Cosmos y container Docker? Objetos, items JSON y entorno de ejecución respectivamente.
9. ¿Por qué puede cambiar un tag pero no un digest? El tag apunta a un manifest; digest identifica contenido.
10. ¿Por qué los tokens no aumentaban inmediatamente? Los logs cloud tienen latencia de ingesta; logs locales no se exportan automáticamente.
11. ¿Qué pasa si modifico una política en Blob? Search conserva la representación previa hasta que se reingesta.
12. ¿Por qué no hay exactamente una ejecución garantizada? Los checkpoints y efectos externos no comparten transacción atómica.
13. ¿Qué diferencia hay entre IP allowlist y RBAC de aplicación? La primera controla origen de red; el segundo acciones de una identidad verificada.
14. ¿El proyecto cuesta cero con minReplicas 0? No; quedan servicios y almacenamiento facturables.
15. ¿Qué significa que el RG y Search tengan regiones distintas? El RG no impone región a sus miembros.

# 16. El resto del ecosistema Azure

Para interpretar ofertas de arquitectura, conviene reconocer estas familias aunque no las hayamos implementado. Esta sección es una orientación, no un catálogo exhaustivo ni una afirmación de experiencia práctica.

| Necesidad | Servicios o tecnologías a investigar | Relación con nuestro proyecto |
|---|---|---|
| VMs y control de OS | Azure Virtual Machines | Alternativa con mayor operación a Container Apps |
| Web administrada | App Service | Alternativa para FastAPI y frontend |
| Eventos y tareas pequeñas | Azure Functions | Procesos de ingesta o mantenimiento |
| Kubernetes | AKS | Orquestación con mayor control y complejidad |
| Base relacional | Azure SQL, Azure Database for PostgreSQL | Integridad transaccional de shipments/proposals |
| Cache | Azure Managed Redis | Cache de consultas, coordinación según diseño |
| Mensajería confiable | Service Bus | Procesos asíncronos, colas y reintentos |
| Streaming de eventos | Event Hubs | Ingesta de eventos a escala |
| Data lake | ADLS Gen2 | Archivos analíticos, zonas bronze/silver/gold |
| Analítica | Microsoft Fabric, Azure Databricks | Reporting y procesamiento a partir de datos operacionales |
| Integración | Azure Data Factory, Fabric Data Factory | Pipelines y movimiento de datos |
| Gobierno de datos | Microsoft Purview | Catálogo, lineage y clasificación |
| Secretos y certificados | Key Vault | Credenciales que no puedan sustituirse con identidad |
| API management | Azure API Management | Cuotas, políticas, autenticación y gestión de APIs |
| Entrada global y protección web | Azure Front Door / WAF | Distribución y protección de frontend público |
| Observabilidad avanzada | Application Insights, OpenTelemetry | Trazas, dependencias y SLOs |
| Delivery | Azure DevOps, GitHub Actions | Pipelines de pruebas y deployments |

## 16.1 Conexión con arquitectura de datos federada

Un sistema transaccional (OLTP) como nuestras tablas de negocio está diseñado para operaciones de la aplicación, no para ejecutar indiscriminadamente reporting pesado. Un sistema analítico (OLAP) separa almacenamiento y cómputo según su arquitectura y optimiza agregaciones. En una plataforma federada, replicar bases operacionales mediante CDC o mecanismos de mirroring compatibles puede desacoplar reporting, pero hay que analizar consistencia, latencia, esquemas, borrados y seguridad de datos.

Medallion distingue capas: bronze conserva información de origen; silver limpia y conforma; gold ofrece modelos para consumo. Fabric o Snowflake pueden ser alternativas según conectores, gobierno, integración, cargas y costos; no los evaluamos en este laboratorio. Row-level security debe aplicarse a la identidad y al equipo real, no al nombre arbitrario de reviewer ni a filtros visuales del frontend. Esta distinción conecta el laboratorio con una entrevista de Data Architect sin confundir lo implementado con un diseño futuro.

# 17. Glosario y referencias

| Término | Significado rápido |
|---|---|
| ARM | Administración de recursos Azure |
| RBAC | Autorización por roles |
| Entra ID | Directorio e identidad |
| SKU | Modalidad comercial/técnica de servicio |
| Endpoint | Dirección de API |
| RG | Resource Group |
| PaaS | Plataforma administrada |
| RAG | Generación aumentada con recuperación |
| ANN / HNSW | Búsqueda aproximada de vecinos / algoritmo de grafo |
| RRF | Fusión de rankings |
| MCP | Model Context Protocol; contrato de herramientas y contexto |
| HITL | Human-in-the-loop |
| RU | Request Unit de Cosmos |
| ETag | Identificador de versión para concurrencia |
| ACR | Azure Container Registry |
| ACA | Azure Container Apps |
| KQL | Kusto Query Language |
| CDC | Change Data Capture |
| IaC | Infrastructure as Code |
| SLO | Service Level Objective |

## Lecturas oficiales recomendadas

Las fuentes siguientes respaldan los conceptos generales; los valores concretos del laboratorio provienen del inventario, código y resultados relatados durante nuestro tutorial. Consultar disponibilidad regional, versiones, precios y límites antes de un nuevo deployment.

- [Azure Resource Manager](https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/overview)
- [Management groups](https://learn.microsoft.com/en-us/azure/governance/management-groups/overview)
- [Azure RBAC scopes](https://learn.microsoft.com/en-us/azure/role-based-access-control/scope-overview)
- [Managed identities](https://learn.microsoft.com/en-us/entra/identity/managed-identities-azure-resources/overview)
- [DefaultAzureCredential y cadenas de credenciales](https://learn.microsoft.com/en-us/azure/developer/python/sdk/authentication/credential-chains)
- [Microsoft Foundry architecture](https://learn.microsoft.com/en-us/azure/foundry/concepts/architecture)
- [Foundry model deployment overview](https://learn.microsoft.com/en-us/azure/foundry/concepts/deployments-overview)
- [Storage overview](https://learn.microsoft.com/en-us/azure/storage/common/storage-introduction)
- [Table Storage overview](https://learn.microsoft.com/en-us/azure/storage/tables/table-storage-overview)
- [Hybrid search](https://learn.microsoft.com/en-us/azure/search/hybrid-search-overview)
- [Hybrid scoring and RRF](https://learn.microsoft.com/en-us/azure/search/hybrid-search-ranking)
- [Vector ranking and HNSW](https://learn.microsoft.com/en-us/azure/search/vector-search-ranking)
- [Cosmos DB serverless](https://learn.microsoft.com/en-us/azure/cosmos-db/serverless)
- [Cosmos partitioning](https://learn.microsoft.com/en-us/azure/cosmos-db/partitioning-overview)
- [Azure Container Registry](https://learn.microsoft.com/en-us/azure/container-registry/container-registry-intro)
- [Container Apps overview](https://learn.microsoft.com/en-us/azure/container-apps/overview)
- [Container Apps logging](https://learn.microsoft.com/en-us/azure/container-apps/logging)
- [Container Apps troubleshooting](https://learn.microsoft.com/en-us/azure/container-apps/troubleshooting)
- [Azure Cost Management](https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/overview-cost-management)

## Cómo usar esta guía junto con los otros documentos

- `architecture.html`: explorar visualmente y simular las conexiones.
- `README.md`: ejecutar el proyecto y entender su contrato técnico.
- `azure-cli-cheatsheet.md`: recordar comandos de administración y diagnóstico.
- `interview-guide.md`: practicar decisiones, trade-offs y preguntas técnicas.
- Esta guía: comprender los conceptos y localizar cada pieza de la arquitectura.

**Alcance y verificación:** guía basada en el inventario y resultados compartidos, no en una auditoría actual de la suscripción ni en una inspección exhaustiva del código final. Los diagramas representan relaciones lógicas; no certifican topología física, seguridad productiva o residencia de datos. Los dos comentarios de conceptos se cubren con diagramas de jerarquía y tablas de definiciones; el primer gráfico original no está visible completo en el contexto, por lo que se reconstruyó la explicación conceptual sin afirmar que reproduce su diseño exacto.
