
import { useEffect, useState } from 'react'

import {
  ShieldCheck,
  Brain,
  Search,
  GitBranch,
  RefreshCw,
  LoaderCircle,
  CheckCircle2,
  XCircle,
  MinusCircle,
} from 'lucide-react'

import {
  ResponsiveContainer,
  CartesianGrid,
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
} from 'recharts'

import { getEvaluations } from '../services/api'
import type { EvaluationResponse } from '../services/api'

function Status({ passed }: { passed: boolean | null }) {
  if (passed == null) {
    return <MinusCircle size={18} color="#64748b" />
  }

  return passed
    ? <CheckCircle2 size={18} color="#34d399" />
    : <XCircle size={18} color="#f87171" />
}

function Score({
  label,
  value,
}: {
  label: string
  value: number | null
}) {
  return (
    <div className="evaluation-score">
      <div className="score-heading">
        <span>{label}</span>
        <strong>
          {value == null ? '—' : `${value.toFixed(2)}/5`}
        </strong>
      </div>

      <div className="score-track">
        <div
          className="score-fill"
          style={{
            width: `${(value ?? 0) / 5 * 100}%`,
          }}
        />
      </div>
    </div>
  )
}

export default function Evaluations() {
  const [data, setData] =
    useState<EvaluationResponse | null>(null)

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  async function refresh() {
    setLoading(true)
    setError('')

    try {
      setData(await getEvaluations())
    } catch (err) {
      setError(
        err instanceof Error ? err.message : String(err)
      )
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void refresh()
  }, [])

  const retrieval = data?.retrieval.map(item => ({
    name: `K=${item.k}`,
    Precision: item.precision * 100,
    Recall: item.recall * 100,
    MRR: item.mrr * 100,
  })) ?? []

  const metrics = data ? [
    {
      label: 'Deterministic tests',
      value: `${data.deterministic.passed}/${data.deterministic.total}`,
      icon: ShieldCheck,
    },
    {
      label: 'Semantic tests',
      value: `${data.semantic.passed}/${data.semantic.total}`,
      icon: Brain,
    },
    {
      label: 'Retrieval MRR',
      value: data.retrieval[0]?.mrr.toFixed(2) ?? '—',
      icon: Search,
    },
    {
      label: 'HITL assertions',
      value: `${data.hitl.assertions_passed}/${data.hitl.assertions_total}`,
      icon: GitBranch,
    },
  ] : []

  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">
            AI QUALITY ENGINEERING
          </div>
          <h1>Evaluations</h1>
          <p>
            Agent quality, retrieval accuracy and
            workflow validation.
          </p>
        </div>

        <button
          className="primary-button"
          onClick={refresh}
          disabled={loading}
        >
          <RefreshCw size={16} />
          Refresh
        </button>
      </div>

      {loading && (
        <div className="chat-loading">
          <LoaderCircle size={18} className="spin" />
          Loading evaluation results...
        </div>
      )}

      {error && (
        <div className="chat-error">{error}</div>
      )}

      {data && (
        <>
          <div className="data-notice">
            Historical evaluation snapshot
            {' · '}
            {data.snapshot_at
              ? new Date(data.snapshot_at).toLocaleString()
              : 'Date unavailable'}
          </div>

          <div className="metrics-grid">
            {metrics.map(metric => {
              const Icon = metric.icon

              return (
                <article
                  className="metric-card"
                  key={metric.label}
                >
                  <div className="metric-header">
                    <span>{metric.label}</span>
                    <Icon size={19} />
                  </div>

                  <div className="metric-value">
                    {metric.value}
                  </div>

                  <div className="metric-detail">
                    Evaluation baseline
                  </div>
                </article>
              )
            })}
          </div>

          <div className="telemetry-grid">

            <section className="panel">
              <div className="panel-heading">
                <div>
                  <h2>Retrieval quality</h2>
                  <p>Precision, Recall and MRR by K</p>
                </div>
              </div>

              <div className="chart-container">
                <ResponsiveContainer
                  width="100%"
                  height={280}
                >
                  <LineChart data={retrieval}>
                    <CartesianGrid
                      stroke="#26354a"
                      strokeDasharray="3 3"
                    />
                    <XAxis
                      dataKey="name"
                      stroke="#94a3b8"
                    />
                    <YAxis
                      domain={[0, 100]}
                      unit="%"
                      stroke="#94a3b8"
                    />
                    <Tooltip
                      contentStyle={{
                        background: '#0f1829',
                        border: '1px solid #334155',
                        borderRadius: 8,
                      }}
                    />
                    <Legend />
                    <Line
                      dataKey="Precision"
                      stroke="#3b82f6"
                      strokeWidth={3}
                    />
                    <Line
                      dataKey="Recall"
                      stroke="#34d399"
                      strokeWidth={3}
                    />
                    <Line
                      dataKey="MRR"
                      stroke="#a78bfa"
                      strokeDasharray="5 5"
                      strokeWidth={2}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </section>

            <section className="panel">
              <div className="panel-heading">
                <div>
                  <h2>LLM-as-a-Judge</h2>
                  <p>Custom semantic evaluation</p>
                </div>
              </div>

              <div className="evaluation-scores">
                <Score
                  label="Correctness"
                  value={data.semantic.correctness}
                />
                <Score
                  label="Completeness"
                  value={data.semantic.completeness}
                />
                <Score
                  label="Relevance"
                  value={data.semantic.relevance}
                />
              </div>
            </section>

          </div>

          <section className="panel">
            <div className="panel-heading">
              <div>
                <h2>Azure AI Evaluation</h2>
                <p>Native Microsoft evaluation SDK</p>
              </div>
              <span className="tag">Threshold: 4/5</span>
            </div>

            <div className="evaluation-scores">
              {data.foundry.map(metric => (
                <div key={metric.name}>
                  <Score
                    label={metric.name.replaceAll('_', ' ')}
                    value={metric.score}
                  />

                  <div className="metric-detail">
                    {metric.evaluated}/{metric.expected}
                    {' evaluated · '}
                    {metric.passed} passed
                  </div>
                </div>
              ))}
            </div>
          </section>

          <section className="panel">
            <div className="panel-heading">
              <div>
                <h2>Golden Dataset</h2>
                <p>
                  {data.dataset_size} reference test cases
                </p>
              </div>
            </div>

            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Test case</th>
                    <th>Category</th>
                    <th>Deterministic</th>
                    <th>Semantic</th>
                    <th>Correctness</th>
                  </tr>
                </thead>

                <tbody>
                  {data.cases.map(test => (
                    <tr key={test.id}>
                      <td><strong>{test.id}</strong></td>
                      <td>{test.category}</td>
                      <td>
                        <Status passed={test.deterministic_passed} />
                      </td>
                      <td>
                        <Status passed={test.semantic_passed} />
                      </td>
                      <td>
                        {test.correctness == null
                          ? '—'
                          : `${test.correctness}/5`}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </>
  )
}

