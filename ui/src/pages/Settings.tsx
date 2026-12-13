import Capabilities from '../components/research/Capabilities'
import { useEffect, useState } from 'react'
import { Info, Server, Code2, ExternalLink } from 'lucide-react'

import api from '../services/api'
import type { ConfigResponse } from '../types/api'

type ConfigState =
  | { status: 'loading' }
  | { status: 'loaded'; data: ConfigResponse }
  | { status: 'error'; message: string }

export default function Settings() {
  const [config, setConfig] = useState<ConfigState>({ status: 'loading' })
  const [request, setRequest] = useState(0)
  const backendUrl = new URL(api.getUri(), window.location.href)

  useEffect(() => {
    const controller = new AbortController()
    void api.get<ConfigResponse>('/config', { signal: controller.signal })
      .then(({ data }) => {
        if (!controller.signal.aborted) setConfig({ status: 'loaded', data })
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        setConfig({
          status: 'error',
          message: error instanceof Error ? error.message : 'Unable to load backend configuration.',
        })
      })
    return () => controller.abort()
  }, [request])

  return (
    <div className="mx-auto max-w-7xl space-y-8">
      <div>
        <h1 className="text-2xl font-semibold text-white">
          Settings
        </h1>
        <p className="mt-1 text-sm text-slate-400">
          Application information and environment details.
        </p>
      </div>

      <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)]">
        <div className="flex items-center gap-3 border-b border-[var(--border)] p-5">
          <Info size={19} className="text-blue-400" />
          <h2 className="text-sm font-semibold text-white">
            About DevDocs-RAG
          </h2>
        </div>

        <div className="space-y-4 p-5">
          <div>
            <p className="text-sm font-medium text-slate-200">
              DevDocs-RAG
            </p>
            <p className="mt-1 text-sm text-slate-400">
              Hybrid Search and Cited Question Answering System.
            </p>
          </div>

          <p className="text-sm leading-6 text-slate-400">
            A documentation-based retrieval-augmented generation
            application that helps developers find information and
            receive answers supported by relevant sources.
          </p>
        </div>
      </section>

      <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)]">
        <div className="flex items-center gap-3 border-b border-[var(--border)] p-5">
          <Server size={19} className="text-blue-400" />
          <h2 className="text-sm font-semibold text-white">
            Backend Configuration
          </h2>
        </div>

        <div className="space-y-4 p-5">
          <div>
            <p className="text-xs text-slate-500">Backend URL</p>
            <p className="mt-1 break-all text-sm text-slate-200">
              {backendUrl.href.replace(/\/$/, '')}
            </p>
          </div>

          <div>
            <p className="text-xs text-slate-500">API Documentation</p>
            <a
              href={api.getUri({ url: '/docs' })}
              target="_blank"
              rel="noreferrer"
              className="mt-1 inline-flex items-center gap-2 text-sm text-blue-400 hover:text-blue-300"
            >
              Open Swagger UI
              <ExternalLink size={14} />
            </a>
          </div>
          {config.status === 'loading' && (
            <p role="status" className="text-sm text-slate-400">Loading backend configuration...</p>
          )}
          {config.status === 'error' && (
            <div className="text-sm text-red-300">
              <p role="alert">{config.message}</p>
              <button
                type="button"
                className="mt-2 font-medium underline underline-offset-2"
                onClick={() => {
                  setConfig({ status: 'loading' })
                  setRequest((current) => current + 1)
                }}
              >
                Retry configuration
              </button>
            </div>
          )}
          {config.status === 'loaded' && (
            <dl className="grid gap-4 border-t border-[var(--border)] pt-4 text-sm sm:grid-cols-2">
              {[
                ['Embedding model', config.data.embedding_model],
                ['Reranking model', config.data.rerank_model],
                ['LLM provider reported by /config', config.data.llm_provider],
                ['Chunk size / overlap', `${config.data.chunk_size} / ${config.data.chunk_overlap}`],
                ['Retrieval / reranking candidates', `${config.data.top_n_candidates} / ${config.data.rerank_candidates}`],
                ['Final top K', config.data.final_top_k],
                ['Reciprocal rank fusion K', config.data.rrf_k],
              ].map(([label, value]) => (
                <div key={label}>
                  <dt className="text-xs text-slate-500">{label}</dt>
                  <dd className="mt-1 break-words text-slate-200">{value}</dd>
                </div>
              ))}
            </dl>
          )}
        </div>
      </section>

      <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)]">
        <div className="flex items-center gap-3 border-b border-[var(--border)] p-5">
          <Code2 size={19} className="text-blue-400" />
          <h2 className="text-sm font-semibold text-white">
            Frontend Technology
          </h2>
        </div>

        <div className="flex flex-wrap gap-2 p-5">
          {[
            'React',
            'TypeScript',
            'Vite',
            'Tailwind CSS',
            'React Router',
            'Axios',
            'Lucide React',
          ].map((technology) => (
            <span
              key={technology}
              className="rounded-lg border border-[var(--border)] bg-white/[0.03] px-3 py-2 text-xs text-slate-300"
            >
              {technology}
            </span>
          ))}
        </div>
      </section>
      <Capabilities settings />
    </div>
  )
}
