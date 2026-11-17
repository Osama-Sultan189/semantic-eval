import { CartesianGrid, Legend, Line, LineChart, ReferenceLine, Tooltip, XAxis, YAxis } from 'recharts'
import type { EvalSnapshot } from '../api/client'

const RECALL_THRESHOLD = 0.85

const KIND_COLORS: Record<string, string> = {
  distractor: '#f97316',
  stale: '#eab308',
  shift: '#ef4444',
  clean: '#22c55e',
}

export default function RegressionTimeline({ snapshots }: { snapshots: EvalSnapshot[] }) {
  const data = snapshots.map((s) => ({
    label: s.batch_name ?? `${s.trigger}#${s.id}`,
    mrr_ann: s.mrr_at_10_ann,
    mrr_exact: s.mrr_at_10_exact,
    recall: s.ann_recall_at_10,
  }))

  return (
    <div className="rounded border border-slate-800 bg-slate-900 p-4 overflow-x-auto">
      <h2 className="text-sm font-semibold text-slate-300 mb-2">Regression Timeline</h2>
      <LineChart
        width={Math.max(800, data.length * 90)}
        height={280}
        data={data}
        margin={{ top: 8, right: 16, bottom: 8, left: 0 }}
      >
        <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
        <XAxis dataKey="label" stroke="#64748b" tick={{ fontSize: 11 }} />
        <YAxis domain={[0, 1]} stroke="#64748b" />
        <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid #1e293b' }} />
        <Legend />
        <ReferenceLine
          y={RECALL_THRESHOLD}
          stroke="#f59e0b"
          strokeDasharray="4 4"
          label={{ value: 'recall threshold', fill: '#f59e0b', fontSize: 10 }}
        />
        {snapshots.map((s) =>
          s.batch_kind && s.batch_kind !== 'baseline' ? (
            <ReferenceLine
              key={`batch-${s.id}`}
              x={s.batch_name ?? `${s.trigger}#${s.id}`}
              stroke={KIND_COLORS[s.batch_kind] ?? '#94a3b8'}
              strokeDasharray="2 2"
            />
          ) : null,
        )}
        {snapshots.map((s) =>
          s.trigger === 'reindex' ? (
            <ReferenceLine
              key={`reindex-${s.id}`}
              x={s.batch_name ?? `${s.trigger}#${s.id}`}
              stroke="#38bdf8"
              strokeDasharray="1 1"
              label={{ value: 'reindex', fill: '#38bdf8', fontSize: 10 }}
            />
          ) : null,
        )}
        <Line type="monotone" dataKey="mrr_ann" name="ANN MRR@10" stroke="#38bdf8" strokeWidth={2} dot={false} />
        <Line
          type="monotone"
          dataKey="mrr_exact"
          name="Exact MRR@10"
          stroke="#a78bfa"
          strokeWidth={2}
          dot={false}
        />
        <Line type="monotone" dataKey="recall" name="ANN Recall@10" stroke="#34d399" strokeWidth={2} dot={false} />
      </LineChart>
    </div>
  )
}
