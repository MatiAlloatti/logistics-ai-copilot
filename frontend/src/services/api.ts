
export type ReviewDecision = 'approved' | 'rejected'

export interface Proposal {
  proposal_id: string
  origin: string
  destination: string
  shipment_ids: string[]
  total_weight_kg: number
  original_cost_usd: number
  proposed_cost_usd: number
  estimated_savings_usd: number
  status: 'pending_approval' | 'approved' | 'rejected'
  reviewed_by?: string
  reviewed_at?: string
}

export interface ChatResponse {
  thread_id: string
  status: 'completed' | 'pending_approval'
  answer?: string
  review?: {
    type: string
    proposals: Proposal[]
    allowed_decisions: ReviewDecision[]
  }
}

export interface ReviewResponse {
  thread_id: string
  status: string
  review_results: Proposal[]
}

async function request<T>(
  path: string,
  body: unknown,
): Promise<T> {
  const response = await fetch(`/api${path}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(body),
  })

  if (!response.ok) {
    const detail = await response.text()

    throw new Error(
      `HTTP ${response.status}: ${detail}`,
    )
  }

  return response.json() as Promise<T>
}

export function sendMessage(
  question: string,
): Promise<ChatResponse> {
  return request<ChatResponse>('/chat', {
    question,
  })
}

export function reviewProposals(
  threadId: string,
  decision: ReviewDecision,
  reviewer: string,
): Promise<ReviewResponse> {
  return request<ReviewResponse>('/review', {
    thread_id: threadId,
    decision,
    reviewer,
  })
}

export interface Shipment {
  shipment_id?: string
  RowKey?: string
  PartitionKey?: string
  origin?: string
  destination: string
  weight_kg: number
  status: string
}

export interface OperationsResponse {
  metrics: {
    total_shipments: number
    scheduled_shipments: number
    active_routes: number
    total_proposals: number
    pending_proposals: number
    approved_proposals: number
    rejected_proposals: number
  }
  shipments: Shipment[]
  proposals: Proposal[]
}

export async function getOperations(): Promise<OperationsResponse> {
  const response = await fetch('/api/operations')

  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`)
  }

  return response.json()
}

export interface TelemetryEvent {
  Event: string
  count: number
  avg_latency_ms: number | string | null
  p95_latency_ms: number | null
  total_tokens: number
  input_tokens: number
  output_tokens: number
}

export interface ObservabilityResponse {
  source: string
  window_hours: number
  metrics: {
    workflows_started: number
    workflows_completed: number
    workflows_failed: number
    llm_calls: number
    tool_calls: number
    total_tokens: number
    input_tokens: number
    output_tokens: number
    avg_workflow_latency_ms: number | null
  }
  events: TelemetryEvent[]
}

export async function getObservability(): Promise<ObservabilityResponse> {
  const response = await fetch('/api/observability')

  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`)
  }

  return response.json()
}


interface EvaluationCount {
  total: number
  passed: number
}

export interface EvaluationResponse {
  source: string
  snapshot_at: string | null
  dataset_size: number
  deterministic: EvaluationCount
  semantic: EvaluationCount & {
    correctness: number | null
    completeness: number | null
    relevance: number | null
  }
  retrieval: {
    k: number
    precision: number
    recall: number
    mrr: number
  }[]
  hitl: EvaluationCount & {
    assertions_total: number
    assertions_passed: number
  }
  foundry: {
    name: string
    score: number | null
    evaluated: number
    expected: number
    passed: number
  }[]
  cases: {
    id: string
    category: string
    deterministic_passed: boolean | null
    semantic_passed: boolean | null
    correctness: number | null
    completeness: number | null
    relevance: number | null
  }[]
}

export async function getEvaluations(): Promise<EvaluationResponse> {
  const response = await fetch('/api/evaluations')

  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`)
  }

  return response.json()
}

