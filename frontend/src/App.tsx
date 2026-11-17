import { useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { api } from './api/client'
import AlertBanner from './components/AlertBanner'
import AttributionTable from './components/AttributionTable'
import ControlBar from './components/ControlBar'
import EmbeddingMap from './components/EmbeddingMap'
import KpiStrip from './components/KpiStrip'
import RegressionTimeline from './components/RegressionTimeline'

const IDLE_POLL_MS = 15000
const BUSY_POLL_MS = 2500

export default function App() {
  const [refetchInterval, setRefetchInterval] = useState(IDLE_POLL_MS)

  const { data, isLoading, isError, error } = useQuery({
    queryKey: ['dashboard-state'],
    queryFn: api.dashboardState,
    refetchInterval,
  })

  const jobRunning = data?.current_job?.status === 'running'
  useEffect(() => {
    setRefetchInterval(jobRunning ? BUSY_POLL_MS : IDLE_POLL_MS)
  }, [jobRunning])

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 p-6 space-y-6">
      <header>
        <h1 className="text-xl font-semibold">Vector Search Observability</h1>
        <p className="text-sm text-slate-500">Regression attribution for a pgvector-backed RAG index</p>
      </header>

      {isLoading && <div className="text-slate-400">Loading...</div>}
      {isError && (
        <div className="text-red-400">Failed to load dashboard state: {String(error)}</div>
      )}

      {data && (
        <>
          <AlertBanner alerts={data.alerts} />

          {data.snapshots.length === 0 ? (
            <div className="rounded border border-slate-800 bg-slate-900 p-8 text-center text-slate-400">
              Load the baseline to begin.
            </div>
          ) : (
            <>
              <KpiStrip
                latest={data.latest_snapshot}
                previous={data.snapshots.length > 1 ? data.snapshots[data.snapshots.length - 2] : null}
                indexStatus={data.index_status}
              />
              <RegressionTimeline snapshots={data.snapshots} />
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <AttributionTable displacements={data.displacements} batches={data.batches} />
                <EmbeddingMap />
              </div>
            </>
          )}

          <ControlBar currentJob={data.current_job} />
        </>
      )}
    </div>
  )
}
