
import {
  Truck,
  ArrowRight,
  Package,
  CheckCircle2,
  XCircle,
  Clock,
} from 'lucide-react'

import type { Proposal } from '../services/api'

import './ProposalCard.css'

const MAX_TRUCK_CAPACITY = 10000

const currency = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
})

interface Props {
  proposal: Proposal
}

export default function ProposalCard({ proposal }: Props) {
  const utilization =
    proposal.total_weight_kg / MAX_TRUCK_CAPACITY * 100

  const savingsPercentage =
    proposal.original_cost_usd > 0
      ? proposal.estimated_savings_usd /
        proposal.original_cost_usd * 100
      : 0

  const withinCapacity =
    proposal.total_weight_kg <= MAX_TRUCK_CAPACITY

  const StatusIcon =
    proposal.status === 'approved'
      ? CheckCircle2
      : proposal.status === 'rejected'
        ? XCircle
        : Clock

  return (
    <article className="proposal-card">

      <div className="proposal-header">
        <div className="proposal-truck">
          <Truck size={22} />
        </div>

        <div className="proposal-route">
          <h3>
            {proposal.origin}
            <ArrowRight size={15} />
            {proposal.destination}
          </h3>

          <span>
            {proposal.shipment_ids.length} shipments
          </span>
        </div>

        <div className="proposal-savings">
          <strong>
            {currency.format(
              proposal.estimated_savings_usd,
            )}
          </strong>
          <small>
            {savingsPercentage.toFixed(1)}% savings
          </small>
        </div>
      </div>

      <div className="proposal-capacity">

        <div className="proposal-capacity-label">
          <span>Truck utilization</span>

          <strong>
            {utilization.toFixed(1)}%
          </strong>
        </div>

        <div className="proposal-progress">
          <div
            className={
              withinCapacity
                ? 'proposal-progress-fill'
                : 'proposal-progress-fill over-capacity'
            }
            style={{
              width: `${Math.min(utilization, 100)}%`,
            }}
          />
        </div>

        <div className="proposal-capacity-detail">
          <span>
            {proposal.total_weight_kg.toLocaleString('en-US')}
            {' / '}
            {MAX_TRUCK_CAPACITY.toLocaleString('en-US')} kg
          </span>

          <span className={
            withinCapacity
              ? 'positive'
              : 'proposal-negative'
          }>
            {withinCapacity
              ? 'Within capacity'
              : 'Capacity exceeded'}
          </span>
        </div>

      </div>

      <div className="proposal-costs">
        <div>
          <span>Original cost</span>

          <strong>
            {currency.format(proposal.original_cost_usd)}
          </strong>
        </div>

        <div>
          <span>Estimated consolidated cost</span>

          <strong>
            {currency.format(proposal.proposed_cost_usd)}
          </strong>
        </div>
      </div>

      <div className="proposal-shipments">
        <Package size={15} />

        {proposal.shipment_ids.map(id => (
          <span className="shipment-tag" key={id}>
            {id}
          </span>
        ))}
      </div>

      <div className="proposal-footer">

        <span className={
          `proposal-status ${proposal.status}`
        }>
          <StatusIcon size={14} />
          {proposal.status.replaceAll('_', ' ')}
        </span>

        <span className="proposal-id">
          ID: {proposal.proposal_id.slice(0, 8)}
        </span>

      </div>

      {proposal.reviewed_by && (
        <div className="proposal-reviewer">
          Reviewed by {proposal.reviewed_by}

          {proposal.reviewed_at && (
            <>
              {' · '}
              {new Date(
                proposal.reviewed_at,
              ).toLocaleString()}
            </>
          )}
        </div>
      )}

    </article>
  )
}

