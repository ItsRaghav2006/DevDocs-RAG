import { useState } from 'react'
import type { Verified } from '../../services/research'
import { errorText, metric } from '../../services/research'

function decodeExecution(raw: unknown, answer: string): string[] {
  if (typeof raw !== 'object' || raw == null || !('answer' in raw) || !('executions' in raw)
      || !Array.isArray(raw.executions) || raw.executions.length > 8 ||
      typeof raw.answer !== 'object' || raw.answer == null || !('answer' in raw.answer)
      || raw.answer.answer !== answer) throw new Error('This report does not match the displayed answer.')
  const lines = raw.executions.flatMap(item => {
    if (!item || !Array.isArray(item.blocks) || item.blocks.length > 4) return []
    return item.blocks.flatMap((block: { block?: unknown; status?: unknown; reason?: unknown }) =>
      block && Number.isInteger(block.block) && typeof block.status === 'string' &&
        /^[a-z_]+$/.test(block.status) && typeof block.reason === 'string' &&
        /^[A-Za-z0-9_]{1,100}$/.test(block.reason)
        ? ['Block '+block.block+' · '+block.status+' · '+block.reason.replaceAll('_', ' ')] : [])
  })
  return lines.length ? lines : ['No execution outcomes in the imported report.']
}

export default function VerificationPanel({ result }: { result: Verified }) {
  const [execution, setExecution] = useState<string[] | null>(null)
  const [fileError, setFileError] = useState('')
  return <details className="rounded-lg border border-[var(--border)] p-3 text-sm">
    <summary className="cursor-pointer font-medium text-blue-300">Verification · {result.decision}</summary>
    <p className="mt-2 text-xs text-slate-400">Static claim checks and evidence correspondence.</p>
    <ul className="mt-2 space-y-1">{result.reasons.map(reason =>
      <li key={reason} className="break-words">{reason.replaceAll('_', ' ')}</li>)}</ul>
    {result.unresolved_claims.length > 0 && <details className="mt-2">
      <summary className="cursor-pointer">Unresolved claims</summary>
      <ul className="list-disc pl-5">{result.unresolved_claims.map((item, i) => <li key={i}>{item}</li>)}</ul>
    </details>}
    {result.verification?.claims.map(item => <div key={item.claim.claim_id} className="mt-2 border-t border-[var(--border)] pt-2">
      <p className="break-words">{item.claim.text}</p>
      <p className="text-xs text-blue-300">{item.status.replaceAll('_', ' ')} · {item.reasons.map(r => r.replaceAll('_', ' ')).join(' · ')}</p>
    </div>)}
    {!result.verification?.claims.length && <p className="mt-2 text-xs text-slate-400">No claim report was returned.</p>}
    {result.corrections.length > 0 && <div className="mt-3">
      <h3 className="font-medium">Correction history</h3>{result.corrections.map(attempt =>
        <p key={attempt.number}>Attempt {attempt.number} · {attempt.accepted ? 'Accepted' : 'Rejected'} · {metric(attempt.wall_ms)} ms · {attempt.reason.replaceAll('_', ' ')}</p>)}
    </div>}
    <div className="mt-3 border-t border-[var(--border)] pt-2">
      <p className="text-xs text-slate-400">Offline execution report · {execution ? 'local file imported' : 'unavailable'}</p>
      <label className="mt-2 grid gap-1 text-xs">Load report for this exact answer
        <input type="file" accept=".json,application/json" className="max-w-full text-xs" onChange={async e => {
          const file = e.currentTarget.files?.[0]; setExecution(null); setFileError('')
          if (!file) return
          try {
            if (file.size > 2*1024*1024) throw new Error('Report exceeds 2 MiB.')
            setExecution(decodeExecution(JSON.parse(await file.text()), result.answer))
          } catch (err) { setFileError(errorText(err)) }
        }} />
      </label>
      {fileError && <p role="alert" className="text-red-300">{fileError}</p>}
      {execution?.map((line, i) => <p key={i}>{line}</p>)}
    </div>
  </details>
}
