import api from './api'
import type { SearchResult } from '../types/api'

export interface Candidate {
  id?: string
  chunk_id?: string
  rank: number
  score: number
  rank_change?: number | null
  contributions?: Record<string, number>
  rrf_contributions?: Record<string, number>
}
export interface Stage {
  name: string
  count?: number
  candidate_count?: number
  latency_ms: number
  candidates: Candidate[]
}
export interface Trace {
  strategy: string
  query_id: string
  stages: Stage[]
  decisions: [string, string][]
  resources: Record<string, number | null>
}
export interface Strategy {
  name: string
  quality: Record<string, number | null>
  costs: Record<string, number | null>
  outcomes: Record<string, number | null>
  queries: Record<string, number | null>
}
export interface Experiment {
  id: string
  benchmark: string
  split: string
  classification: string
  protocol: string
  queries: number
  cohort_sha256?: string
  benchmark_sha256?: string
  corpus_sha256?: string
  revision?: string
  cpu_threads?: number
  models: Record<string, string>
}
export interface Report extends Experiment {
  strategies: Strategy[]
  traces: Trace[]
}
export interface Scope {
  library: string
  version: string
  release_id: string
  source_revision: string
}
export interface Snapshot extends Scope {
  snapshot_id: string
  document_key: string
  source: string
  source_sha256: string
  original_upload_sha256?: string | null
}
export interface SourceProof {
  marker: string
  provenance: string
  source_sha256?: string | null
  version?: string | null
  source_revision?: string | null
  start_line?: number | null
  end_line?: number | null
}
export interface Verification {
  claims: { claim: { claim_id: string; text: string }; status: string; reasons: string[] }[]
  sources: SourceProof[]
}
export interface Verified {
  decision: 'full' | 'partial' | 'abstain'
  answer: string
  sources: SearchResult[]
  reasons: string[]
  unresolved_claims: string[]
  verification: Verification | null
  corrections: { number: number; accepted: boolean; reason: string; wall_ms: number }[]
}
export interface VersionSelection {
  reason: string
  groups: { scope: Scope; results: SearchResult[]; lifecycle_evidence: string[];
    potentially_outdated: boolean }[]
}
export interface Preferences {
  top_k: number
  context_tokens: number
  timeout_seconds: number
  max_corrections: number
}
export const limits = {
  top_k: [1, 20], context_tokens: [64, 8000], timeout_seconds: [1, 300], max_corrections: [0, 2],
} as const
export const defaults: Preferences = { top_k: 5, context_tokens: 1200, timeout_seconds: 120,
  max_corrections: 1 }
const storageKey = 'devdocs-research-preferences'
export function validPreferences(data: Preferences) {
  return (Object.keys(limits) as (keyof Preferences)[]).every(key =>
    Number.isInteger(data[key]) && data[key] >= limits[key][0] && data[key] <= limits[key][1])
}
export function preferences(): Preferences {
  try {
    const stored = JSON.parse(localStorage.getItem(storageKey) ?? 'null') as Preferences | null
    if (stored && validPreferences(stored)) return stored
  } catch { /* Browser storage is optional. */ }
  return { ...defaults }
}
export function savePreferences(data: Preferences) {
  if (!validPreferences(data)) throw new Error('Enter whole numbers within the displayed limits.')
  localStorage.setItem(storageKey, JSON.stringify(data))
}
export const versionPath = (kb: string) => '/knowledge-bases/' + encodeURIComponent(kb) + '/versions'
export const errorText = (error: unknown) => error instanceof Error ? error.message : 'Request failed.'
export const getCatalog = (signal?: AbortSignal) => api.get<{
  experiments: Experiment[]; unavailable: number
}>('/evaluation/experiments', { signal }).then(({ data }) => data)
export const getReport = (id: string, signal?: AbortSignal) => api.get<Report>(
  '/evaluation/experiments/' + encodeURIComponent(id), { signal },
).then(({ data }) => data)
export const getSnapshots = (id: string, signal?: AbortSignal) => api.get<Snapshot[]>(
  versionPath(id), { signal },
).then(({ data }) => data)

export const fieldClass = 'min-w-0 rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2 text-sm text-white focus-visible:outline-blue-400'
export const buttonClass = 'rounded-lg border border-[var(--border)] px-3 py-2 text-sm text-blue-300 hover:bg-blue-500/10 disabled:opacity-40'
export const panelClass = 'min-w-0 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4 sm:p-5'
export const metric = (value: number | null | undefined) =>
  value == null ? 'Unavailable' : value.toLocaleString(undefined, { maximumFractionDigits: 4 })
