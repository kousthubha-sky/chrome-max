import { useEffect, useRef } from 'react'

import { RULE_LABELS, flaggedFields, formatSize, parseList } from '../lib.js'

// Emails are untrusted content. Everything here is rendered as plain text, and links are shown
// but never made clickable, so opening a phishing email in the dashboard cannot be dangerous.
export default function EmailViewer({ eventId, status, email, error, alerts, tampered, onClose }) {
  const panel = useRef(null)
  const flagged = flaggedFields(alerts)
  const mark = (field) => flagged.has(field) || undefined

  // The panel sits below the timeline, so bring it into view when an email finishes loading.
  useEffect(() => {
    if (status !== 'ready') return
    const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    panel.current?.scrollIntoView({ block: 'start', behavior: calm ? 'auto' : 'smooth' })
  }, [eventId, status])

  return (
    <section ref={panel} className="panel email" aria-labelledby="email-title">
      <div className="panel-head">
        <h2 id="email-title">Received email</h2>
        <button type="button" className="btn btn-small" onClick={onClose}>
          Close
        </button>
      </div>

      {status === 'loading' && <p className="empty">Loading email...</p>}
      {status === 'error' && <p className="error" role="alert">{error}</p>}

      {status === 'ready' && (
        <>
          {tampered && (
            <p className="notice" role="alert">
              Evidence check failed here: this email no longer matches what was recorded.
            </p>
          )}
          <dl className="headers">
            <dt>From</dt>
            <dd data-flagged={mark('from')}>
              {email.sender_name} &lt;{email.sender_address}&gt;
            </dd>
            {email.reply_to && (
              <>
                <dt>Reply-To</dt>
                <dd data-flagged={mark('replyTo')}>{email.reply_to}</dd>
              </>
            )}
            <dt>To</dt>
            <dd>{email.recipient_address}</dd>
            <dt>Subject</dt>
            <dd>{email.subject}</dd>
          </dl>

          <p className="email-body" data-flagged={mark('body')}>
            {email.body}
          </p>

          <Links links={parseList(email.links)} flagged={mark('links')} />
          <Attachments attachments={parseList(email.attachments)} flagged={mark('attachments')} />

          {alerts.length > 0 && (
            <div className="why">
              <h3>Why it was flagged</h3>
              <ul>
                {alerts.map((alert) => (
                  <li key={alert.id}>
                    <strong>{RULE_LABELS[alert.rule] ?? alert.rule}</strong> <span className="muted">{alert.score}</span>
                    <span className="muted"> - {alert.reason}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}
    </section>
  )
}

function Links({ links, flagged }) {
  if (links.length === 0) return null
  return (
    <div className="email-part" data-flagged={flagged}>
      <h3>Links</h3>
      <ul>
        {links.map((link, index) => (
          <li key={index}>
            <span>{String(link?.text ?? '')}</span>
            <span className="muted"> goes to </span>
            <code>{String(link?.href ?? '')}</code>
          </li>
        ))}
      </ul>
    </div>
  )
}

function Attachments({ attachments, flagged }) {
  if (attachments.length === 0) return null
  return (
    <div className="email-part" data-flagged={flagged}>
      <h3>Attachments</h3>
      <ul>
        {attachments.map((item, index) => (
          <li key={index}>
            <code>{String(item?.name ?? item)}</code>
            {item?.size != null && <span className="muted"> {formatSize(Number(item.size))}</span>}
          </li>
        ))}
      </ul>
    </div>
  )
}
