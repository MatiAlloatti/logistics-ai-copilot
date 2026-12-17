import { useEffect, useState } from 'react'
import {
  Truck,
  LayoutDashboard,
  Bot,
  Activity,
  ShieldCheck,
  ChevronRight,
  CircleHelp,
} from 'lucide-react'

import Copilot from './components/Copilot'
import Operations from './components/Operations'
import Observability from './components/Observability'
import Evaluations from './components/Evaluations'

import './App.css'

type Page = 'operations' | 'copilot' | 'observability' | 'evaluations'

const navigation = [
  { id: 'operations', label: 'Operations', icon: LayoutDashboard },
  { id: 'copilot', label: 'AI Copilot', icon: Bot },
  { id: 'observability', label: 'Observability', icon: Activity },
  { id: 'evaluations', label: 'Evaluations', icon: ShieldCheck },
] as const


function App() {
  const [page, setPage] = useState<Page>('operations')
  const [connected, setConnected] = useState<boolean | null>(null)

  useEffect(() => {
    const checkHealth = async () => {
      try {
        const response = await fetch('/api/health')
        setConnected(response.ok)
      } catch {
        setConnected(false)
      }
    }

    void checkHealth()

    const timer = setInterval(checkHealth, 30000)

    return () => clearInterval(timer)
  }, [])

  const activePage = navigation.find(item => item.id === page)

  return (
    <div className="app-shell">

      <aside className="sidebar">

        <div className="brand">
          <div className="brand-icon">
            <Truck size={24} />
          </div>
          <div>
            <strong>Logistics AI</strong>
            <span>Intelligence platform</span>
          </div>
        </div>

        <div className="nav-label">WORKSPACE</div>

        <nav>
          {navigation.map(item => {
            const Icon = item.icon

            return (
              <button
                key={item.id}
                className={`nav-item ${page === item.id ? 'active' : ''}`}
                onClick={() => setPage(item.id)}
              >
                <Icon size={19} />
                <span>{item.label}</span>
                {page === item.id && <ChevronRight size={16} />}
              </button>
            )
          })}
        </nav>

        <div className="sidebar-bottom">
          <div className="environment">
            <span className={`status-dot ${
              connected === true
                ? 'online'
                : connected === false
                  ? 'offline'
                  : 'checking'
            }`} />
            <div>
              <strong>Development</strong>
              <small>
                {connected === null
                  ? 'Checking API'
                  : connected
                    ? 'API connected'
                    : 'API unavailable'}
              </small>
            </div>
          </div>

          <div className="sidebar-footer">
            <CircleHelp size={16} />
            <span>Azure AI reference project</span>
          </div>
        </div>
      </aside>

      <main className="main-content">

        <header className="topbar">
          <div className="breadcrumb">
            Workspace
            <ChevronRight size={14} />
            <strong>{activePage?.label}</strong>
          </div>

          <span className="environment-tag">
            DEVELOPMENT
          </span>
        </header>

        <div className="page-content">
          {page === 'operations' ? (
            <Operations onOpenCopilot={() => setPage('copilot')} />
          ) : page === 'copilot' ? (
            <Copilot />
          ) : page === 'observability' ? (
            <Observability />
          ) : (
            <Evaluations />
          )}
        </div>
        
      </main>
    </div>
  )
}

export default App
