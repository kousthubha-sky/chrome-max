import { RULE_LABELS, scoreTier } from '../lib.js'

export default function AlertList({ alerts, employeesById, selectedId, onSelect }) {
  if (alerts.length === 0) return <p className="empty">No alerts yet. Click Run scan.</p>

  return (
    <ul className="alert-list">
      {alerts.map((alert) => (
        <li key={alert.id}>
          <button
            type="button"
            className="alert-row"
            aria-pressed={alert.id === selectedId}
            onClick={() => onSelect(alert)}
          >
            <span className="badge" data-tier={scoreTier(alert.score)}>
              {alert.score}
            </span>
            <span className="alert-main">
              <span className="alert-title">
                {RULE_LABELS[alert.rule] ?? alert.rule}
                <span className="alert-who"> - {employeesById[alert.employee_id]?.name ?? alert.employee_id}</span>
              </span>
              <span className="alert-reason">{alert.reason}</span>
            </span>
          </button>
        </li>
      ))}
    </ul>
  )
}
