import SnapshotManager from '../components/research/SnapshotManager'

import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import {
  Database,
  Plus,
  RefreshCw,
  Trash2,
  X,
  Loader2,
} from 'lucide-react'

import knowledgeBaseService from '../services/knowledgeBaseService'
import type { KnowledgeBase } from '../types/api'

export default function KnowledgeBases() {
  const [knowledgeBases, setKnowledgeBases] = useState<KnowledgeBase[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [showCreateForm, setShowCreateForm] = useState(false)
  const [creating, setCreating] = useState(false)
  const [deletingId, setDeletingId] = useState<string | null>(null)

  const [newId, setNewId] = useState('')
  const [newName, setNewName] = useState('')

  const fetchKnowledgeBases = useCallback(async () => {
    setLoading(true)
    setError('')

    try {
      const data = await knowledgeBaseService.getAll()
      setKnowledgeBases(data)
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Failed to load knowledge bases.',
      )
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    let cancelled = false

    const loadKnowledgeBases = async () => {
      try {
        const data = await knowledgeBaseService.getAll()

        if (!cancelled) {
          setKnowledgeBases(data)
          setError('')
        }
      } catch (err) {
        if (!cancelled) {
          setError(
            err instanceof Error
              ? err.message
              : 'Failed to load knowledge bases.',
          )
        }
      } finally {
        if (!cancelled) {
          setLoading(false)
        }
      }
    }

    void loadKnowledgeBases()

    return () => {
      cancelled = true
    }
  }, [])

  const handleCreate = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()

    if (!newId.trim() || !newName.trim()) {
      return
    }

    setCreating(true)
    setError('')

    try {
      await knowledgeBaseService.create({
        id: newId.trim(),
        name: newName.trim(),
      })

      setNewId('')
      setNewName('')
      setShowCreateForm(false)

      await fetchKnowledgeBases()
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Failed to create knowledge base.',
      )
    } finally {
      setCreating(false)
    }
  }

  const handleDelete = async (kb: KnowledgeBase) => {
    if (kb.built_in) {
      return
    }

    const confirmed = window.confirm(
      `Are you sure you want to delete "${kb.name}"?`,
    )

    if (!confirmed) {
      return
    }

    setDeletingId(kb.id)
    setError('')

    try {
      await knowledgeBaseService.delete(kb.id)
      await fetchKnowledgeBases()
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Failed to delete knowledge base.',
      )
    } finally {
      setDeletingId(null)
    }
  }

  return (
    <div className="mx-auto max-w-7xl space-y-8">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-semibold text-white">
            Knowledge Bases
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Manage your documentation collections.
          </p>
        </div>

        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => void fetchKnowledgeBases()}
            disabled={loading}
            className="flex items-center justify-center gap-2 rounded-lg border border-[var(--border)] px-4 py-2.5 text-sm text-slate-300 transition hover:bg-white/5 disabled:opacity-50"
          >
            <RefreshCw size={16} className={loading ? 'animate-spin' : ''} />
            Refresh
          </button>

          <button
            type="button"
            onClick={() => setShowCreateForm(true)}
            className="flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-blue-500"
          >
            <Plus size={17} />
            Create Knowledge Base
          </button>
        </div>
      </div>

      {error && (
        <div className="flex items-start justify-between gap-3 rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-300">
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

      {showCreateForm && (
        <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-6">
          <div className="mb-5 flex items-center justify-between">
            <h2 className="text-base font-semibold text-white">
              Create Knowledge Base
            </h2>

            <button
              type="button"
              onClick={() => setShowCreateForm(false)}
              className="text-slate-400 hover:text-white"
              aria-label="Close form"
            >
              <X size={19} />
            </button>
          </div>

          <form onSubmit={handleCreate} className="space-y-4">
            <div>
              <label
                htmlFor="kb-id"
                className="mb-2 block text-sm text-slate-300"
              >
                Knowledge Base ID
              </label>
              <input
                id="kb-id"
                value={newId}
                onChange={(event) => setNewId(event.target.value)}
                placeholder="e.g. my-documentation"
                required
                className="w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-4 py-2.5 text-sm text-white outline-none placeholder:text-slate-500 focus:border-blue-500"
              />
            </div>

            <div>
              <label
                htmlFor="kb-name"
                className="mb-2 block text-sm text-slate-300"
              >
                Knowledge Base Name
              </label>
              <input
                id="kb-name"
                value={newName}
                onChange={(event) => setNewName(event.target.value)}
                placeholder="e.g. My Documentation"
                required
                className="w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-4 py-2.5 text-sm text-white outline-none placeholder:text-slate-500 focus:border-blue-500"
              />
            </div>

            <div className="flex justify-end gap-3">
              <button
                type="button"
                onClick={() => setShowCreateForm(false)}
                className="rounded-lg border border-[var(--border)] px-4 py-2 text-sm text-slate-300 hover:bg-white/5"
              >
                Cancel
              </button>

              <button
                type="submit"
                disabled={creating || !newId.trim() || !newName.trim()}
                className="flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {creating && <Loader2 size={15} className="animate-spin" />}
                {creating ? 'Creating...' : 'Create'}
              </button>
            </div>
          </form>
        </div>
      )}

      <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-6">
        {loading ? (
          <div className="flex items-center justify-center gap-3 py-16 text-sm text-slate-400">
            <Loader2 size={20} className="animate-spin" />
            Loading knowledge bases...
          </div>
        ) : knowledgeBases.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-12 text-center">
            <div className="flex h-14 w-14 items-center justify-center rounded-xl bg-blue-500/10 text-blue-400">
              <Database size={27} />
            </div>

            <h2 className="mt-5 text-base font-semibold text-white">
              No Knowledge Bases Found
            </h2>

            <p className="mt-2 max-w-md text-sm leading-6 text-slate-400">
              Create a collection to organize documentation and enable
              AI-powered search.
            </p>

            <button
              type="button"
              onClick={() => setShowCreateForm(true)}
              className="mt-5 flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-500"
            >
              <Plus size={16} />
              Create Knowledge Base
            </button>
          </div>
        ) : (
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-white">
                Your Collections
              </h2>
              <span className="text-xs text-slate-400">
                {knowledgeBases.length} total
              </span>
            </div>

            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              {knowledgeBases.map((kb) => (
                <div
                  key={kb.id}
                  className="flex items-center justify-between gap-4 rounded-lg border border-[var(--border)] bg-[var(--background)] p-4"
                >
                  <div className="flex min-w-0 items-center gap-3">
                    <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg bg-blue-500/10 text-blue-400">
                      <Database size={21} />
                    </div>

                    <div className="min-w-0">
                      <h3 className="truncate text-sm font-medium text-white">
                        {kb.name}
                      </h3>
                      <p className="mt-1 truncate text-xs text-slate-500">
                        ID: {kb.id}
                      </p>
                    </div>
                  </div>

                  <div className="flex shrink-0 items-center gap-3">
                    <span
                      className={`rounded-full px-2.5 py-1 text-xs ${
                        kb.built_in
                          ? 'bg-blue-500/10 text-blue-400'
                          : 'bg-slate-500/10 text-slate-300'
                      }`}
                    >
                      {kb.built_in ? 'Built-in' : 'Custom'}
                    </span>

                    {!kb.built_in && (
                      <button
                        type="button"
                        onClick={() => void handleDelete(kb)}
                        disabled={deletingId === kb.id}
                        aria-label={`Delete ${kb.name}`}
                        title="Delete knowledge base"
                        className="rounded-lg p-2 text-slate-400 transition hover:bg-red-500/10 hover:text-red-400 disabled:opacity-50"
                      >
                        {deletingId === kb.id ? (
                          <Loader2 size={17} className="animate-spin" />
                        ) : (
                          <Trash2 size={17} />
                        )}
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
      <SnapshotManager bases={knowledgeBases} />
    </div>
  )
}
