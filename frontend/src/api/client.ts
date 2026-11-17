const API_BASE = import.meta.env.VITE_API_BASE ?? 'http://localhost:8000'

export interface EvalSnapshot {
  id: number
  batch_id: number | null
  batch_name?: string | null
  batch_kind?: string | null
  trigger: string
  total_chunks: number
  ivfflat_lists: number
  ivfflat_probes: number
  mrr_at_10_ann: number
  mrr_at_10_exact: number
  hit_at_10_ann: number
  hit_at_10_exact: number
  ann_recall_at_10: number
  ann_recall_gold: number
  ann_recall_fresh: number
  stale_conflict_count: number
  stale_wins_count: number
  created_at: string
}

export interface Alert {
  id: number
  snapshot_id: number | null
  type: string
  severity: 'info' | 'warning' | 'critical'
  message: string
  details: Record<string, unknown>
  resolved_at: string | null
  created_at: string
}

export interface Displacement {
  id: number
  snapshot_id: number
  query_id: string
  query_text?: string | null
  gold_doc_id: string
  gold_chunk_id: string | null
  gold_chunk_content?: string | null
  top_culprit_content?: string | null
  old_ann_rank: number | null
  new_ann_rank: number | null
  old_exact_rank: number | null
  new_exact_rank: number | null
  cause: 'content' | 'index' | 'both' | 'stale_version'
  culprit_batch_id: number | null
  culprit_chunk_ids: string[]
  created_at: string
}

export interface Batch {
  id: number
  name: string
  kind: string
  chunk_count: number
  params: Record<string, unknown>
  created_at: string
}

export interface IndexState {
  id: number
  index_name: string
  lists: number
  built_on_rows: number
  built_after_batch: number | null
  action: string
  built_at: string
}

export interface Job {
  id: string
  type: string
  status: 'queued' | 'running' | 'succeeded' | 'failed'
  params: Record<string, unknown>
  result: Record<string, unknown> | null
  error: string | null
  created_at: string
  finished_at: string | null
}

export interface DashboardState {
  latest_snapshot: EvalSnapshot | null
  snapshots: EvalSnapshot[]
  index_state: IndexState | null
  index_status: 'healthy' | 'degraded'
  alerts: Alert[]
  displacements: Displacement[]
  batches: Batch[]
  calibration: Record<string, { key: string; value: number; details: Record<string, unknown> }>
  current_job: Job | null
}

export interface UmapPoint {
  chunk_id: string
  x: number
  y: number
  batch_id: number
  batch_kind: string
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })
  if (!res.ok) {
    const body = await res.text()
    throw new Error(`${res.status} ${res.statusText}: ${body}`)
  }
  return res.json() as Promise<T>
}

export const api = {
  dashboardState: () => request<DashboardState>('/dashboard/state'),
  umapPoints: (sample = 5000) => request<UmapPoint[]>(`/umap?sample=${sample}`),
  getJob: (jobId: string) => request<Job>(`/jobs/${jobId}`),
  ingestBaseline: () => request<{ job_id: string }>('/ingest/baseline', { method: 'POST' }),
  ingestChaos: (type: string) =>
    request<{ job_id: string }>('/ingest/chaos', {
      method: 'POST',
      body: JSON.stringify({ type }),
    }),
  reindex: (mode: 'reindex' | 'rebuild') =>
    request<{ job_id: string }>('/index/reindex', {
      method: 'POST',
      body: JSON.stringify({ mode }),
    }),
}
