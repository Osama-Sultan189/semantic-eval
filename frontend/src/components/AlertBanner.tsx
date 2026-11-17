import type { Alert } from '../api/client'

const SEVERITY_STYLES: Record<Alert['severity'], string> = {
  info: 'bg-blue-950 border-blue-800 text-blue-200',
  warning: 'bg-amber-950 border-amber-800 text-amber-200',
  critical: 'bg-red-950 border-red-800 text-red-200',
}

export default function AlertBanner({ alerts }: { alerts: Alert[] }) {
  if (alerts.length === 0) return null
  return (
    <div className="space-y-2">
      {alerts.map((alert) => (
        <div
          key={alert.id}
          className={`rounded border px-4 py-2 text-sm ${SEVERITY_STYLES[alert.severity]}`}
        >
          <span className="font-semibold uppercase mr-2">{alert.severity}</span>
          {alert.message}
        </div>
      ))}
    </div>
  )
}
