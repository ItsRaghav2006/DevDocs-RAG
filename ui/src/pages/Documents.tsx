import SnapshotManager from '../components/research/SnapshotManager'
import { useCallback, useEffect, useRef, useState } from 'react'
import type { ChangeEvent } from 'react'
import {
  AlertCircle,
  CheckCircle2,
  Clock3,
  FileText,
  FolderOpen,
  Loader2,
  RefreshCw,
  Trash2,
  UploadCloud,
  X,
} from 'lucide-react'

import documentService from '../services/documentService'
import knowledgeBaseService from '../services/knowledgeBaseService'
import type {
  DocumentListItem,
  Job,
  KnowledgeBase,
  JobStatus,
} from '../types/api'

interface KnowledgeBaseSelection {
  kbId: string
}

type UploadItemStatus = 'queued' | 'uploading' | 'uploaded' | 'failed'

interface UploadItem {
  id: string
  file: File
  status: UploadItemStatus
  error?: string
}

const ACCEPTED_EXTENSIONS = new Set(['.pdf', '.docx', '.txt', '.md'])
const JOB_POLL_INTERVAL_MS = 3_000

function formatFileSize(size: number): string {
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / (1024 * 1024)).toFixed(1)} MB`
}

function formatDate(value: string): string {
  const date = new Date(value)
  return Number.isNaN(date.getTime())
    ? value
    : new Intl.DateTimeFormat(undefined, {
        dateStyle: 'medium',
        timeStyle: 'short',
      }).format(date)
}

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error ? error.message : fallback
}

function statusLabel(status: JobStatus): string {
  return status.charAt(0).toUpperCase() + status.slice(1)
}

function StatusBadge({ status }: { status: JobStatus }) {
  const style = {
    queued: 'border-amber-500/30 bg-amber-500/10 text-amber-300',
    processing: 'border-blue-500/30 bg-blue-500/10 text-blue-300',
    ready: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
    failed: 'border-red-500/30 bg-red-500/10 text-red-300',
  }[status]

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium ${style}`}
    >
      {status === 'processing' && <Loader2 size={12} className="animate-spin" />}
      {status === 'queued' && <Clock3 size={12} />}
      {status === 'ready' && <CheckCircle2 size={12} />}
      {status === 'failed' && <AlertCircle size={12} />}
      {statusLabel(status)}
    </span>
  )
}

