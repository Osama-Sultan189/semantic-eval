import { Fragment, useState } from 'react'
import type { Batch, Displacement } from '../api/client'

const CAUSE_STYLES: Record<Displacement['cause'], string> = {
  content: 'bg-orange-950 text-orange-300 border-orange-800',
  index: 'bg-sky-950 text-sky-300 border-sky-800',
  both: 'bg-purple-950 text-purple-300 border-purple-800',
  stale_version: 'bg-yellow-950 text-yellow-300 border-yellow-800',
}

export default function AttributionTable({
  displacements,
  batches,
}: {
  displacements: Displacement[]
  batches: Batch[]
}) {
  const [causeFilter, setCauseFilter] = useState('all')
  const [batchFilter, setBatchFilter] = useState('all')
  const [expanded, setExpanded] = useState<number | null>(null)

  const batchById = new Map(batches.map((b) => [b.id, b]))

  const filtered = displacements.filter((d) => {
    if (causeFilter !== 'all' && d.cause !== causeFilter) return false
    if (batchFilter !== 'all' && String(d.culprit_batch_id) !== batchFilter) return false
    return true
  })

  return (
    <div className="rounded border border-slate-800 bg-slate-900 p-4">
      <div className="flex items-center justify-between mb-2">
        <h2 className="text-sm font-semibold text-slate-300">Batch Attribution</h2>
        <div className="flex gap-2 text-xs">
          <select
            value={causeFilter}
            onChange={(e) => setCauseFilter(e.target.value)}
            className="bg-slate-800 rounded px-2 py-1"
          >
            <option value="all">All causes</option>
            <option value="content">content</option>
            <option value="index">index</option>
            <option value="both">both</option>
            <option value="stale_version">stale_version</option>
          </select>
          <select
            value={batchFilter}
            onChange={(e) => setBatchFilter(e.target.value)}
            className="bg-slate-800 rounded px-2 py-1"
          >
            <option value="all">All batches</option>
            {batches.map((b) => (
              <option key={b.id} value={String(b.id)}>
                {b.name}
              </option>
            ))}
          </select>
        </div>
      </div>
      <div className="max-h-96 overflow-y-auto">
        <table className="w-full text-xs">
          <thead className="text-slate-500 sticky top-0 bg-slate-900">
            <tr>
              <th className="text-left py-1">Query</th>
              <th className="text-left py-1">Cause</th>
              <th className="text-left py-1">Rank</th>
              <th className="text-left py-1">Culprit batch</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((d) => (
              <Fragment key={d.id}>
                <tr
                  className="border-t border-slate-800 cursor-pointer hover:bg-slate-800/50"
                  onClick={() => setExpanded(expanded === d.id ? null : d.id)}
                >
                  <td className="py-1 pr-2 truncate max-w-xs">{d.query_text ?? d.query_id}</td>
                  <td className="py-1">
                    <span className={`rounded border px-1.5 py-0.5 ${CAUSE_STYLES[d.cause]}`}>
                      {d.cause}
                    </span>
                  </td>
                  <td className="py-1">
                    {d.old_ann_rank ?? '-'} &rarr; {d.new_ann_rank ?? '>10'}
                  </td>
                  <td className="py-1">
                    {d.culprit_batch_id
                      ? batchById.get(d.culprit_batch_id)?.name ?? d.culprit_batch_id
                      : '-'}
                  </td>
                </tr>
                {expanded === d.id && (
                  <tr className="border-t border-slate-800 bg-slate-800/30">
                    <td colSpan={4} className="p-2">
                      <div className="grid grid-cols-2 gap-2 text-slate-300">
                        <div>
                          <div className="text-slate-500 mb-1">Expected (gold)</div>
                          <div className="rounded bg-slate-950 p-2">
                            {d.gold_chunk_content ?? 'not in top-10'}
                          </div>
                        </div>
                        <div>
                          <div className="text-slate-500 mb-1">Displacing chunk</div>
                          <div className="rounded bg-slate-950 p-2">
                            {d.top_culprit_content ?? 'n/a'}
                          </div>
                        </div>
                      </div>
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
        {filtered.length === 0 && (
          <div className="text-slate-500 text-center py-4">No displacements.</div>
        )}
      </div>
    </div>
  )
}
