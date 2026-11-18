
export interface HealthResponse {
  status: string
}

export interface ConfigResponse {
  embedding_model: string
  rerank_model: string
  chunk_size: number
  chunk_overlap: number
  top_n_candidates: number
  rerank_candidates: number
  final_top_k: number
  rrf_k: number
  llm_provider: string
}

export interface KnowledgeBase {
  id: string
  name: string
  built_in: boolean
}

export interface KnowledgeBaseRequest {
  id: string
  name: string
}

export type JobStatus = 'queued' | 'processing' | 'ready' | 'failed'

export type DocumentStatus = JobStatus

export interface DocumentListItem {
  id: string
  original_filename: string
  extension: string
  size_bytes: number
  uploaded_at: string
  status: DocumentStatus
  chunk_count: number
  error: string | null
}

export interface Document {
  id: string
  original_filename: string
  internal_filename: string
  extension: string
  sha256: string
  size_bytes: number
  uploaded_at: string
  status: DocumentStatus
  chunk_count: number
  error: string | null
}

export interface Job {
  id: string
  knowledge_base_id: string
  document_ids: string[]
  status: JobStatus
  created_at: string
  updated_at: string
  error: string | null
}

export interface DocumentUploadResponse {
  document: Document
  job: Job
}

export interface SearchRequest {
  query: string
  top_k?: number
  mode?: 'vector' | 'hybrid'
}

export interface SearchResult {
  chunk_id: string
  doc_id: string
  source: string
  heading_path: string[]
  text: string
  token_count: number
  score: number
}

export interface SearchResponse {
  results: SearchResult[]
  timings_ms: Record<string, number>
}

export interface AskRequest {
  question: string
  top_k?: number
}

export interface AskResponse {
  answer: string
  answerable: boolean
  sources: SearchResult[]
  timings_ms: Record<string, number>
}
