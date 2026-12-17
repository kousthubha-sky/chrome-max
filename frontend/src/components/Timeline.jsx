import { KIND_LABELS, RULE_LABELS, alertsByEvent, formatTime, metaDetails, windowAround } from '../lib.js'

export default function Timeline({
  employee,
  status,
  error,
  events,
  alert,
  alerts = [],
  brokenEventId,
  showFull,
  onToggleFull,
  openEmailId,
  onOpenEmail,
}) {
  if (!employee) return <p className="empty">Select an alert, or pick an employee, to see what they did.</p>
  if (status === 'loading') return <p className="empty">Loading timeline...</p>
  if (status === 'error') return <p className="error" role="alert">{error}</p>
  if (events.length === 0) return <p className="empty">No events recorded for {employee.name}.</p>

  const visible = alert && !showFull ? windowAround(events, alert.event_id) : events
  const canToggle = alert && (showFull || visible.length < events.length)
  const firedOn = alertsByEvent(alerts)

  return (
    <>
      <div className="timeline-head">
        <p className="muted">
          {employee.name} - {employee.role} - clearance {employee.clearance}. Showing {visible.length} of{' '}
          {events.length} events.
        </p>
        {canToggle && (
          <button type="button" className="btn btn-small" onClick={onToggleFull}>
            {showFull ? 'Show around the alert' : 'Show full timeline'}
          </button>
        )}
      </div>

      <ol className="events">
        {visible.map((event, index) => {
          const flagged = alert?.event_id === event.id
          const tampered = event.id === brokenEventId
          const rules = firedOn.get(event.id) ?? []
          return (
            <li
              key={event.id}
              className="event"
              data-flagged={flagged || undefined}
              data-tampered={tampered || undefined}
              style={{ '--i': Math.min(index, 10) }}
              title={event.hash ? `hash ${event.hash.slice(0, 12)}` : undefined}
            >
              <time className="event-time" dateTime={event.ts}>
                {formatTime(event.ts)}
              </time>
              <span className="kind" data-kind={event.kind}>
                {KIND_LABELS[event.kind] ?? event.kind}
              </span>
              <span className="event-body">
                <code className="target">{event.target}</code>
                {event.kind === 'email_received' && (
                  <button
                    type="button"
                    className="link-button"
                    aria-pressed={openEmailId === event.id}
                    onClick={() => onOpenEmail(openEmailId === event.id ? null : event.id)}
                  >
                    {openEmailId === event.id ? 'Hide email' : 'Open email'}
                  </button>
                )}
                {metaDetails(event).map(([label, value]) => (
                  <span className="chip" key={label}>
                    {label} {value}
                  </span>
                ))}
              </span>
              <span className="event-flags">
                {rules.map((fired) => (
                  <span className="flag" data-tone={flagged ? 'alert' : 'quiet'} key={fired.rule}>
                    {RULE_LABELS[fired.rule] ?? fired.rule}
                  </span>
                ))}
                {tampered && <span className="flag" data-tone="bad">Tampered</span>}
              </span>
            </li>
          )
        })}
      </ol>
    </>
  )
}
