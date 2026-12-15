import { useEffect, useState } from 'react'
import { Download, FlaskConical } from 'lucide-react'
import TracePanel from '../components/research/TracePanel'
import api from '../services/api'
import { buttonClass, errorText, fieldClass, getCatalog, getReport, metric, panelClass } from '../services/research'
import type { Experiment, Report, Strategy } from '../services/research'

function MetricsTable({ rows, field }: { rows: Strategy[]; field: 'costs' | 'outcomes' }) {
  const columns = [...new Set(rows.flatMap(row => Object.keys(row[field])))]
  if (!columns.length) return <p className="text-sm text-slate-400">Unavailable for this experiment.</p>
  return <div className="overflow-x-auto"><table className="w-full text-left text-sm">
    <thead className="text-xs text-slate-400"><tr><th>Strategy</th>{columns.map(key =>
      <th key={key} className="px-2 py-2">{key.replaceAll('_', ' ')}</th>)}</tr></thead>
    <tbody>{rows.map(row => <tr key={row.name} className="border-t border-[var(--border)]">
      <th scope="row" className="py-2 font-medium">{row.name.replaceAll('_', ' ')}</th>
      {columns.map(key => <td key={key} className="px-2 py-2 tabular-nums">{metric(row[field][key])}</td>)}
    </tr>)}</tbody>
  </table></div>
}

function Details({ report }: { report: Report }) {
  const available = [...new Set(report.strategies.flatMap(row => Object.keys(row.quality)))]
    .sort((a, b) => Number(a.split('@')[1]) - Number(b.split('@')[1]) || a.localeCompare(b))
  const [key, setKey] = useState(available.includes('ndcg@10') ? 'ndcg@10' : available[0] ?? '')
  const [baseline, setBaseline] = useState(report.strategies.find(r => r.name === 'hybrid')?.name ??
    report.strategies[0]?.name ?? '')
  const [challenger, setChallenger] = useState(report.strategies.at(-1)?.name ?? '')
  const [traceIndex, setTraceIndex] = useState('0')
  const before = report.strategies.find(row => row.name === baseline)
  const after = report.strategies.find(row => row.name === challenger)
  const deltas = Object.entries(after?.queries ?? {}).flatMap(([query, value]) => {
    const prior = before?.queries[query]
    return prior == null || value == null ? [] : [{ query, prior, value, delta: value-prior }]
  }).sort((a, b) => Math.abs(b.delta)-Math.abs(a.delta))
  const trace = report.traces[Number(traceIndex)]
  const trade = report.strategies.flatMap(row => row.quality[key] == null ||
    row.costs.response_p95_ms == null ? [] : [{ name: row.name, quality: row.quality[key],
    latency: row.costs.response_p95_ms }])
  const maxLatency = Math.max(1, ...trade.map(row => row.latency))
  return <>
    <section className={panelClass+' space-y-4'}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-semibold">Retrieval quality</h2>
        {available.length > 0 && <label className="text-sm text-slate-300">Metric{' '}
          <select className={fieldClass} value={key} onChange={e => setKey(e.target.value)}>
            {available.map(name => <option key={name} value={name}>{name.toUpperCase()}</option>)}
          </select>
        </label>}
      </div>
      {!available.length && <p className="text-sm text-slate-400">Retrieval quality was not measured in this run.</p>}
      {available.length > 0 && <div className="grid gap-5 lg:grid-cols-2">
        <div className="space-y-3" aria-label={key+' by strategy'}>
          {report.strategies.map(row => <div key={row.name} className="text-sm">
            <div className="flex justify-between gap-2"><span>{row.name.replaceAll('_', ' ')}</span>
              <span className="tabular-nums">{metric(row.quality[key])}</span></div>
            <div className="mt-1 h-2 rounded-full bg-[var(--background)]">
              <div className="h-full rounded-full bg-blue-500" style={{ width:
                Math.max(0, Math.min(100, (row.quality[key] ?? 0)*100))+'%' }} /></div>
          </div>)}
        </div>
        {trade.length > 0 && <div className="rounded-lg bg-[var(--background)] p-3">
          <h3 className="text-sm font-medium">Quality versus response cost</h3>
          <svg viewBox="0 0 360 170" className="mt-2 w-full" role="img"
            aria-label={key+' versus p95 response latency (log scale); values in strategy and cost tables'}>
            <path d="M34 12 V138 H345" fill="none" stroke="#64748b" />
            {[0, .5, 1].map(value => <g key={value}><text x="3" y={142-value*115}
              fill="#94a3b8" fontSize="10">{value}</text><path
              d={'M34 '+(137-value*115)+' H345'} stroke="#243247" /></g>)}
            {trade.map((row, i) => <circle key={row.name} cx={36+299*Math.log1p(row.latency)/Math.log1p(maxLatency)}
              cy={137-row.quality*115} r={5+i%2} fill={['#60a5fa','#34d399','#fbbf24','#c084fc'][i%4]}>
              <title>{row.name} · {metric(row.quality)} · {metric(row.latency)} ms</title>
            </circle>)}
            <text x="100" y="157" fill="#94a3b8" fontSize="11">p95 response ms · log scale</text>
          </svg>
        </div>}
      </div>}
    </section>
    <section className={panelClass+' space-y-3'}>
      <h2 className="font-semibold">Latency and resources</h2>
      <p className="text-xs text-slate-400">Settled latency includes work finishing after the response. Lifetime and sampled RSS are different measurements.</p>
      <MetricsTable rows={report.strategies} field="costs" />
    </section>
    <section className={panelClass+' space-y-3'}>
      <h2 className="font-semibold">Verification and policy outcomes</h2>
      <MetricsTable rows={report.strategies} field="outcomes" />
    </section>
    {report.strategies.some(row => Object.values(row.queries).some(value => value != null)) &&
      <section className={panelClass+' space-y-3'}>
        <h2 className="font-semibold">Per-query changes · nDCG@10</h2>
        <div className="flex flex-wrap gap-3 text-sm">
          <label>Baseline <select className={fieldClass} value={baseline} onChange={e => setBaseline(e.target.value)}>
            {report.strategies.map(row => <option key={row.name}>{row.name}</option>)}
          </select></label>
          <label>Compare <select className={fieldClass} value={challenger} onChange={e => setChallenger(e.target.value)}>
            {report.strategies.map(row => <option key={row.name}>{row.name}</option>)}
          </select></label>
        </div>
        <p className="text-sm text-slate-300">{deltas.filter(r => r.delta > 1e-10).length} improved · {deltas.filter(r => r.delta < -1e-10).length} regressed · {deltas.filter(r => Math.abs(r.delta) <= 1e-10).length} tied. Only paired defined metrics.</p>
        <div className="max-h-64 overflow-auto"><table className="w-full text-left text-sm">
          <thead><tr><th>Query</th><th>Baseline</th><th>Compare</th><th>Δ</th></tr></thead>
          <tbody>{deltas.map(row => <tr key={row.query} className="border-t border-[var(--border)]">
            <td className="py-1">{row.query}</td><td>{metric(row.prior)}</td><td>{metric(row.value)}</td>
            <td className={row.delta > 1e-10 ? 'text-emerald-300' :
              row.delta < -1e-10 ? 'text-rose-300' : 'text-slate-400'}>{metric(row.delta)}</td>
          </tr>)}</tbody>
        </table></div>
      </section>}
    {trace && <section className={panelClass+' space-y-3'}>
      <h2 className="font-semibold">Saved retrieval traces</h2>
      <label className="text-sm">Trace sample{' '}
        <select className={fieldClass} value={traceIndex} onChange={e => setTraceIndex(e.target.value)}>
          {report.traces.map((item, i) => <option key={i} value={i}>{item.strategy} · {item.query_id}</option>)}
        </select>
      </label>
      <TracePanel key={traceIndex} {...trace} />
    </section>}
  </>
}

