
import { useEffect, useRef, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { Search as SearchIcon } from 'lucide-react'

import api from '../services/api'
import knowledgeBaseService from '../services/knowledgeBaseService'
import type { KnowledgeBase, SearchResponse } from '../types/api'

export default function Search() {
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
    if (!kbId || !query.trim() || searching) return
    setSearching(true)
    setResult(null)
    setError('')
    try {
      const response = await api.post<SearchResponse>(
        `/knowledge-bases/${encodeURIComponent(kbId)}/search`,
        { query: query.trim(), mode: 'hybrid', top_k: 5 },
        { timeout: 120_000 },
      )
      setResult(response.data)
    } catch (err) {
      const detail = err instanceof Error ? err.message : 'Search failed.'
      setError(detail.includes('index is not built')
        ? 'This knowledge base has no search index yet. Index a document to search it.'
        : detail)
    } finally {
      setSearching(false)
    }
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
          <select id="search-kb" value={kbId} disabled={loadingBases || searching}
            onChange={event => {
              setKbId(event.target.value)
              setResult(null)
              setError('')
            }}
            className="my-3 w-full rounded-lg border border-[var(--border)] bg-[var(--background)] p-3 text-white"
          >
            {bases.length === 0 && <option value="">{loadingBases ? 'Loading...' : 'No knowledge bases available'}</option>}
            {bases.map(kb => <option key={kb.id} value={kb.id}>{kb.name}</option>)}
          </select>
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
              disabled={!kbId || !query.trim() || searching}
              className="flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-5 py-3 text-sm font-medium text-white transition hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <SearchIcon size={17} />
              {searching ? 'Searching...' : 'Search'}
            </button>
          </div>
        </form>

        {error && <p role="alert" className="mt-4 text-sm text-red-300">{error}</p>}
      </div>

      <section aria-live="polite" aria-busy={searching}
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
      </section>
    </div>
  )
}
