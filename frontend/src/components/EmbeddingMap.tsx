import { useQuery } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { CartesianGrid, Legend, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api/client'

const KIND_COLORS: Record<string, string> = {
  baseline: '#38bdf8',
  distractor: '#f97316',
  stale: '#eab308',
  shift: '#ef4444',
  clean: '#22c55e',
}

export default function EmbeddingMap() {
  const { data, isLoading } = useQuery({
    queryKey: ['umap-points'],
    queryFn: () => api.umapPoints(5000),
  })
  const [hiddenKinds, setHiddenKinds] = useState<Set<string>>(new Set())

  const byKind = useMemo(() => {
    const groups = new Map<string, { x: number; y: number }[]>()
    for (const p of data ?? []) {
      if (!groups.has(p.batch_kind)) groups.set(p.batch_kind, [])
      groups.get(p.batch_kind)!.push({ x: p.x, y: p.y })
    }
    return groups
  }, [data])

  function toggleKind(kind: string) {
    setHiddenKinds((prev) => {
      const next = new Set(prev)
      if (next.has(kind)) next.delete(kind)
      else next.add(kind)
      return next
    })
  }

  return (
    <div className="rounded border border-slate-800 bg-slate-900 p-4">
      <h2 className="text-sm font-semibold text-slate-300 mb-2">Embedding Map (UMAP, visual only)</h2>
      {isLoading && <div className="text-slate-500 text-sm">Loading...</div>}
      {!isLoading && byKind.size === 0 && (
        <div className="text-slate-500 text-sm">No points yet.</div>
      )}
      {byKind.size > 0 && (
        <>
          <div className="flex gap-2 mb-2 text-xs flex-wrap">
            {[...byKind.keys()].map((kind) => (
              <button
                key={kind}
                onClick={() => toggleKind(kind)}
                className="rounded px-2 py-1 border"
                style={{
                  borderColor: KIND_COLORS[kind] ?? '#94a3b8',
                  color: hiddenKinds.has(kind) ? '#475569' : KIND_COLORS[kind] ?? '#94a3b8',
                }}
              >
                {kind}
              </button>
            ))}
          </div>
          <ScatterChart width={500} height={280} margin={{ top: 8, right: 16, bottom: 8, left: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
            <XAxis type="number" dataKey="x" stroke="#64748b" tick={{ fontSize: 11 }} />
            <YAxis type="number" dataKey="y" stroke="#64748b" tick={{ fontSize: 11 }} />
            <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid #1e293b' }} />
            <Legend />
            {[...byKind.entries()].map(([kind, points]) =>
              hiddenKinds.has(kind) ? null : (
                <Scatter key={kind} name={kind} data={points} fill={KIND_COLORS[kind] ?? '#94a3b8'} />
              ),
            )}
          </ScatterChart>
        </>
      )}
    </div>
  )
}
