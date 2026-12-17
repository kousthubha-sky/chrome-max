// Pure helpers. No React, no fetch, so they can be tested with `npm test`.

export const KIND_LABELS = {
  login: 'Login',
  file_open: 'File opened',
  download: 'Download',
  email: 'Email',
  usb_copy: 'USB copy',
  email_received: 'Email received',
}

export const RULE_LABELS = {
  after_hours_access: 'After-hours access',
  bulk_download: 'Bulk download',
  usb_after_download: 'USB after download',
  external_email: 'External email',
  display_name_spoof: 'Name spoofing',
  lookalike_domain: 'Lookalike domain',
  reply_to_mismatch: 'Reply-to mismatch',
  suspicious_link: 'Suspicious link',
  urgent_request: 'Urgent request',
  risky_attachment: 'Risky attachment',
}

// Alerts from these rules are about the content of a received email.
export const PHISHING_RULES = new Set([
  'display_name_spoof',
  'lookalike_domain',
  'reply_to_mismatch',
  'suspicious_link',
  'urgent_request',
  'risky_attachment',
])

// Which part of an email each phishing rule is about, so the viewer can highlight it.
const RULE_FIELD = {
  display_name_spoof: 'from',
  lookalike_domain: 'from',
  reply_to_mismatch: 'replyTo',
  suspicious_link: 'links',
  urgent_request: 'body',
  risky_attachment: 'attachments',
}

/** Highest score first, ties by id. Never trust the order the API sends. */
export function sortAlerts(alerts) {
  return [...alerts].sort((a, b) => b.score - a.score || a.id - b.id)
}

/** Event id -> the alerts that fired on it: highest score first, one per rule. */
export function alertsByEvent(alerts) {
  const byEvent = new Map()
  for (const alert of sortAlerts(alerts)) {
    const list = byEvent.get(alert.event_id) ?? []
    if (!list.some((other) => other.rule === alert.rule)) list.push(alert)
    byEvent.set(alert.event_id, list)
  }
  return byEvent
}

export function scoreTier(score) {
  if (score >= 80) return 'high'
  if (score >= 50) return 'medium'
  return 'low'
}

/** Event.meta arrives as a JSON string. Returns an object, or null if it is not one. */
export function parseMeta(meta) {
  try {
    const value = JSON.parse(meta)
    return value && typeof value === 'object' && !Array.isArray(value) ? value : null
  } catch {
    return null
  }
}

export function formatSize(bytes) {
  if (!Number.isFinite(bytes)) return ''
  if (bytes >= 1_000_000) return `${(bytes / 1_000_000).toFixed(1)} MB`
  if (bytes >= 1_000) return `${Math.round(bytes / 1_000)} KB`
  return `${bytes} B`
}

const TIME = new Intl.DateTimeFormat('en-GB', {
  timeZone: 'UTC',
  day: '2-digit',
  month: 'short',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
})

export function formatTime(ts) {
  const date = new Date(ts)
  return Number.isNaN(date.getTime()) ? String(ts) : `${TIME.format(date)} UTC`
}

/** [label, value] pairs for the interesting meta keys. Falls back to the raw string. */
export function metaDetails(event) {
  const meta = parseMeta(event.meta)
  if (!meta) return event.meta ? [['raw', event.meta]] : []
  const details = []
  const size = formatSize(Number(meta.size))
  if (meta.size != null && size) details.push(['size', size])
  if (meta.device) details.push(['device', String(meta.device)])
  if (meta.ip) details.push(['ip', String(meta.ip)])
  if (meta.domain) details.push(['domain', String(meta.domain)])
  return details
}

/** The events from `radius` before to `radius` after the event with this id. All events if it is not found. */
export function windowAround(events, eventId, radius = 5) {
  const index = events.findIndex((event) => event.id === eventId)
  if (index === -1) return events
  return events.slice(Math.max(0, index - radius), index + radius + 1)
}

export function formatConfidence(confidence) {
  return confidence >= 0.995 ? '99%+' : `${Math.round(confidence * 100)}%`
}

/** The set of email fields ('from', 'replyTo', 'links', 'body', 'attachments') that these alerts point at. */
export function flaggedFields(alerts) {
  return new Set(alerts.map((alert) => RULE_FIELD[alert.rule]).filter(Boolean))
}

/** Email.links and Email.attachments arrive as JSON strings. Returns a list, or [] if it is not one. */
export function parseList(text) {
  try {
    const value = JSON.parse(text)
    return Array.isArray(value) ? value : []
  } catch {
    return []
  }
}
