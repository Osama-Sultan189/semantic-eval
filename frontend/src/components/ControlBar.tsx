import { useMutation, useQueryClient } from '@tanstack/react-query'
import type { Job } from '../api/client'
import { api } from '../api/client'

export default function ControlBar({ currentJob }: { currentJob: Job | null }) {
  const queryClient = useQueryClient()
  const busy = currentJob?.status === 'running'

  const invalidate = () => queryClient.invalidateQueries({ queryKey: ['dashboard-state'] })

  const baseline = useMutation({ mutationFn: api.ingestBaseline, onSuccess: invalidate })
  const distractor = useMutation({
    mutationFn: () => api.ingestChaos('distractor'),
    onSuccess: invalidate,
  })
  const stale = useMutation({ mutationFn: () => api.ingestChaos('stale'), onSuccess: invalidate })
  const shift = useMutation({ mutationFn: () => api.ingestChaos('shift'), onSuccess: invalidate })
  const rebuild = useMutation({ mutationFn: () => api.reindex('rebuild'), onSuccess: invalidate })

  const buttonClass =
    'rounded px-3 py-2 text-sm font-medium bg-slate-800 hover:bg-slate-700 ' +
    'disabled:opacity-40 disabled:cursor-not-allowed'

  return (
    <div className="rounded border border-slate-800 bg-slate-900 p-4 flex flex-wrap items-center gap-3">
      <button className={buttonClass} disabled={busy} onClick={() => baseline.mutate()}>
        Load Baseline
      </button>
      <button className={buttonClass} disabled={busy} onClick={() => distractor.mutate()}>
        Inject Distractors
      </button>
      <button className={buttonClass} disabled={busy} onClick={() => stale.mutate()}>
        Inject Stale Versions
      </button>
      <button className={buttonClass} disabled={busy} onClick={() => shift.mutate()}>
        Inject Distribution Shift
      </button>
      <button className={buttonClass} disabled={busy} onClick={() => rebuild.mutate()}>
        Rebuild IVFFlat Index
      </button>
      {currentJob && (
        <span className="text-xs text-slate-400 ml-auto">
          job {currentJob.type}: {currentJob.status}
        </span>
      )}
    </div>
  )
}
