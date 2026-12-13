import { useEffect, useState } from 'react'
import { errorText, fieldClass, getSnapshots } from '../../services/research'
import type { Snapshot } from '../../services/research'

export interface EditionChoice { library: string; first: string; second: string }

export default function VersionPicker({ kbId, value, onChange, disabled }: {
  kbId: string; value: EditionChoice; onChange: (value: EditionChoice) => void; disabled?: boolean
}) {
  const [state, setState] = useState<{ id: string; rows?: Snapshot[]; error?: string }>()
  useEffect(() => {
    if (!kbId) return
    const controller = new AbortController()
    getSnapshots(kbId, controller.signal).then(rows => setState({ id: kbId, rows }))
      .catch(e => { if (!controller.signal.aborted) setState({ id: kbId, error: errorText(e) }) })
    return () => controller.abort()
  }, [kbId])
  const rows = state?.id === kbId ? state.rows : undefined
  const libraries = [...new Set(rows?.map(row => row.library))]
  const versions = [...new Set(rows?.filter(row => row.library === value.library).map(row => row.version))]
  if (!kbId) return <p className="text-xs text-slate-400">Select a knowledge base.</p>
  if (state?.id === kbId && state.error) return <p role="alert" className="text-sm text-red-300">{state.error}</p>
  if (!rows) return <p role="status" className="text-sm">Loading editions…</p>
  if (!rows.length) return <p className="text-sm text-slate-400">No source snapshots registered. Add an edition under Knowledge Bases.</p>
  return <fieldset disabled={disabled} className="grid gap-2 sm:grid-cols-3">
    <label className="grid gap-1 text-xs">Library<select className={fieldClass} value={value.library}
      onChange={e => onChange({ library: e.target.value, first: '', second: '' })}>
      <option value="">Select library</option>{libraries.map(name => <option key={name}>{name}</option>)}
    </select></label>
    <label className="grid gap-1 text-xs">Edition<select className={fieldClass} value={value.first}
      onChange={e => onChange({ ...value, first: e.target.value, second: '' })}>
      <option value="">Highest stable</option>{versions.map(version => <option key={version}>{version}</option>)}
    </select></label>
    <label className="grid gap-1 text-xs">Compare to<select className={fieldClass} value={value.second} disabled={!value.first}
      onChange={e => onChange({ ...value, second: e.target.value })}>
      <option value="">No comparison</option>{versions.filter(version => version !== value.first)
        .map(version => <option key={version}>{version}</option>)}
    </select></label>
  </fieldset>
}
