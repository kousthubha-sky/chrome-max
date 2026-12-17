import { useRef, useState } from 'react'

import { identifyFile } from '../api.js'
import { formatConfidence, formatSize } from '../lib.js'

const MAX_BYTES = 5 * 1024 * 1024

export default function FingerprintDrop({ employeesById }) {
  const [dragging, setDragging] = useState(false)
  const [state, setState] = useState({ status: 'idle' })
  const run = useRef(0) // a newer drop wins over a slower, older response

  async function analyse(file) {
    if (!file) return
    const id = ++run.current
    if (file.size > MAX_BYTES) {
      setState({ status: 'error', run: id, error: `${file.name} is ${formatSize(file.size)}. The limit is 5 MB.` })
      return
    }
    setState({ status: 'loading', run: id, file })
    try {
      const result = await identifyFile(file)
      if (id === run.current) setState({ status: 'done', run: id, file, result })
    } catch (err) {
      if (id === run.current) setState({ status: 'error', run: id, error: err.message })
    }
  }

  function onDrop(event) {
    event.preventDefault()
    setDragging(false)
    analyse(event.dataTransfer.files[0])
  }

  function onDragOver(event) {
    event.preventDefault() // without this the browser never fires drop
    setDragging(true)
  }

  function onDragLeave(event) {
    if (!event.currentTarget.contains(event.relatedTarget)) setDragging(false)
  }

  function onChange(event) {
    analyse(event.target.files[0])
    event.target.value = '' // lets the same file be chosen twice
  }

  return (
    <>
      <label
        className="drop"
        data-dragging={dragging || undefined}
        onDragOver={onDragOver}
        onDragLeave={onDragLeave}
        onDrop={onDrop}
      >
        <input type="file" className="sr-only" onChange={onChange} />
        <span className="drop-title">Drop a leaked document here</span>
        <span className="drop-hint">or click to choose a file. Text files up to 5 MB.</span>
      </label>

      <div className="result" aria-live="polite">
        {state.status === 'loading' && (
          <p className="muted">
            Reading {state.file.name} ({formatSize(state.file.size)})...
          </p>
        )}
        {state.status === 'error' && <p className="error">{state.error}</p>}
        {state.status === 'done' && <Verdict key={state.run} file={state.file} result={state.result} employeesById={employeesById} />}
      </div>
    </>
  )
}

function Verdict({ file, result, employeesById }) {
  if (!result.employee_id) {
    return (
      <>
        <p className="verdict">No fingerprint found in {file.name}</p>
        <p className="muted">The document carries no mark we can trace back to an employee.</p>
      </>
    )
  }
  const employee = employeesById[result.employee_id]
  return (
    <>
      <p className="verdict">
        Likely leaked by <strong>{employee?.name ?? result.employee_id}</strong>
        {employee && <span className="muted"> ({employee.role})</span>}
      </p>
      <div className="confidence">
        <div
          className="meter"
          role="meter"
          aria-label="Confidence"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.round(result.confidence * 100)}
        >
          <span style={{ '--value': result.confidence }} />
        </div>
        <span className="confidence-value">{formatConfidence(result.confidence)}</span>
      </div>
      <p className="muted">
        {file.name} - {formatSize(file.size)}
      </p>
    </>
  )
}