export default function EvaluationLab() {
  const [catalog, setCatalog] = useState<Experiment[] | null>(null)
  const [skipped, setSkipped] = useState(0)
  const [state, setState] = useState<{ id: string; report?: Report; error?: string }>()
  const [historyState, setHistoryState] = useState<{ id: string; report?: Report; error?: string }>()
  const [benchmark, setBenchmark] = useState('')
  const [id, setId] = useState('')
  const [historicalId, setHistoricalId] = useState('')
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    getCatalog(controller.signal).then(data => {
      setCatalog(data.experiments); setSkipped(data.unavailable); setId(data.experiments[0]?.id ?? '')
    }).catch(err => { if (!controller.signal.aborted) setError(errorText(err)) })
    return () => controller.abort()
  }, [])
  useEffect(() => {
    if (!id) return
    const controller = new AbortController()
    getReport(id, controller.signal).then(report => setState({ id, report }))
      .catch(err => { if (!controller.signal.aborted) setState({ id, error: errorText(err) }) })
    return () => controller.abort()
  }, [id])
  useEffect(() => {
    if (!historicalId || historicalId === id) return
    const controller = new AbortController()
    getReport(historicalId, controller.signal).then(report => setHistoryState({ id: historicalId, report }))
      .catch(err => { if (!controller.signal.aborted) setHistoryState({ id: historicalId, error: errorText(err) }) })
    return () => controller.abort()
  }, [historicalId, id])
  const report = state?.id === id ? state.report : undefined
  const historical = historyState?.id === historicalId && historicalId !== id ? historyState.report : undefined
  const compatible = report && historical && report.protocol === historical.protocol &&
    report.benchmark === historical.benchmark && report.split === historical.split &&
    report.cohort_sha256 != null && report.cohort_sha256 === historical.cohort_sha256
  const filtered = catalog?.filter(entry => !benchmark || entry.benchmark === benchmark) ?? []
  return <div className="mx-auto max-w-6xl space-y-5">
    <header>
      <p className="flex items-center gap-2 text-xs font-medium text-blue-300"><FlaskConical size={15} /> Research workspace</p>
      <h1 className="mt-2 text-2xl font-semibold text-white sm:text-3xl">Evaluation Lab</h1>
      <p className="mt-1 text-sm text-slate-400">Compare saved experiments, inspect retrieval decisions and export results.</p>
    </header>
    {error && <p role="alert" className="text-sm text-red-300">{error}</p>}
    {!catalog && !error && <p role="status">Loading experiments…</p>}
    {catalog?.length === 0 && <p className={panelClass}>No published summaries. Prepare the saved artifacts on the backend to populate the Lab.</p>}
    {skipped > 0 && <p className="text-amber-300">{skipped} invalid or unavailable summaries were excluded.</p>}
    {catalog && catalog.length > 0 && <div className={panelClass+' grid gap-3 sm:grid-cols-3'}>
      <label className="grid gap-1 text-sm">Benchmark<select className={fieldClass} value={benchmark} onChange={e => {
        const value = e.target.value; setBenchmark(value); setId(catalog.find(item => !value || item.benchmark === value)?.id ?? '')
        setHistoricalId('')
      }}><option value="">All benchmarks</option>{[...new Set(catalog.map(x => x.benchmark))]
        .map(value => <option key={value}>{value}</option>)}</select></label>
      <label className="grid gap-1 text-sm">Experiment<select className={fieldClass} value={id} onChange={e => setId(e.target.value)}>
        {filtered.map(entry => <option key={entry.id} value={entry.id}>{entry.id}</option>)}
      </select></label>
      <label className="grid gap-1 text-sm">Historical comparison<select className={fieldClass} value={historicalId}
        onChange={e => setHistoricalId(e.target.value)}><option value="">None</option>
        {catalog.filter(entry => entry.id !== id).map(entry => <option key={entry.id}>{entry.id}</option>)}
      </select></label>
    </div>}
    {id && state?.id !== id && <p role="status">Loading report…</p>}
    {state?.id === id && state?.error && <p role="alert" className="text-red-300">{state.error}</p>}
    {report && <>
      <section className={panelClass+' space-y-3'}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="font-semibold">{report.id} <span className="ml-2 text-sm font-normal text-amber-300">{report.classification}</span></h2>
          <a className={buttonClass+' inline-flex items-center gap-2'} href={api.getUri({
            url: '/evaluation/experiments/'+encodeURIComponent(report.id), params: { download: true },
          })}><Download size={16} /> Export JSON</a>
        </div>
        <p className="text-sm text-slate-300">{report.benchmark} · {report.split} · {report.queries} selected queries · {report.protocol}</p>
        <details className="text-sm"><summary className="cursor-pointer text-blue-300">Experiment provenance</summary>
          <dl className="mt-2 grid gap-2 text-xs sm:grid-cols-2">
            {Object.entries({ ...report.models, revision: report.revision, cpu_threads: report.cpu_threads,
              benchmark_sha256: report.benchmark_sha256, corpus_sha256: report.corpus_sha256,
              cohort_sha256: report.cohort_sha256 }).map(([name, value]) =>
              <div key={name}><dt className="text-slate-400">{name.replaceAll('_', ' ')}</dt><dd className="break-all">{value ?? 'Unavailable'}</dd></div>)}
          </dl>
        </details>
      </section>
      {historicalId && historicalId !== id && !historical && historyState?.id !== historicalId && <p role="status">Loading historical report…</p>}
      {historicalId && historyState?.id === historicalId && historyState.error && <p role="alert" className="text-red-300">{historyState.error}</p>}
      {historical && <section className={panelClass+' space-y-3'}>
        <h2 className="font-semibold">Historical run · {historical.id}</h2>
        <p className="text-sm text-amber-300">{compatible
          ? 'The cohort and scoring protocol match. Treat runtime as environment-specific.'
          : 'Different cohort, benchmark, split or scoring protocol. Cross-run metric deltas are unavailable.'}</p>
        <p className="text-sm">{historical.benchmark} · {historical.classification} · {historical.split} · {historical.queries} queries</p>
        <div className="overflow-x-auto"><table className="w-full text-left text-sm">
          <thead><tr><th>Strategy</th><th>Recorded nDCG@10</th><th>Recorded response p95 (ms)</th></tr></thead>
          <tbody>{historical.strategies.map(row => <tr key={row.name} className="border-t border-[var(--border)]">
            <td className="py-2">{row.name}</td><td>{metric(row.quality['ndcg@10'])}</td>
            <td>{metric(row.costs.response_p95_ms)}</td>
          </tr>)}</tbody>
        </table></div>
      </section>}
      <Details key={report.id} report={report} />
    </>}
  </div>
}