export default function Documents() {
  const fileInputRef = useRef<HTMLInputElement>(null)
  const uploadLockRef = useRef(false)
  const selectionRef = useRef<KnowledgeBaseSelection | null>(null)
  const activeRequestRef = useRef<AbortController | null>(null)
  const [knowledgeBases, setKnowledgeBases] = useState<KnowledgeBase[]>([])
  const [selectedKbId, setSelectedKbId] = useState('')
  const [knowledgeBasesLoading, setKnowledgeBasesLoading] = useState(true)
  const [documents, setDocuments] = useState<DocumentListItem[]>([])
  const [jobs, setJobs] = useState<Job[]>([])
  const [dataLoading, setDataLoading] = useState(false)
  const [error, setError] = useState('')
  const [uploadItems, setUploadItems] = useState<UploadItem[]>([])
  const [uploading, setUploading] = useState(false)
  const [deletingId, setDeletingId] = useState<string | null>(null)

  const selectedKnowledgeBase = knowledgeBases.find(
    (knowledgeBase) => knowledgeBase.id === selectedKbId,
  )
  const hasActiveJobs = jobs.some(
    (job) => job.status === 'queued' || job.status === 'processing',
  )

  const loadData = useCallback(async (selection: KnowledgeBaseSelection, showLoading = false) => {
    if (selectionRef.current !== selection) return
    activeRequestRef.current?.abort()
    const request = new AbortController()
    activeRequestRef.current = request
    if (showLoading) setDataLoading(true)

    try {
      const [nextDocuments, nextJobs] = await Promise.all([
        documentService.listDocuments(selection.kbId, request.signal),
        documentService.listJobs(selection.kbId, request.signal),
      ])
      if (activeRequestRef.current === request) {
        setDocuments(nextDocuments)
        setJobs(nextJobs)
        setError('')
      }
    } catch (loadError) {
      if (activeRequestRef.current === request) {
        setError(errorMessage(loadError, 'Failed to load documents.'))
      }
    } finally {
      if (activeRequestRef.current === request) {
        activeRequestRef.current = null
        request.abort()
        setDataLoading(false)
      }
    }
  }, [])

  const selectKnowledgeBase = useCallback((kbId: string) => {
    if (selectionRef.current?.kbId === kbId) return
    activeRequestRef.current?.abort()
    activeRequestRef.current = null
    const selection = kbId ? { kbId } : null
    selectionRef.current = selection
    setSelectedKbId(kbId)
    setDocuments([])
    setJobs([])
    setUploadItems([])
    setDeletingId(null)
    setError('')
    if (selection) void loadData(selection, true)
    else setDataLoading(false)
  }, [loadData])

  useEffect(() => {
    let cancelled = false

    const loadKnowledgeBases = async () => {
      try {
        const values = await knowledgeBaseService.getAll()
        if (cancelled) return
        setKnowledgeBases(values)
        selectKnowledgeBase(values[0]?.id ?? '')
      } catch (loadError) {
        if (!cancelled) setError(errorMessage(loadError, 'Failed to load knowledge bases.'))
      } finally {
        if (!cancelled) setKnowledgeBasesLoading(false)
      }
    }

    void loadKnowledgeBases()
    return () => {
      cancelled = true
      selectionRef.current = null
      activeRequestRef.current?.abort()
      activeRequestRef.current = null
    }
  }, [selectKnowledgeBase])

  useEffect(() => {
    const selection = selectionRef.current
    if (!selection || selection.kbId !== selectedKbId || !hasActiveJobs) return

    const timer = window.setInterval(() => {
      if (!activeRequestRef.current) void loadData(selection)
    }, JOB_POLL_INTERVAL_MS)
    return () => window.clearInterval(timer)
  }, [hasActiveJobs, loadData, selectedKbId])

  const handleFileSelection = (event: ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(event.target.files ?? [])
    event.target.value = ''
    if (!files.length) return

    const invalidFiles = files.filter(
      (file) => !ACCEPTED_EXTENSIONS.has(
        `.${file.name.split('.').pop()?.toLowerCase() ?? ''}`,
      ),
    )
    if (invalidFiles.length) {
      setError(
        `Unsupported file type: ${invalidFiles.map((file) => file.name).join(', ')}`,
      )
    } else {
      setError('')
    }

    const validFiles = files.filter((file) =>
      ACCEPTED_EXTENSIONS.has(
        `.${file.name.split('.').pop()?.toLowerCase() ?? ''}`,
      ),
    )
    if (validFiles.length) {
      const timestamp = Date.now()
      setUploadItems((current) => [
        ...current,
        ...validFiles.map((file, index) => ({
          id: `${timestamp}-${index}-${file.name}`,
          file,
          status: 'queued' as const,
        })),
      ])
    }
  }

  const handleUpload = async () => {
    const selection = selectionRef.current
    if (
      uploadLockRef.current ||
      !selection ||
      selectedKnowledgeBase?.built_in
    ) {
      return
    }

    const pendingItems = uploadItems.filter((item) => item.status === 'queued')
    if (!pendingItems.length) return

    uploadLockRef.current = true
    setUploading(true)
    setError('')

    try {
      for (const item of pendingItems) {
        if (selectionRef.current !== selection) return
        setUploadItems((current) =>
          current.map((uploadItem) =>
            uploadItem.id === item.id
              ? { ...uploadItem, status: 'uploading', error: undefined }
              : uploadItem,
          ),
        )
        try {
          await documentService.uploadDocument(selection.kbId, item.file)
          if (selectionRef.current !== selection) return
          setUploadItems((current) =>
            current.map((uploadItem) =>
              uploadItem.id === item.id
                ? { ...uploadItem, status: 'uploaded', error: undefined }
                : uploadItem,
            ),
          )
        } catch (uploadError) {
          if (selectionRef.current !== selection) return
          setUploadItems((current) =>
            current.map((uploadItem) =>
              uploadItem.id === item.id
                ? {
                    ...uploadItem,
                    status: 'failed',
                    error: errorMessage(uploadError, 'Upload failed.'),
                  }
                : uploadItem,
            ),
          )
        }
      }
      await loadData(selection)
    } finally {
      uploadLockRef.current = false
      if (selectionRef.current === selection) setUploading(false)
    }
  }

  const handleDelete = async (document: DocumentListItem) => {
    const selection = selectionRef.current
    if (!selection || selectedKnowledgeBase?.built_in) return
    if (
      !window.confirm(
        `Are you sure you want to delete "${document.original_filename}"?`,
      )
    ) {
      return
    }

    setDeletingId(document.id)
    setError('')
    try {
      await documentService.deleteDocument(selection.kbId, document.id)
      await loadData(selection)
    } catch (deleteError) {
      if (selectionRef.current === selection) {
        setError(errorMessage(deleteError, 'Failed to delete document.'))
      }
    } finally {
      if (selectionRef.current === selection) {
        setDeletingId((current) => current === document.id ? null : current)
      }
    }
  }

  const refresh = () => {
    const selection = selectionRef.current
    if (selection) void loadData(selection, true)
  }

  const visibleJobs = [...jobs].sort(
    (left, right) =>
      new Date(right.created_at).getTime() - new Date(left.created_at).getTime(),
  )

  return (
    <div className="mx-auto max-w-7xl space-y-8">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-semibold text-white">Documents</h1>
          <p className="mt-1 text-sm text-slate-400">
            Upload and manage documentation in a knowledge base.
          </p>
        </div>
        <button
          type="button"
          onClick={refresh}
          disabled={!selectedKbId || dataLoading}
          className="flex items-center justify-center gap-2 rounded-lg border border-[var(--border)] px-4 py-2.5 text-sm text-slate-300 transition hover:bg-white/5 disabled:cursor-not-allowed disabled:opacity-50"
        >
          <RefreshCw size={16} className={dataLoading ? 'animate-spin' : ''} />
          Refresh
        </button>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-start justify-between gap-3 rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-300"
        >
          <p>{error}</p>
          <button
            type="button"
            onClick={() => setError('')}
            aria-label="Dismiss error"
          >
            <X size={17} />
          </button>
        </div>
      )}

      <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5">
        <label
          htmlFor="documents-knowledge-base"
          className="mb-2 block text-sm font-medium text-slate-300"
        >
          Knowledge base
        </label>
        <select
          id="documents-knowledge-base"
          value={selectedKbId}
          onChange={(event) => selectKnowledgeBase(event.target.value)}
          disabled={knowledgeBasesLoading || uploading}
          className="w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-4 py-2.5 text-sm text-white outline-none focus:border-blue-500 disabled:opacity-60 sm:max-w-md"
        >
          {knowledgeBasesLoading && <option value="">Loading knowledge bases…</option>}
          {!knowledgeBasesLoading && knowledgeBases.length === 0 && (
            <option value="">No knowledge bases available</option>
          )}
          {knowledgeBases.map((knowledgeBase) => (
            <option key={knowledgeBase.id} value={knowledgeBase.id}>
              {knowledgeBase.name}
              {knowledgeBase.built_in ? ' (read-only)' : ''}
            </option>
          ))}
        </select>
        {selectedKnowledgeBase?.built_in && (
          <p className="mt-2 text-xs text-amber-300">
            This built-in knowledge base is read-only. Document uploads and
            deletion are disabled.
          </p>
        )}
      </section>

      <section className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 sm:p-6">
        <div className="flex flex-col items-center justify-center rounded-xl border-2 border-dashed border-[var(--border)] px-5 py-10 text-center transition hover:border-blue-500/50 sm:py-12">
          <div className="flex h-14 w-14 items-center justify-center rounded-xl bg-blue-500/10 text-blue-400">
            <UploadCloud size={28} />
          </div>
          <h2 className="mt-5 text-base font-semibold text-white">
            Upload your documents
          </h2>
          <p className="mt-2 text-sm text-slate-400">
            Select one or more files to add to the selected knowledge base.
          </p>
          <p className="mt-3 text-xs text-slate-500">
            Supported formats: PDF, DOCX, TXT, MD
          </p>
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.docx,.txt,.md"
            multiple
            className="hidden"
            onChange={handleFileSelection}
            disabled={!selectedKbId || selectedKnowledgeBase?.built_in || uploading}
          />
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            disabled={!selectedKbId || selectedKnowledgeBase?.built_in || uploading}
            className="mt-5 rounded-lg bg-blue-600 px-5 py-2.5 text-sm font-medium text-white transition hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Browse Files
          </button>
        </div>

        {uploadItems.length > 0 && (
          <div className="mt-5 space-y-3">
            <h3 className="text-sm font-semibold text-slate-200">
              Upload queue
            </h3>
            <ul className="divide-y divide-[var(--border)] rounded-lg border border-[var(--border)]">
              {uploadItems.map((item) => (
                <li
                  key={item.id}
                  className="flex flex-col gap-2 px-4 py-3 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="flex min-w-0 items-center gap-3">
                    <FileText size={17} className="shrink-0 text-blue-400" />
                    <div className="min-w-0">
                      <p className="truncate text-sm text-slate-200">
                        {item.file.name}
                      </p>
                      <p className="text-xs text-slate-500">
                        {formatFileSize(item.file.size)}
                        {item.error ? ` · ${item.error}` : ''}
                      </p>
                    </div>
                  </div>
                  <span
                    className={`text-xs font-medium ${
                      item.status === 'failed'
                        ? 'text-red-300'
                        : item.status === 'uploaded'
                          ? 'text-emerald-300'
                          : 'text-slate-400'
                    }`}
                  >
                    {item.status === 'uploading'
                      ? 'Uploading…'
                      : item.status === 'uploaded'
                        ? 'Uploaded'
                        : item.status === 'failed'
                          ? 'Failed'
                          : 'Queued'}
                  </span>
                </li>
              ))}
            </ul>
            <button
              type="button"
              onClick={() => void handleUpload()}
              disabled={
                uploading ||
                selectedKnowledgeBase?.built_in ||
                !uploadItems.some((item) => item.status === 'queued')
              }
              className="flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {uploading ? (
                <Loader2 size={16} className="animate-spin" />
              ) : (
                <UploadCloud size={16} />
              )}
              {uploading ? 'Uploading…' : 'Upload queued files'}
            </button>
          </div>
        )}
      </section>

      <section className="overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--surface)]">
        <div className="flex items-center gap-3 border-b border-[var(--border)] p-5">
          <FolderOpen size={19} className="text-blue-400" />
          <h2 className="text-sm font-semibold text-white">Uploaded Documents</h2>
          <span className="ml-auto text-xs text-slate-500">
            {documents.length} {documents.length === 1 ? 'document' : 'documents'}
          </span>
        </div>

        {dataLoading ? (
          <div className="flex items-center justify-center gap-2 px-6 py-12 text-sm text-slate-400">
            <Loader2 size={17} className="animate-spin" />
            Loading documents…
          </div>
        ) : documents.length === 0 ? (
          <div className="flex flex-col items-center justify-center px-6 py-12 text-center">
            <FileText size={30} className="text-slate-600" />
            <p className="mt-3 text-sm font-medium text-slate-300">
              No documents to display
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Upload a supported file to get started.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-left text-sm">
              <thead className="bg-white/[0.02] text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-3 font-medium">Document</th>
                  <th className="px-5 py-3 font-medium">Size</th>
                  <th className="px-5 py-3 font-medium">Uploaded</th>
                  <th className="px-5 py-3 font-medium">Status</th>
                  <th className="px-5 py-3 font-medium">Chunks</th>
                  <th className="px-5 py-3 text-right font-medium">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]">
                {documents.map((document) => (
                  <tr key={document.id} className="hover:bg-white/[0.02]">
                    <td className="px-5 py-4">
                      <div className="flex items-center gap-3">
                        <FileText size={18} className="shrink-0 text-blue-400" />
                        <div className="min-w-0">
                          <p className="max-w-xs truncate font-medium text-slate-200">
                            {document.original_filename}
                          </p>
                          <p className="text-xs uppercase text-slate-500">
                            {document.extension.replace('.', '')}
                          </p>
                          {document.error && (
                            <p className="mt-1 max-w-xs text-xs text-red-300">
                              {document.error}
                            </p>
                          )}
                        </div>
                      </div>
                    </td>
                    <td className="whitespace-nowrap px-5 py-4 text-slate-400">
                      {formatFileSize(document.size_bytes)}
                    </td>
                    <td className="whitespace-nowrap px-5 py-4 text-slate-400">
                      {formatDate(document.uploaded_at)}
                    </td>
                    <td className="px-5 py-4">
                      <StatusBadge status={document.status} />
                    </td>
                    <td className="px-5 py-4 text-slate-400">
                      {document.chunk_count}
                    </td>
                    <td className="px-5 py-4 text-right">
                      <button
                        type="button"
                        onClick={() => void handleDelete(document)}
                        disabled={
                          selectedKnowledgeBase?.built_in ||
                          deletingId === document.id
                        }
                        aria-label={`Delete ${document.original_filename}`}
                        title="Delete document"
                        className="inline-flex items-center justify-center rounded-lg p-2 text-slate-400 transition hover:bg-red-500/10 hover:text-red-300 disabled:cursor-not-allowed disabled:opacity-40"
                      >
                        {deletingId === document.id ? (
                          <Loader2 size={16} className="animate-spin" />
                        ) : (
                          <Trash2 size={16} />
                        )}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--surface)]">
        <div className="flex items-center justify-between border-b border-[var(--border)] p-5">
          <div>
            <h2 className="text-sm font-semibold text-white">Indexing Jobs</h2>
            <p className="mt-1 text-xs text-slate-500">
              Active jobs update automatically while processing.
            </p>
          </div>
          {hasActiveJobs && (
            <span className="flex items-center gap-2 text-xs text-blue-300">
              <Loader2 size={14} className="animate-spin" />
              Updating
            </span>
          )}
        </div>
        {visibleJobs.length === 0 ? (
          <p className="px-5 py-8 text-center text-sm text-slate-500">
            No indexing jobs yet.
          </p>
        ) : (
          <ul className="divide-y divide-[var(--border)]">
            {visibleJobs.map((job) => (
              <li
                key={job.id}
                className="flex flex-col gap-2 px-5 py-4 sm:flex-row sm:items-center sm:justify-between"
              >
                <div>
                  <p className="text-sm font-medium text-slate-200">
                    {job.document_ids.length}{' '}
                    {job.document_ids.length === 1 ? 'document' : 'documents'} ·{' '}
                    {formatDate(job.created_at)}
                  </p>
                  {job.error && (
                    <p className="mt-1 text-xs text-red-300">{job.error}</p>
                  )}
                </div>
                <StatusBadge status={job.status} />
              </li>
            ))}
          </ul>
        )}
      </section>
      {selectedKbId && <SnapshotManager kbId={selectedKbId} documents={documents} />}
    </div>
  )
}
