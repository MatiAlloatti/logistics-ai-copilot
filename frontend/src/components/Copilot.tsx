import ProposalCard from './ProposalCard'
import { useState } from 'react'
import {
  Bot,
  Send,
  User,
  LoaderCircle,
  ShieldCheck,
  Check,
  X,
  AlertCircle,
  Sparkles,
} from 'lucide-react'

import {
  sendMessage,
  reviewProposals,
} from '../services/api'

import type {
  Proposal,
  ReviewDecision,
} from '../services/api'

import './Copilot.css'

interface Message {
  role: 'user' | 'assistant'
  content: string
}

interface PendingReview {
  threadId: string
  proposals: Proposal[]
}

const suggestions = [
  'List all scheduled shipments.',
  'What are the shipment consolidation policies?',
  'Which routes could benefit from consolidation? Do not generate proposals.',
  'Generate consolidation proposals for all scheduled shipments.',
]

export default function Copilot() {
  const [messages, setMessages] = useState<Message[]>([])
  const [question, setQuestion] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [pending, setPending] =
    useState<PendingReview | null>(null)

  async function handleSend(value: string) {
    const text = value.trim()

    if (!text || loading || pending) return

    setQuestion('')
    setError('')
    setLoading(true)

    setMessages(previous => [
      ...previous,
      { role: 'user', content: text },
    ])

    try {
      const result = await sendMessage(text)

      if (
        result.status === 'pending_approval'
        && result.review
      ) {
        setPending({
          threadId: result.thread_id,
          proposals: result.review.proposals,
        })

        setMessages(previous => [
          ...previous,
          {
            role: 'assistant',
            content:
              `I generated ${result.review!.proposals.length} ` +
              'consolidation proposals. Human approval is required.',
          },
        ])
      } else if (result.status === 'completed') {
        setMessages(previous => [
          ...previous,
          {
            role: 'assistant',
            content: result.answer ?? 'Workflow completed.',
          },
        ])
      } else {
        throw new Error('Unexpected workflow response')
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : String(err),
      )
    } finally {
      setLoading(false)
    }
  }

  async function handleReview(
    decision: ReviewDecision,
  ) {
    if (!pending || loading) return

    setLoading(true)
    setError('')

    try {
      const result = await reviewProposals(
        pending.threadId,
        decision,
        'demo-reviewer',
      )

      if (result.status !== 'completed') {
        throw new Error('Review workflow did not complete')
      }

      setMessages(previous => [
        ...previous,
        {
          role: 'assistant',
          content:
            `${result.review_results.length} proposals ` +
            `${decision}. Decisions persisted successfully.`,
        },
      ])

      setPending(null)
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : String(err),
      )
    } finally {
      setLoading(false)
    }
  }
  const totalSavings = pending?.proposals.reduce(
  (sum, proposal) =>
    sum + proposal.estimated_savings_usd,
  0,
  ) ?? 0

  const totalShipments = new Set(
    pending?.proposals.flatMap(
      proposal => proposal.shipment_ids,
    ) ?? [],
  ).size
  
  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">
            AGENTIC INTELLIGENCE
          </div>
          <h1>AI Copilot</h1>
          <p>
            Analyze shipments, retrieve policies and manage
            consolidation proposals.
          </p>
        </div>
      </div>

      <section className="panel copilot-panel">

        <div className="panel-heading">
          <div className="copilot-header">
            <div className="service-icon">
              <Bot size={22} />
            </div>
            <div>
              <h2>Logistics Assistant</h2>
              <p>Azure AI Foundry · LangGraph · MCP</p>
            </div>
          </div>
          <span className="tag">Live agent</span>
        </div>

        <div className="chat-messages">

          {messages.length === 0 && (
            <div className="chat-welcome">
              <Sparkles size={36} />
              <h2>How can I help you today?</h2>
              <p>
                Ask about your shipments, business policies
                or consolidation opportunities.
              </p>

              <div className="suggestion-grid">
                {suggestions.map(suggestion => (
                  <button
                    key={suggestion}
                    onClick={() => handleSend(suggestion)}
                  >
                    {suggestion}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((message, index) => (
            <div
              key={index}
              className={`chat-message ${message.role}`}
            >
              <div className="message-avatar">
                {message.role === 'assistant'
                  ? <Bot size={19} />
                  : <User size={19} />}
              </div>

              <div className="message-body">
                <strong>
                  {message.role === 'assistant'
                    ? 'Logistics AI'
                    : 'You'}
                </strong>
                <div>{message.content}</div>
              </div>
            </div>
          ))}

          {pending && (
            <div className="review-card">

              <div className="review-heading">
                <ShieldCheck size={22} />
                <div>
                  <h2>Human approval required</h2>
                  <p>
                    Review the proposed consolidations
                    before continuing.
                  </p>
                </div>
              </div>
              
              <div className="review-proposals">
                {pending.proposals.map(proposal => (
                  <ProposalCard
                    key={proposal.proposal_id}
                    proposal={proposal}
                  />
                ))}
              </div>

              <div className="review-summary">
                <div>
                  <span>Estimated total savings</span>

                  <strong className="positive">
                    {totalSavings.toLocaleString('en-US', {
                      style: 'currency',
                      currency: 'USD',
                    })}
                  </strong>
                </div>

                <div>
                  <span>Shipments involved</span>
                  <strong>{totalShipments}</strong>
                </div>

                <div>
                  <span>Consolidation proposals</span>
                  <strong>{pending.proposals.length}</strong>
                </div>

              </div>
              
              <div className="review-actions">
                <button
                  className="reject-button"
                  disabled={loading}
                  onClick={() => handleReview('rejected')}
                >
                  <X size={17} />
                  Reject all
                </button>

                <button
                  className="approve-button"
                  disabled={loading}
                  onClick={() => handleReview('approved')}
                >
                  <Check size={17} />
                  Approve all
                </button>
              </div>

              <small className="thread-id">
                Thread: {pending.threadId}
              </small>
            </div>
          )}

          {loading && (
            <div className="chat-loading">
              <LoaderCircle size={19} className="spin" />
              Agent is processing your request...
            </div>
          )}

          {error && (
            <div className="chat-error">
              <AlertCircle size={19} />
              <span>{error}</span>
            </div>
          )}
        </div>

        <form
          className="chat-input"
          onSubmit={event => {
            event.preventDefault()
            void handleSend(question)
          }}
        >
          <input
            value={question}
            onChange={event =>
              setQuestion(event.target.value)
            }
            placeholder={
              pending
                ? 'Waiting for human approval...'
                : 'Ask the logistics copilot...'
            }
            disabled={loading || !!pending}
          />

          <button
            className="primary-button"
            type="submit"
            disabled={
              loading || !!pending || !question.trim()
            }
          >
            <Send size={18} />
            Send
          </button>
        </form>
      </section>
    </>
  )
}


