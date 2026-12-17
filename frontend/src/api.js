// The only file that talks to the backend or reads mock data. Shapes follow backend/models.py.
import mockAlerts from './mock/alerts.json'
import mockEmails from './mock/emails.json'
import mockEmployees from './mock/employees.json'
import mockTimelines from './mock/timelines.json'

export const API_URL = 'http://localhost:8000'

// Set VITE_USE_MOCK=true in frontend/.env.development.local to run without the backend.
export const USE_MOCK = import.meta.env.VITE_USE_MOCK === 'true'

const pause = (ms = 220) => new Promise((resolve) => setTimeout(resolve, ms))

async function call(path, options) {
  let response
  try {
    response = await fetch(`${API_URL}${path}`, options)
  } catch {
    throw new Error(`Cannot reach the API at ${API_URL} - is the backend running?`)
  }
  if (!response.ok) throw new Error(`${options?.method ?? 'GET'} ${path} failed (HTTP ${response.status})`)
  return response.json()
}

export async function getEmployees() {
  if (!USE_MOCK) return call('/employees')
  await pause()
  return mockEmployees
}

export async function getAlerts() {
  if (!USE_MOCK) return call('/alerts')
  await pause()
  return mockAlerts
}

export async function getTimeline(employeeId) {
  if (!USE_MOCK) return call(`/employees/${encodeURIComponent(employeeId)}/timeline`)
  await pause()
  return mockTimelines[employeeId] ?? []
}

export async function getEmail(eventId) {
  if (!USE_MOCK) return call(`/emails/${encodeURIComponent(eventId)}`)
  await pause()
  const email = mockEmails[String(eventId)]
  if (!email) throw new Error(`GET /emails/${eventId} failed (HTTP 404)`)
  return email
}

export async function runScan() {
  if (!USE_MOCK) return call('/scan', { method: 'POST' })
  await pause(500)
  return { alerts_created: mockAlerts.length }
}

export async function identifyFile(file) {
  if (!USE_MOCK) {
    const body = new FormData()
    body.append('file', file) // the field must be named "file"
    return call('/fingerprint/identify', { method: 'POST', body })
  }
  await pause(600)
  return file.name.toLowerCase().includes('unmarked')
    ? { employee_id: null, confidence: 0 }
    : { employee_id: 'ryan', confidence: 0.97 }
}

export async function verifyEvidence() {
  if (!USE_MOCK) return call('/evidence/verify')
  await pause(400)
  const events = Object.values(mockTimelines).flat().length
  // Open the page with ?tampered=1 to see the broken state.
  if (new URLSearchParams(window.location.search).has('tampered')) {
    const usbCopy = mockTimelines.jim.find((event) => event.kind === 'usb_copy')
    return { ok: false, first_broken_event_id: usbCopy.id, events }
  }
  return { ok: true, first_broken_event_id: null, events }
}
