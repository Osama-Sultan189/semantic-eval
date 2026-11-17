import type { EvalSnapshot } from '../api/client'

function Kpi({ label, value, delta }: { label: string; value: string; delta?: string }) {
  return (
    <div className="rounded border border-slate-800 bg-slate-900 p-4">
      <div className="text-xs uppercase text-slate-500">{label}</div>
      <div className="text-2xl font-semibold">{value}</div>
      {delta && <div className="text-xs text-slate-400">{delta}</div>}
    </div>
  )
}

export default function KpiStrip({
  latest,
  previous,
  indexStatus,
}: {
  latest: EvalSnapshot | null
  previous: EvalSnapshot | null
  indexStatus: 'healthy' | 'degraded'
}) {
  if (!latest) return null
  const mrrDelta = previous ? latest.mrr_at_10_ann - previous.mrr_at_10_ann : null

  return (
    <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
      <Kpi
        label="ANN MRR@10"
        value={latest.mrr_at_10_ann.toFixed(3)}
        delta={
          mrrDelta !== null
            ? `${mrrDelta >= 0 ? '+' : ''}${mrrDelta.toFixed(3)} vs prev`
            : undefined
        }
      />
      <Kpi label="Exact MRR@10" value={latest.mrr_at_10_exact.toFixed(3)} />
      <Kpi label="ANN Recall@10" value={latest.ann_recall_at_10.toFixed(3)} />
      <Kpi label="Stale Conflicts" value={String(latest.stale_conflict_count)} />
      <div
        className={`rounded border p-4 flex flex-col justify-center ${
          indexStatus === 'healthy'
            ? 'border-emerald-800 bg-emerald-950 text-emerald-200'
            : 'border-red-800 bg-red-950 text-red-200'
        }`}
      >
        <div className="text-xs uppercase opacity-70">Index Status</div>
        <div className="text-lg font-semibold">
          {indexStatus === 'healthy' ? 'Healthy' : 'Degraded - rebuild required'}
        </div>
      </div>
    </div>
  )
}
