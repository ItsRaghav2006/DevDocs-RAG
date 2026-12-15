import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import api from '../../services/api'
import { buttonClass, errorText, fieldClass, getCatalog, limits, panelClass, preferences, savePreferences } from '../../services/research'
import type { Experiment, Preferences } from '../../services/research'

interface CapabilitiesData { stable_search: string[]; experimental: string[]; offline_only: string[] }

export default function Capabilities({ settings = false }: { settings?: boolean }) {
  const [state, setState] = useState<{ caps?: CapabilitiesData; catalog?: Experiment[]; healthy?: boolean; error?: string }>({})
  const [values, setValues] = useState(preferences)
  const [message, setMessage] = useState('')
  const [invalid, setInvalid] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    const signal = controller.signal
    void Promise.allSettled([
      api.get<{ status: string }>('/health', { signal }),
      api.get<CapabilitiesData>('/evaluation/capabilities', { signal }),
      getCatalog(signal),
    ]).then(([health, caps, catalog]) => {
      if (signal.aborted) return
      setState({
        healthy: health.status === 'fulfilled' && health.value.data.status === 'healthy',
        caps: caps.status === 'fulfilled' ? caps.value.data : undefined,
        catalog: catalog.status === 'fulfilled' ? catalog.value.experiments : undefined,
        error: caps.status === 'rejected' ? errorText(caps.reason) : undefined,
      })
    })
    return () => controller.abort()
  }, [])
  return <section className={panelClass+' space-y-4'}>
    <h2 className="font-semibold">Research capabilities</h2>
    <p role="status" className="text-sm text-slate-300">API health: {state.healthy === undefined
      ? 'Checking…' : state.healthy ? 'Healthy' : 'Unavailable'}</p>
    {state.error && <p role="alert" className="text-sm text-amber-300">Research capabilities could not be loaded. {state.error}</p>}
    {state.caps && <dl className="grid gap-3 text-sm sm:grid-cols-3">
      {[['Stable retrieval', state.caps.stable_search], ['Experimental API', state.caps.experimental],
        ['Offline only', state.caps.offline_only]].map(([label, items]) =>
        <div key={String(label)}><dt className="text-xs text-slate-400">{label}</dt>
          <dd>{(items as string[]).join(' · ')}</dd></div>)}
    </dl>}
    <p className="text-sm"><Link to="/evaluation" className="text-blue-300 underline">Evaluation Lab</Link>{' · '}
      {state.catalog === undefined ? 'Saved experiment count unavailable' : state.catalog.length+' saved experiments'}
    </p>
    {settings && <form className="space-y-3 border-t border-[var(--border)] pt-3" onSubmit={e => {
      e.preventDefault(); setInvalid(false)
      try { savePreferences(values); setMessage('Saved for this browser.') }
      catch (err) { setInvalid(true); setMessage(errorText(err)) }
    }}>
      <p className="text-sm text-slate-300">Top K applies to Search and all Chat modes. Context budget, timeout and correction attempts apply to verified answers.</p>
      <div className="grid gap-3 sm:grid-cols-2">{(Object.keys(limits) as (keyof Preferences)[]).map(key =>
        <label className="grid gap-1 text-xs" key={key}>{key.replaceAll('_', ' ')}
          <input className={fieldClass} required type="number" min={limits[key][0]} max={limits[key][1]}
            value={Number.isNaN(values[key]) ? '' : values[key]}
            onChange={e => { setValues({ ...values, [key]: e.target.valueAsNumber }); setMessage('') }} />
        </label>)}</div>
      <button className={buttonClass}>Save request defaults</button>
      {message && <p role={invalid ? 'alert' : 'status'} className="text-sm">{message}</p>}
    </form>}
  </section>
}
