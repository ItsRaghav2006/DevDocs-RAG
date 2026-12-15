import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import api from '../../services/api'
import { buttonClass, errorText, fieldClass, getSnapshots, panelClass, versionPath } from '../../services/research'
import type { Snapshot } from '../../services/research'
import type { DocumentListItem, KnowledgeBase } from '../../types/api'

function SnapshotCatalog({ kbId, documents }: { kbId: string; documents?: DocumentListItem[] }) {
  const [rows, setRows] = useState<Snapshot[] | null>(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [action, setAction] = useState<'inspect' | 'register' | 'migrate'>('inspect')
  const [left, setLeft] = useState('')
  const [right, setRight] = useState('')
  const [change, setChange] = useState<{ content_changed: boolean; added_lines: number; removed_lines: number }>()
  const [selected, setSelected] = useState<(Snapshot & { text: string }) | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    getSnapshots(kbId, controller.signal).then(setRows)
      .catch(err => { if (!controller.signal.aborted) setError(errorText(err)) })
    return () => controller.abort()
  }, [kbId])
  const perform = async (operation: () => Promise<void>) => {
    setBusy(true); setError(''); setNotice('')
    try { await operation() } catch (err) { setError(errorText(err)) } finally { setBusy(false) }
  }
  const register = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const payload = Object.fromEntries(new FormData(event.currentTarget))
    const document = payload.document_id
    delete payload.document_id
    void perform(async () => {
      await api.post(versionPath(kbId)+(action === 'migrate' ? '/migrate/'+encodeURIComponent(String(document)) : ''), payload)
      setRows(await getSnapshots(kbId)); setAction('inspect'); setNotice('Source snapshot registered.')
    })
  }
  return <div className="space-y-3">
    {error && <p role="alert" className="break-words text-sm text-red-300">{error}</p>}
    {notice && <p role="status" className="text-sm text-emerald-300">{notice}</p>}
    {rows === null && !error && <p role="status">Loading snapshots…</p>}
    {rows?.length === 0 && <p className="text-sm text-slate-400">No registered snapshots. Provenance for legacy passages may be unavailable.</p>}
    <div className="flex flex-wrap gap-2">
      <button type="button" className={buttonClass} disabled={busy} onClick={() => setAction('register')}>Register snapshot</button>
      {Boolean(documents?.length) && <button type="button" className={buttonClass} disabled={busy}
        onClick={() => setAction('migrate')}>Snapshot an upload</button>}
      {action !== 'inspect' && <button type="button" className={buttonClass} disabled={busy}
        onClick={() => setAction('inspect')}>Cancel</button>}
    </div>
    {action !== 'inspect' && <form onSubmit={register} className="grid gap-2 sm:grid-cols-2">
      {action === 'migrate' && <label className="grid gap-1 text-xs">Original upload
        <select name="document_id" required className={fieldClass}><option value="">Select a document</option>
          {documents?.map(item => <option key={item.id} value={item.id}>{item.original_filename}</option>)}
        </select></label>}
      {[
        ['library', 'Library (lowercase)', 80, ''], ['version', 'Version', 80, ''],
        ['release_id', 'Release identifier', 120, ''], ['source_revision', 'Source revision', 120, ''],
        ['document_key', 'Stable document key', 250, ''],
        ...(action === 'register' ? [['source', 'Source name or URL', 500, '']] : []),
      ].map(([name, label, maxLength, pattern]) => <label key={name} className="grid gap-1 text-xs">{label}
        <input name={String(name)} required maxLength={Number(maxLength)}
          pattern={String(pattern) || undefined} className={fieldClass} />
      </label>)}
      {action === 'register' && <label className="grid gap-1 text-xs sm:col-span-2">Original text
        <textarea name="text" required maxLength={250000} rows={4} className={fieldClass} /></label>}
      <button className={buttonClass+' justify-self-start'} disabled={busy}>Save immutable snapshot</button>
    </form>}
    {Boolean(rows?.length) && <ul className="divide-y divide-[var(--border)]">
      {rows?.map(item => <li key={item.snapshot_id} className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm">
        <div className="min-w-0">
          <p className="break-words font-medium">{item.library} {item.version} · {item.document_key}</p>
          <p className="break-words text-xs text-slate-400">{item.release_id} · {item.source_revision} · {item.original_upload_sha256 ? 'Hash-checked upload' : 'Registered original'}</p>
        </div>
        <button type="button" disabled={busy} className={buttonClass} onClick={() => {
          setSelected(null)
          void perform(async () => setSelected((await api.get<Snapshot & { text: string }>(
            versionPath(kbId)+'/snapshots/'+encodeURIComponent(item.snapshot_id))).data))
        }}>Inspect snapshot</button>
      </li>)}
    </ul>}
    {selected && <div className="space-y-2 rounded-lg bg-[var(--background)] p-3 text-sm">
      <p className="break-all">Snapshot SHA-256: {selected.source_sha256}</p>
      {selected.original_upload_sha256 && <p className="break-all">Original SHA-256: {selected.original_upload_sha256}</p>}
      <details><summary className="cursor-pointer text-blue-300">Original text</summary>
        <pre className="max-h-52 overflow-auto whitespace-pre-wrap break-words">{selected.text}</pre></details>
      <button type="button" className={buttonClass} onClick={() => setSelected(null)}>Close snapshot</button>
    </div>}
    {(rows?.length ?? 0) > 1 && <div className="space-y-2 border-t border-[var(--border)] pt-3">
      <div className="flex flex-wrap gap-2">
        <label className="grid min-w-0 gap-1 text-xs">Before<select className={fieldClass} value={left}
          onChange={e => { setLeft(e.target.value); setRight(''); setChange(undefined) }}>
          <option value="">Select snapshot</option>{rows?.map(row =>
            <option key={row.snapshot_id} value={row.snapshot_id}>{row.library} {row.version} · {row.document_key}</option>)}
        </select></label>
        <label className="grid min-w-0 gap-1 text-xs">After<select className={fieldClass} value={right}
          onChange={e => { setRight(e.target.value); setChange(undefined) }} disabled={!left}>
          <option value="">Select same document</option>{rows?.filter(row => row.snapshot_id !== left &&
            rows.some(base => base.snapshot_id === left && base.library === row.library && base.document_key === row.document_key))
            .map(row => <option key={row.snapshot_id} value={row.snapshot_id}>{row.version} · {row.source_revision}</option>)}
        </select></label>
        <button type="button" className={buttonClass+' self-end'} disabled={busy || !left || !right}
          onClick={() => void perform(async () => setChange((await api.get(
            versionPath(kbId)+'/compare/'+encodeURIComponent(left)+'/'+encodeURIComponent(right))).data))}>
          Compare snapshots
        </button>
      </div>
      {change && <p role="status" className="text-sm">{change.content_changed ? 'Content changed' : 'Same content'} · {change.added_lines} added lines · {change.removed_lines} removed lines</p>}
    </div>}
  </div>
}

export default function SnapshotManager({ bases, kbId, documents }: {
  bases?: KnowledgeBase[]; kbId?: string; documents?: DocumentListItem[]
}) {
  const [open, setOpen] = useState(false)
  const [choice, setChoice] = useState('')
  const id = kbId ?? (bases?.some(base => base.id === choice) ? choice : bases?.[0]?.id)
  return <details className={panelClass} onToggle={e => setOpen(e.currentTarget.open)}>
    <summary className="cursor-pointer font-semibold text-white">Documentation versions and provenance</summary>
    {open && <div className="mt-3 space-y-3">
      {!kbId && bases && bases.length > 0 && <label className="grid max-w-sm gap-1 text-sm">Snapshot knowledge base
        <select className={fieldClass} value={id} onChange={e => setChoice(e.target.value)}>
          {bases.map(base => <option key={base.id} value={base.id}>{base.name}</option>)}
        </select>
      </label>}
      {id ? <SnapshotCatalog key={id} kbId={id} documents={documents} /> :
        <p className="text-sm text-slate-400">Select a knowledge base to inspect its snapshots.</p>}
    </div>}
  </details>
}
