import { useEffect, useState } from 'react'

const API = 'http://localhost:8000'

async function getJson(path, signal) {
  const res = await fetch(`${API}${path}`, { signal })
  if (!res.ok) throw new Error(`GET ${path} failed: HTTP ${res.status}`)
  return res.json()
}

export default function App() {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    const controller = new AbortController()
    Promise.all([getJson('/alerts', controller.signal), getJson('/employees', controller.signal)])
      .then(([alerts, employees]) => setData({ alerts, employees }))
      .catch((err) => {
        if (err.name !== 'AbortError') setError(err.message)
      })
    return () => controller.abort()
  }, [])

  if (error) return <p>Could not load data: {error}</p>
  if (!data) return <p>Loading...</p>

  return (
    <div>
      <h1>LeakHunt</h1>

      <h2>Alerts</h2>
      {data.alerts.length === 0 ? (
        <p>No alerts yet. Run a scan (POST /scan) once the rules are implemented.</p>
      ) : (
        <ul>
          {data.alerts.map((a) => (
            <li key={a.id}>
              [{a.score}] {a.rule} - {a.employee_id} - {a.reason}
            </li>
          ))}
        </ul>
      )}

      <h2>Employees</h2>
      <ul>
        {data.employees.map((e) => (
          <li key={e.id}>
            {e.name} ({e.id}) - {e.role} - clearance {e.clearance}
          </li>
        ))}
      </ul>
    </div>
  )
}
