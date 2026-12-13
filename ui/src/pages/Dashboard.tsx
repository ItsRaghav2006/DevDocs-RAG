import Capabilities from '../components/research/Capabilities'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Database,
  FileText,
  Loader2,
  MessageSquare,
  RefreshCw,
  Search,
} from 'lucide-react'

import documentService from '../services/documentService'
import knowledgeBaseService from '../services/knowledgeBaseService'

interface DashboardMetrics {
  knowledgeBaseCount: number
  uploadedDocumentCount: number
}

async function fetchDashboardMetrics(): Promise<DashboardMetrics> {
  const knowledgeBases = await knowledgeBaseService.getAll()
  const customKnowledgeBases = knowledgeBases.filter(
    (knowledgeBase) => !knowledgeBase.built_in,
  )
  const documentLists = await Promise.all(
    customKnowledgeBases.map((knowledgeBase) =>
      documentService.listDocuments(knowledgeBase.id),
    ),
  )

  return {
    knowledgeBaseCount: knowledgeBases.length,
    uploadedDocumentCount: documentLists.reduce(
      (total, documents) => total + documents.length,
      0,
    ),
  }
}

function getErrorMessage(error: unknown): string {
  return error instanceof Error
    ? error.message
    : 'Unable to load dashboard statistics.'
}

export default function Dashboard() {
  const [metrics, setMetrics] = useState<DashboardMetrics | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const requestIdRef = useRef(0)

  useEffect(() => {
    let active = true
    const requestId = ++requestIdRef.current

    void fetchDashboardMetrics()
      .then((result) => {
        if (active && requestId === requestIdRef.current) {
          setMetrics(result)
          setError('')
          setLoading(false)
        }
      })
      .catch((loadError: unknown) => {
        if (active && requestId === requestIdRef.current) {
          setMetrics(null)
          setError(getErrorMessage(loadError))
          setLoading(false)
        }
      })

    return () => {
      active = false
      if (requestId === requestIdRef.current) requestIdRef.current += 1
    }
  }, [])

  const handleRetry = useCallback(async () => {
    const requestId = ++requestIdRef.current
    setLoading(true)
    setError('')
    setMetrics(null)

    try {
      const result = await fetchDashboardMetrics()
      if (requestId === requestIdRef.current) setMetrics(result)
    } catch (loadError) {
      if (requestId === requestIdRef.current) {
        setError(getErrorMessage(loadError))
      }
    } finally {
      if (requestId === requestIdRef.current) setLoading(false)
    }
  }, [])

  const stats = [
    {
      label: 'Knowledge Bases',
      value: metrics?.knowledgeBaseCount,
      icon: Database,
    },
    {
      label: 'Uploaded Documents (Custom KBs)',
      value: metrics?.uploadedDocumentCount,
      icon: FileText,
    },
  ]

  return (
    <div className="mx-auto max-w-7xl space-y-8">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-semibold text-white">Dashboard</h1>
          <p className="mt-1 text-sm text-slate-400">
            Welcome to your DevDocs-RAG workspace.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void handleRetry()}
          disabled={loading}
          className="flex items-center justify-center gap-2 rounded-lg border border-[var(--border)] px-4 py-2.5 text-sm text-slate-300 transition hover:bg-white/5 disabled:cursor-not-allowed disabled:opacity-50"
        >
          <RefreshCw size={16} className={loading ? 'animate-spin' : ''} />
          Refresh
        </button>
      </div>

      {error && (
        <div
          role="alert"
          className="flex flex-col gap-3 rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-300 sm:flex-row sm:items-center sm:justify-between"
        >
          <p>{error}</p>
          <button
            type="button"
            onClick={() => void handleRetry()}
            disabled={loading}
            className="self-start rounded-lg border border-red-400/30 px-3 py-1.5 font-medium transition hover:bg-red-500/10 disabled:opacity-50 sm:self-auto"
          >
            Retry
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {stats.map((stat) => {
          const Icon = stat.icon
          const value = loading ? 'Loading…' : error ? 'Unavailable' : stat.value

          return (
            <div
              key={stat.label}
              className="min-w-0 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5"
            >
              <div className="flex items-center justify-between gap-3">
                <p className="text-sm text-slate-400">{stat.label}</p>
                <Icon size={19} className="shrink-0 text-blue-400" />
              </div>

              <p
                className={`mt-4 flex min-h-8 items-center gap-2 font-semibold text-white ${
                  typeof value === 'number'
                    ? 'text-2xl'
                    : 'text-base sm:text-lg'
                }`}
              >
                {loading && (
                  <Loader2 size={16} className="animate-spin text-blue-400" />
                )}
                {value}
              </p>
            </div>
          )
        })}
        {[
          { label: 'Search documentation', path: '/search', icon: Search, action: 'Open Search' },
          { label: 'Ask a question', path: '/chat', icon: MessageSquare, action: 'Open AI Chat' },
        ].map(({ label, path, icon: Icon, action }) => (
          <Link
            key={path}
            to={path}
            className="min-w-0 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 transition hover:border-blue-500/50 focus-visible:outline-2 focus-visible:outline-blue-400"
          >
            <div className="flex items-center justify-between gap-3">
              <p className="text-sm text-slate-400">{label}</p>
              <Icon size={19} className="shrink-0 text-blue-400" />
            </div>
            <p className="mt-4 flex min-h-8 items-center text-base font-semibold text-white sm:text-lg">
              {action}
            </p>
          </Link>
        ))}
      </div>

      <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-6">
        <h2 className="text-base font-semibold text-white">Getting Started</h2>
        <p className="mt-2 text-sm leading-6 text-slate-400">
          Create a knowledge base, upload your documentation, and start asking
          questions with AI-powered answers and source citations.
        </p>
      </div>
      <Capabilities />
    </div>
  )
}
