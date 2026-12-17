
import { useEffect, useState } from 'react'
import {
  Package,
  Truck,
  Clock,
  CheckCircle2,
  RefreshCw,
  LoaderCircle,
  Bot,
} from 'lucide-react'

import { getOperations } from '../services/api'
import type { OperationsResponse } from '../services/api'

import ProposalCard from './ProposalCard'

type Filter = 'all' | 'pending_approval' | 'approved' | 'rejected'

interface Props {
  onOpenCopilot: () => void
}

export default function Operations({ onOpenCopilot }: Props) {
  const [data, setData] = useState<OperationsResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [filter, setFilter] = useState<Filter>('all')
  const [limit, setLimit] = useState(6)

  async function refresh() {
    setLoading(true)
    setError('')

    try {
      setData(await getOperations())
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void refresh()
  }, [])

  const metrics = data ? [
    {
      label: 'Scheduled shipments',
      value: data.metrics.scheduled_shipments,
      icon: Package,
    },
    {
      label: 'Active routes',
      value: data.metrics.active_routes,
      icon: Truck,
    },
    {
      label: 'Pending proposals',
      value: data.metrics.pending_proposals,
      icon: Clock,
    },
    {
      label: 'Approved proposals',
      value: data.metrics.approved_proposals,
      icon: CheckCircle2,
    },
  ] : []

  const proposals = (data?.proposals ?? [])
    .filter(p => filter === 'all' || p.status === filter)
    .sort((a, b) =>
      (b.reviewed_at ?? '').localeCompare(a.reviewed_at ?? '')
    )

  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">LOGISTICS INTELLIGENCE</div>
          <h1>Operations overview</h1>
          <p>Live operational data from Azure Table Storage.</p>
        </div>

        <div style={{ display: 'flex', gap: 10 }}>
          <button
            className="primary-button"
            onClick={refresh}
            disabled={loading}
          >
            <RefreshCw size={16} />
            Refresh
          </button>

          <button
            className="primary-button"
            onClick={onOpenCopilot}
          >
            <Bot size={18} />
            Open AI Copilot
          </button>
        </div>
      </div>

      {loading && (
        <div className="chat-loading">
          <LoaderCircle className="spin" size={18} />
          Loading operational data...
        </div>
      )}

      {error && (
        <div className="chat-error">{error}</div>
      )}

      {data && (
        <>
          <div className="metrics-grid">
            {metrics.map(metric => {
              const Icon = metric.icon

              return (
                <article className="metric-card" key={metric.label}>
                  <div className="metric-header">
                    <span>{metric.label}</span>
                    <Icon size={19} />
                  </div>
                  <div className="metric-value">
                    {metric.value}
                  </div>
                  <div className="metric-detail">
                    Azure Table Storage
                  </div>
                </article>
              )
            })}
          </div>

          <section className="panel">
            <div className="panel-heading">
              <div>
                <h2>Shipments</h2>
                <p>Current operational records</p>
              </div>
              <span className="tag">
                {data.shipments.length} shipments
              </span>
            </div>

            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Shipment ID</th>
                    <th>Origin</th>
                    <th>Destination</th>
                    <th>Weight</th>
                    <th>Status</th>
                  </tr>
                </thead>

                <tbody>
                  {data.shipments.map((shipment, index) => (
                    <tr key={
                      shipment.shipment_id ??
                      shipment.RowKey ??
                      index
                    }>
                      <td>
                        <strong>
                          {shipment.shipment_id ?? shipment.RowKey}
                        </strong>
                      </td>
                      <td>
                        {shipment.origin ?? shipment.PartitionKey}
                      </td>
                      <td>{shipment.destination}</td>
                      <td>
                        {shipment.weight_kg?.toLocaleString('en-US') ?? '—'} kg
                      </td>
                      <td>
                        <span className="tag">{shipment.status}</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="panel">
            <div className="panel-heading">
              <div>
                <h2>Proposal history</h2>
                <p>
                  {data.metrics.total_proposals} historical proposals
                  {' · '}
                  {data.metrics.rejected_proposals} rejected
                </p>
              </div>
            </div>

            <div className="operations-filters">
              {([
                ['all', 'All'],
                ['pending_approval', 'Pending'],
                ['approved', 'Approved'],
                ['rejected', 'Rejected'],
              ] as const).map(([value, label]) => (
                <button
                  key={value}
                  className={`filter-button ${
                    filter === value ? 'selected' : ''
                  }`}
                  onClick={() => {
                    setFilter(value)
                    setLimit(6)
                  }}
                >
                  {label}
                </button>
              ))}
            </div>

            <div className="operations-proposals">
              {proposals.slice(0, limit).map(proposal => (
                <ProposalCard
                  key={proposal.proposal_id}
                  proposal={proposal}
                />
              ))}

              {!proposals.length && (
                <p>No proposals match this filter.</p>
              )}

              {proposals.length > limit && (
                <button
                  className="primary-button"
                  onClick={() => setLimit(limit + 6)}
                >
                  Load more ({proposals.length - limit} remaining)
                </button>
              )}
            </div>
          </section>
        </>
      )}
    </>
  )
}

