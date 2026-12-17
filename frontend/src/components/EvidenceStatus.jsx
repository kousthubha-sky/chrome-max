export default function EvidenceStatus({ status, result, error }) {
  let content = null
  if (status === 'loading') {
    content = <span className="status">Verifying the chain...</span>
  } else if (status === 'error') {
    content = <span className="status" data-tone="bad">{error}</span>
  } else if (status === 'done' && result.ok) {
    content = (
      <span className="status" data-tone="ok">
        Evidence chain intact - {result.events} events verified
      </span>
    )
  } else if (status === 'done') {
    content = (
      <span className="status" data-tone="bad">
        Chain broken at event #{result.first_broken_event_id}
      </span>
    )
  }
  return <div aria-live="polite">{content}</div>
}
