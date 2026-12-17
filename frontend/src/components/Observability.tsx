
import { useEffect, useState } from 'react'

import {
  Activity,
  Timer,
  Brain,
  Cpu,
  RefreshCw,
  LoaderCircle,
  CheckCircle2,
  Wrench,
  AlertCircle,
} from 'lucide-react'

import {
  BarChart,
  Bar,
  PieChart,
  Pie,
  Cell,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from 'recharts'

import { getObservability } from '../services/api'
import type { ObservabilityResponse } from '../services/api'

const eventLabels: Record<string, string> = {
  retrieval_completed: 'Retrieval',
  llm_completed: 'LLM inference',
  tool_completed: 'MCP execution',
  workflow_completed: 'Full workflow',
  workflow_started: 'Workflow started',
  workflow_failed: 'Workflow failed',
}

function formatLatency(value: unknown): string {
  if (
    typeof value !== 'number' ||
    !Number.isFinite(value)
  ) {
    return '—'
  }

  return `${(value / 1000).toFixed(2)} s`
}

const number = (value: number) =>
  value.toLocaleString('en-US')

export default function Observability() {
  const [data, setData] =
    useState<ObservabilityResponse | null>(null)

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  async function refresh() {
    setLoading(true)
    setError('')

    try {
      setData(await getObservability())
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

  useEffect(() => {
    void refresh()
  }, [])

  const metrics = data ? [
    {
      label: 'Completed workflows',
      value: number(data.metrics.workflows_completed),
      icon: CheckCircle2,
    },
    {
      label: 'Average workflow latency',
      value: formatLatency(
        data.metrics.avg_workflow_latency_ms,
      ),
      icon: Timer,
    },
    {
      label: 'Total tokens',
      value: number(data.metrics.total_tokens),
      icon: Cpu,
    },
    {
      label: 'LLM calls',
      value: number(data.metrics.llm_calls),
      icon: Brain,
    },
    {
      label: 'MCP tool calls',
      value: number(data.metrics.tool_calls),
      icon: Wrench,
    },
    {
      label: 'Workflow failures',
      value: number(data.metrics.workflows_failed),
      icon: AlertCircle,
    },
  ] : []

  const latencyData = (data?.events ?? [])
    .filter(event =>
      typeof event.avg_latency_ms === 'number'
      && Number.isFinite(event.avg_latency_ms)
    )
    .map(event => ({
      name: eventLabels[event.Event] ?? event.Event,
      average: Number(
        (Number(event.avg_latency_ms) / 1000).toFixed(3)
      ),
      p95: event.p95_latency_ms == null
        ? null
        : Number(
            (event.p95_latency_ms / 1000).toFixed(3)
          ),
    }))

  const tokenData = data ? [
    {
      name: 'Input tokens',
      value: data.metrics.input_tokens,
      color: '#3b82f6',
    },
    {
      name: 'Output tokens',
      value: data.metrics.output_tokens,
      color: '#8b5cf6',
    },
  ] : []

  const tooltipStyle = {
    backgroundColor: '#0f1829',
    border: '1px solid #334155',
    borderRadius: 8,
    color: '#e2e8f0',
  }

  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">
            SYSTEM TELEMETRY
          </div>
          <h1>Observability</h1>
          <p>
            Monitor agent performance, latency,
            token consumption and execution events.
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
          <LoaderCircle className="spin" size={18} />
          Querying Azure Log Analytics...
        </div>
      )}

      {error && (
        <div className="chat-error">{error}</div>
      )}

      {data && (
        <>
          <div className="data-notice">
            {data.source} · Last {data.window_hours} hours
            {' · '}
            Delayed ingestion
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
                    Last {data.window_hours} hours
                  </div>
                </article>
              )
            })}
          </div>

          <div className="telemetry-grid">

            <section className="panel">
              <div className="panel-heading">
                <div>
                  <h2>Execution latency</h2>
                  <p>Average and p95 by component</p>
                </div>
                <Activity size={20} />
              </div>

              <div className="chart-container">
                {latencyData.length > 0 ? (
                  <ResponsiveContainer
                    width="100%"
                    height={300}
                  >
                    <BarChart data={latencyData}>
                      <CartesianGrid
                        stroke="#26354a"
                        strokeDasharray="3 3"
                        vertical={false}
                      />

                      <XAxis
                        dataKey="name"
                        stroke="#94a3b8"
                        fontSize={11}
                      />

                      <YAxis
                        stroke="#94a3b8"
                        fontSize={11}
                        unit="s"
                      />

                      <Tooltip
                        contentStyle={tooltipStyle}
                        itemStyle={{ color: '#e2e8f0' }}
                        cursor={{ fill: '#26354a' }}
                      />

                      <Legend />

                      <Bar
                        dataKey="average"
                        name="Average (s)"
                        fill="#3b82f6"
                        radius={[5, 5, 0, 0]}
                      />

                      <Bar
                        dataKey="p95"
                        name="P95 (s)"
                        fill="#8b5cf6"
                        radius={[5, 5, 0, 0]}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                ) : (
                  <p>No latency data available.</p>
                )}
              </div>
            </section>

            <section className="panel">
              <div className="panel-heading">
                <div>
                  <h2>Token consumption</h2>
                  <p>Input and output distribution</p>
                </div>
                <Cpu size={20} />
              </div>

              <div className="chart-container">
                {data.metrics.total_tokens > 0 ? (
                  <ResponsiveContainer
                    width="100%"
                    height={300}
                  >
                    <PieChart>
                      <Pie
                        data={tokenData}
                        dataKey="value"
                        nameKey="name"
                        innerRadius={65}
                        outerRadius={105}
                        paddingAngle={3}
                        stroke="none"
                      >
                        {tokenData.map(entry => (
                          <Cell
                            key={entry.name}
                            fill={entry.color}
                          />
                        ))}
                      </Pie>

                      <Tooltip
                        contentStyle={tooltipStyle}
                        itemStyle={{ color: '#e2e8f0' }}
                      />

                      <Legend />
                    </PieChart>
                  </ResponsiveContainer>
                ) : (
                  <p>No token consumption recorded.</p>
                )}
              </div>

              <div className="token-summary">
                {tokenData.map(token => (
                  <div key={token.name}>
                    <span>{token.name}</span>
                    <strong>{number(token.value)}</strong>
                  </div>
                ))}
              </div>
            </section>

          </div>

          <section className="panel">
            <div className="panel-heading">
              <div>
                <h2>Execution events</h2>
                <p>Aggregated structured telemetry</p>
              </div>
              <span className="tag">KQL query</span>
            </div>

            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Event</th>
                    <th>Count</th>
                    <th>Average latency</th>
                    <th>P95 latency</th>
                    <th>Tokens</th>
                  </tr>
                </thead>

                <tbody>
                  {data.events.map(event => (
                    <tr key={event.Event}>
                      <td>
                        <strong>{event.Event}</strong>
                      </td>
                      <td>{event.count}</td>
                      <td>
                        {formatLatency(event.avg_latency_ms)}
                      </td>
                      <td>
                        {formatLatency(event.p95_latency_ms)}
                      </td>
                      <td>{number(event.total_tokens)}</td>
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


