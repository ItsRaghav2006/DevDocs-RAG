import { metric } from '../../services/research'
import type { Stage, Trace } from '../../services/research'

export default function TracePanel({ stages, decisions, resources }: {
  stages: Stage[]; decisions?: Trace['decisions']; resources?: Trace['resources']
}) {
  return <div className="space-y-3 text-sm">
    {decisions && decisions.length > 0 && <div>
      <h3 className="font-medium text-white">Routing, recovery and reranking decisions</h3>
      <ul className="mt-1 space-y-1 text-slate-300">{decisions.map(([action, reason], i) =>
        <li key={i} className="break-words">{action.replaceAll('_', ' ')} · {reason.replaceAll('_', ' ')}</li>)}
      </ul>
    </div>}
    {resources && Object.keys(resources).length > 0 && <dl
      className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
      {Object.entries(resources).map(([key, value]) => <div key={key}>
        <dt className="break-words text-slate-400">{key.replaceAll('_', ' ')}</dt>
        <dd>{metric(value)}</dd>
      </div>)}
    </dl>}
    {stages.map((stage, i) => <details key={stage.name+'-'+i} className="border-t border-[var(--border)] pt-2">
      <summary className="cursor-pointer text-blue-300">{stage.name.replaceAll('_', ' ')} · {stage.count ?? stage.candidate_count} candidates · {metric(stage.latency_ms)} ms</summary>
      <div className="overflow-auto"><table className="mt-2 w-full text-left text-xs">
        <thead className="text-slate-400"><tr><th>Rank</th><th>Candidate hash</th><th>Score</th><th>Rank change</th><th>RRF contributions</th></tr></thead>
        <tbody>{stage.candidates.map(hit => <tr key={hit.rank+'-'+(hit.id ?? hit.chunk_id)}>
          <td className="py-1">{hit.rank}</td>
          <td className="px-2 font-mono" title={hit.id ?? hit.chunk_id}>{(hit.id ?? hit.chunk_id)?.slice(0, 12)}</td>
          <td>{metric(hit.score)}</td><td>{metric(hit.rank_change)}</td>
          <td className="px-2">{Object.entries(hit.contributions ?? hit.rrf_contributions ?? {})
            .map(([key, value]) => key+' '+metric(value)).join(' · ') || '—'}</td>
        </tr>)}</tbody>
      </table></div>
    </details>)}
  </div>
}
