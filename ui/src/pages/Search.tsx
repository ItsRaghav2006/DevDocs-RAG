
import { useEffect, useRef, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Search as SearchIcon } from 'lucide-react'

import TracePanel from '../components/research/TracePanel'
import VersionPicker from '../components/research/VersionPicker'
import type { EditionChoice } from '../components/research/VersionPicker'
import { buttonClass, errorText, fieldClass, panelClass, preferences, versionPath } from '../services/research'
import type { Stage, VersionSelection } from '../services/research'
import api from '../services/api'
import knowledgeBaseService from '../services/knowledgeBaseService'
import type { KnowledgeBase, SearchResponse } from '../types/api'

export default function Search() {
  const [mode, setMode] = useState<'hybrid' | 'vector' | 'versioned'>('hybrid')
  const [edition, setEdition] = useState<EditionChoice>({ library: '', first: '', second: '' })
  const [scoped, setScoped] = useState<VersionSelection | null>(null)
  const [diagnostics, setDiagnostics] = useState<Stage[] | null>(null)
  const [traceStatus, setTraceStatus] = useState('')
  const [tracePending, setTracePending] = useState(false)
  const [submitted, setSubmitted] = useState<{ query: string; mode: 'vector' | 'hybrid'; top_k: number } | null>(null)
  const [query, setQuery] = useState('')

  const [bases, setBases] = useState<KnowledgeBase[]>([])
  const [kbId, setKbId] = useState('')
  const [loadingBases, setLoadingBases] = useState(true)
  const [searching, setSearching] = useState(false)
  const [result, setResult] = useState<SearchResponse | null>(null)
  const [error, setError] = useState('')
  const queryRef = useRef<HTMLInputElement>(null)
  const { key, state } = useLocation()

  useEffect(() => {
    if (state?.focusQuery) queryRef.current?.focus()
  }, [key, state])

  useEffect(() => {
    let active = true
    knowledgeBaseService.getAll().then(values => {
      if (active) {
        setBases(values)
        setKbId(values[0]?.id ?? '')
      }
    }).catch((err: Error) => {
      if (active) setError(err.message)
    }).finally(() => {
      if (active) setLoadingBases(false)
    })
    return () => { active = false }
  }, [])

  const handleSearch = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!kbId || !query.trim() || searching || tracePending) return
    setSearching(true)
    setResult(null)
    setScoped(null)
    setDiagnostics(null)
    setTraceStatus('')
    setSubmitted(null)
    setError('')
    try {
      const top_k = preferences().top_k
      if (mode === 'versioned') {
        const { data } = await api.post<VersionSelection>(versionPath(kbId)+'/search', {
          question: query.trim(), top_k, library: edition.library || null,
          versions: [edition.first, edition.second].filter(Boolean),
          compare: Boolean(edition.second), unspecified: 'highest_stable',
        })
        setScoped(data)
      } else {
        const input = { query: query.trim(), mode, top_k }
        const { data } = await api.post<SearchResponse>(
          '/knowledge-bases/'+encodeURIComponent(kbId)+'/search', input, { timeout: 120_000 },
        )
        setResult(data)
        setSubmitted(input)
      }
    } catch (err) {
      const detail = err instanceof Error ? err.message : 'Search failed.'
      setError(detail.includes('index is not built')
        ? 'This knowledge base has no search index yet. Index a document to search it.'
        : detail)
    } finally {
      setSearching(false)
    }
  }

  const loadDiagnostics = async () => {
    if (!submitted || tracePending) return
    setTracePending(true); setTraceStatus('')
    try {
      const { data } = await api.post<{ trace: { stages: Stage[] } }>(
        '/knowledge-bases/'+encodeURIComponent(kbId)+'/search/diagnostics', submitted, { timeout: 120_000 },
      )
      setDiagnostics(data.trace.stages)
    } catch (err) { setTraceStatus(errorText(err)) }
    finally { setTracePending(false) }
  }

  return (
    <div className="mx-auto max-w-7xl space-y-8">
      <div>
        <h1 className="text-2xl font-semibold text-white">
          Search
        </h1>
        <p className="mt-1 text-sm text-slate-400">
          Find relevant information across your documentation.
        </p>
      </div>

      <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-6">
        <form onSubmit={handleSearch}>
          <label htmlFor="search-kb" className="block text-sm font-medium text-slate-300">
            Knowledge base
          </label>
          <select id="search-kb" value={kbId} disabled={loadingBases || searching || tracePending}
            onChange={event => {
              setKbId(event.target.value)
              setEdition({ library: '', first: '', second: '' })
              setResult(null); setScoped(null); setDiagnostics(null); setSubmitted(null); setTraceStatus('')
              setError('')
            }}
            className="my-3 w-full rounded-lg border border-[var(--border)] bg-[var(--background)] p-3 text-white"
          >
            {bases.length === 0 && <option value="">{loadingBases ? 'Loading...' : 'No knowledge bases available'}</option>}
            {bases.map(kb => <option key={kb.id} value={kb.id}>{kb.name}</option>)}
          </select>
          <label className="mb-3 grid gap-1 text-sm sm:max-w-sm">Retrieval strategy
            <select className={fieldClass} value={mode} disabled={searching || tracePending} onChange={e => {
              setMode(e.target.value as typeof mode); setResult(null); setScoped(null); setSubmitted(null)
              setDiagnostics(null); setTraceStatus(''); setError('')
            }}><option value="hybrid">Hybrid + reranking</option><option value="vector">Dense vector</option>
              <option value="versioned">Versioned BM25</option></select>
          </label>
          {mode === 'versioned' && <div className="mb-4"><VersionPicker kbId={kbId} value={edition}
            onChange={setEdition} disabled={searching} /></div>}
          <label
            htmlFor="search-query"
            className="mb-3 block text-sm font-medium text-slate-300"
          >
            Search your knowledge base
          </label>

          <div className="flex flex-col gap-3 sm:flex-row">
            <div className="flex flex-1 items-center gap-3 rounded-lg border border-[var(--border)] bg-[var(--background)] px-4">
              <SearchIcon size={19} className="shrink-0 text-slate-500" />

              <input
                id="search-query"
                ref={queryRef}
                type="text"
                autoComplete="off"
                disabled={searching}
                maxLength={10000}
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Enter keywords or a question..."
                className="w-full bg-transparent py-3 text-sm text-white outline-none placeholder:text-slate-500"
              />
            </div>

            <button
              type="submit"
              disabled={!kbId || !query.trim() || searching || tracePending}
              className="flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-5 py-3 text-sm font-medium text-white transition hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <SearchIcon size={17} />
              {searching ? 'Searching...' : 'Search'}
            </button>
          </div>
        </form>

        {error && <p role="alert" className="mt-4 text-sm text-red-300">{error}</p>}
      </div>

      {mode !== 'versioned' && <section aria-live="polite" aria-busy={searching}
        className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5">
        <h2 className="text-sm font-semibold text-white">Search Results</h2>
        {searching && <p className="mt-3 text-sm text-slate-400">Searching documentation...</p>}
        {result && result.results.length === 0 && <p className="mt-3 text-sm text-slate-400">No matching passages.</p>}
        {result && result.results.length > 0 && (
          <ol className="mt-4 list-decimal space-y-4 pl-6 text-sm text-slate-300">
            {result.results.map(hit => (
              <li key={hit.chunk_id} className="border-t border-[var(--border)] pt-3">
                <strong className="break-words text-white">{hit.source}</strong>
                {hit.heading_path.length > 0 && <p>{hit.heading_path.join(' / ')}</p>}
                <p className="my-2 whitespace-pre-wrap break-words">{hit.text}</p>
                <p className="break-all text-xs text-slate-400">Score {hit.score.toFixed(3)} | Chunk {hit.chunk_id}</p>
              </li>
            ))}
          </ol>
        )}
        {result && <p className="mt-4 text-xs text-slate-400">
          {Object.entries(result.timings_ms).map(([stage, ms]) => stage + ' ' + Math.round(ms) + ' ms').join(' | ')}
        </p>}
      </section>}
      {mode === 'versioned' && searching && <p role="status" className="text-sm text-slate-400">Searching documentation editions...</p>}
      {scoped && <section className={panelClass+' space-y-3'}>
        <h2 className="font-semibold">Edition results</h2>
        <p className="text-sm text-slate-400">{scoped.reason.replaceAll('_', ' ')}</p>
        {scoped.groups.map(group => <div key={group.scope.version} className="space-y-2">
          <h3 className="font-medium text-blue-300">{group.scope.library} {group.scope.version} · {group.scope.source_revision}</h3>
          {group.potentially_outdated && <p className="text-xs text-amber-300">A newer stable edition is registered.</p>}
          {!group.results.length && <p>No matching passages.</p>}
          {group.results.map(hit => <details key={hit.chunk_id}><summary className="cursor-pointer">{hit.source} · score {hit.score.toFixed(3)}{group.lifecycle_evidence.includes(hit.chunk_id) && ' · lifecycle language'}</summary><p className="whitespace-pre-wrap break-words text-sm text-slate-300">{hit.text}</p></details>)}
        </div>)}
      </section>}
      <section className={panelClass+' space-y-3'}>
        <h2 className="font-semibold">Retrieval diagnostics</h2>
        <p className="text-sm text-slate-400">Capture a separate diagnostic replay for vector or hybrid results. Adaptive, recovery and selective reranking traces are available in the <Link to="/evaluation" className="text-blue-300 underline">Evaluation Lab</Link>.</p>
        {submitted && submitted.query.length <= 1000 && <button type="button" onClick={() => void loadDiagnostics()}
          disabled={tracePending} className={buttonClass}>{tracePending ? 'Capturing trace…' : 'Capture diagnostic replay'}</button>}
        {submitted && submitted.query.length > 1000 && <p>Diagnostics are limited to 1,000 query characters.</p>}
        {traceStatus && <p role="alert" className="text-red-300">{traceStatus}</p>}
        {diagnostics && <TracePanel stages={diagnostics} />}
      </section>
    </div>
  )
}
