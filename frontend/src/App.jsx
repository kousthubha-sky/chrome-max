import { useCallback, useEffect, useMemo, useState } from 'react'

import { USE_MOCK, getAlerts, getEmail, getEmployees, getTimeline, runScan, verifyEvidence } from './api.js'
import AlertList from './components/AlertList.jsx'
import EmailViewer from './components/EmailViewer.jsx'
import EvidenceStatus from './components/EvidenceStatus.jsx'
import FingerprintDrop from './components/FingerprintDrop.jsx'
import Timeline from './components/Timeline.jsx'
import { PHISHING_RULES, sortAlerts } from './lib.js'

export default function App() {
  const [data, setData] = useState({ status: 'loading', employees: [], alerts: [], error: null })
  const [selectedAlertId, setSelectedAlertId] = useState(null)
  const [employeeId, setEmployeeId] = useState('')
  const [showFull, setShowFull] = useState(false)
  const [openEmailId, setOpenEmailId] = useState(null)
  const [emailData, setEmailData] = useState({ eventId: null, email: null, error: null })
  const [timeline, setTimeline] = useState({ employeeId: '', events: [], error: null })
  const [scan, setScan] = useState({ status: 'idle', message: null })
  const [verify, setVerify] = useState({ status: 'idle', result: null, error: null })

  const fetchData = useCallback(
    () =>
      Promise.all([getEmployees(), getAlerts()])
        .then(([employees, alerts]) => ({ status: 'ready', employees, alerts, error: null }))
        .catch((err) => ({ status: 'error', employees: [], alerts: [], error: err.message })),
    [],
  )

  useEffect(() => {
    let stale = false
    fetchData().then((next) => !stale && setData(next))
    return () => {
      stale = true
    }
  }, [fetchData])

  function retry() {
    setData((current) => ({ ...current, status: 'loading', error: null }))
    fetchData().then(setData)
  }

  useEffect(() => {
    if (!employeeId) return
    let stale = false
    getTimeline(employeeId)
      .then((events) => !stale && setTimeline({ employeeId, events, error: null }))
      .catch((err) => !stale && setTimeline({ employeeId, events: [], error: err.message }))
    return () => {
      stale = true
    }
  }, [employeeId])

  useEffect(() => {
    if (openEmailId == null) return
    let stale = false
    getEmail(openEmailId)
      .then((email) => !stale && setEmailData({ eventId: openEmailId, email, error: null }))
      .catch((err) => !stale && setEmailData({ eventId: openEmailId, email: null, error: err.message }))
    return () => {
      stale = true
    }
  }, [openEmailId])

  // The timeline in state belongs to the employee it was loaded for. Until it matches the selection, we are loading.
  const timelineReady = timeline.employeeId === employeeId
  const timelineStatus = !employeeId ? 'idle' : !timelineReady ? 'loading' : timeline.error ? 'error' : 'ready'

  const employeesById = useMemo(() => Object.fromEntries(data.employees.map((e) => [e.id, e])), [data.employees])
  const alerts = useMemo(() => sortAlerts(data.alerts), [data.alerts])
  const selectedAlert = alerts.find((alert) => alert.id === selectedAlertId) ?? null
  const emailReady = emailData.eventId === openEmailId
  const emailStatus = openEmailId == null ? 'idle' : !emailReady ? 'loading' : emailData.error ? 'error' : 'ready'
  const emailAlerts = alerts.filter((alert) => alert.event_id === openEmailId)
  const brokenEventId = verify.status === 'done' && !verify.result.ok ? verify.result.first_broken_event_id : null

  function selectAlert(alert) {
    setSelectedAlertId(alert.id)
    setEmployeeId(alert.employee_id)
    setShowFull(false)
    setOpenEmailId(PHISHING_RULES.has(alert.rule) ? alert.event_id : null) // phishing alerts open their email
  }

  function chooseEmployee(id) {
    setEmployeeId(id)
    setSelectedAlertId(null)
    setOpenEmailId(null)
  }

  async function handleScan() {
    setScan({ status: 'loading', message: null })
    try {
      const { alerts_created: created } = await runScan()
      const fresh = await getAlerts()
      setData((current) => ({ ...current, alerts: fresh }))
      setSelectedAlertId(null) // a scan replaces every alert, so the old selection is gone
      setScan({ status: 'done', message: `${created} alert${created === 1 ? '' : 's'} created` })
    } catch (err) {
      setScan({ status: 'error', message: err.message })
    }
  }

  async function handleVerify() {
    setVerify({ status: 'loading', result: null, error: null })
    try {
      setVerify({ status: 'done', result: await verifyEvidence(), error: null })
    } catch (err) {
      setVerify({ status: 'error', result: null, error: err.message })
    }
  }

  return (
    <div className="app">
      <header className="topbar">
        <div>
          <h1>
            LeakHunt {USE_MOCK && <span className="mock">Mock data</span>}
          </h1>
          <p className="muted">Dunder Mifflin forensic desk</p>
        </div>
        <div className="actions">
          <div className="action">
            <button type="button" className="btn btn-primary" onClick={handleScan} disabled={scan.status === 'loading'}>
              {scan.status === 'loading' ? 'Scanning...' : 'Run scan'}
            </button>
            <p className="status" data-tone={scan.status === 'error' ? 'bad' : undefined} aria-live="polite">
              {scan.message}
            </p>
          </div>
          <div className="action">
            <button type="button" className="btn" onClick={handleVerify} disabled={verify.status === 'loading'}>
              Verify evidence
            </button>
            <EvidenceStatus {...verify} />
          </div>
        </div>
      </header>

      {data.status === 'error' && (
        <div className="banner" role="alert">
          <span>{data.error}</span>
          <button type="button" className="btn btn-small" onClick={retry}>
            Retry
          </button>
        </div>
      )}

      <main className="grid">
        <section className="panel" aria-labelledby="alerts-title">
          <h2 id="alerts-title">
            Alerts <span className="count">{alerts.length}</span>
          </h2>
          {data.status === 'loading' ? (
            <p className="empty">Loading alerts...</p>
          ) : (
            <AlertList
              alerts={alerts}
              employeesById={employeesById}
              selectedId={selectedAlertId}
              onSelect={selectAlert}
            />
          )}
        </section>

        <div className="stack">
          <section className="panel" aria-labelledby="timeline-title">
            <div className="panel-head">
              <h2 id="timeline-title">Timeline</h2>
              <select
                aria-label="Employee"
                value={employeeId}
                onChange={(event) => chooseEmployee(event.target.value)}
              >
                <option value="" disabled>
                  Choose an employee
                </option>
                {data.employees.map((employee) => (
                  <option key={employee.id} value={employee.id}>
                    {employee.name}
                  </option>
                ))}
              </select>
            </div>
            <Timeline
              employee={employeesById[employeeId]}
              status={timelineStatus}
              error={timeline.error}
              events={timelineReady ? timeline.events : []}
              alert={selectedAlert}
              alerts={alerts}
              brokenEventId={brokenEventId}
              showFull={showFull}
              onToggleFull={() => setShowFull((full) => !full)}
              openEmailId={openEmailId}
              onOpenEmail={setOpenEmailId}
            />
          </section>

          {openEmailId != null && (
            <EmailViewer
              eventId={openEmailId}
              status={emailStatus}
              email={emailReady ? emailData.email : null}
              error={emailData.error}
              alerts={emailAlerts}
              tampered={openEmailId === brokenEventId}
              onClose={() => setOpenEmailId(null)}
            />
          )}

          <section className="panel" aria-labelledby="fingerprint-title">
            <h2 id="fingerprint-title">Who leaked this document?</h2>
            <FingerprintDrop employeesById={employeesById} />
          </section>
        </div>
      </main>
    </div>
  )
}
