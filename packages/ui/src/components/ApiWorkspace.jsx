import { useMemo, useState } from "react"

function pretty(value) {
  try { return JSON.stringify(value, null, 2) } catch { return String(value) }
}

/** A safe, typed-by-example workspace for module operations backed by the API. */
export default function ApiWorkspace({ title, description, api, actions = [] }) {
  const [selected, setSelected] = useState(0)
  const [values, setValues] = useState({})
  const [body, setBody] = useState({})
  const [response, setResponse] = useState(null)
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const action = actions[selected] || actions[0]
  const fieldValues = values[selected] || {}
  const bodyValue = body[selected] ?? action?.body ?? ""
  const method = (action?.method || "GET").toUpperCase()
  const canSendBody = !["GET", "HEAD"].includes(method)

  const resolvedPath = useMemo(() => {
    if (!action) return ""
    let path = action.path
    for (const field of action.pathFields || []) {
      const value = fieldValues[field.name] ?? field.defaultValue ?? ""
      path = path.replaceAll(`:${field.name}`, encodeURIComponent(String(value)))
    }
    const query = new URLSearchParams()
    for (const field of action.queryFields || []) {
      const value = fieldValues[field.name] ?? field.defaultValue ?? ""
      if (String(value).trim()) query.set(field.name, String(value))
    }
    const queryString = query.toString()
    return queryString ? `${path}?${queryString}` : path
  }, [action, fieldValues])

  const execute = async () => {
    if (!action) return
    setBusy(true); setError(""); setResponse(null)
    try {
      const options = { method }
      if (canSendBody) {
        let parsed
        try { parsed = bodyValue.trim() ? JSON.parse(bodyValue) : {} }
        catch { throw new Error("Request body must be valid JSON.") }
        options.body = JSON.stringify(parsed)
      }
      const data = await api(resolvedPath, options)
      setResponse(data)
    } catch (err) {
      setError(err?.body?.detail ? `${err.message}: ${pretty(err.body.detail)}` : err.message || "Request failed")
    } finally { setBusy(false) }
  }

  const updateField = (name, value) => setValues((current) => ({
    ...current, [selected]: { ...(current[selected] || {}), [name]: value },
  }))

  if (!actions.length) return <p className="muted">No configured operations for this module.</p>

  return (
    <section className="api-workspace">
      <header className="api-workspace__header">
        <div><h2 className="page-title">{title}</h2><p className="muted">{description}</p></div>
      </header>
      <div className="api-workspace__tabs" role="tablist" aria-label={`${title} operations`}>
        {actions.map((item, index) => (
          <button key={`${item.label}-${index}`} type="button" role="tab" aria-selected={selected === index}
            className={`api-workspace__tab${selected === index ? " api-workspace__tab--active" : ""}`}
            onClick={() => { setSelected(index); setResponse(null); setError("") }}>
            <span className="api-workspace__method">{(item.method || "GET").toUpperCase()}</span>{item.label}
          </button>
        ))}
      </div>
      <div className="api-workspace__panel">
        <h3>{action.label}</h3>
        {action.description && <p className="muted">{action.description}</p>}
        <code className="api-workspace__path">{resolvedPath}</code>
        {!!(action.pathFields || []).length && <div className="api-workspace__fields">
          {action.pathFields.map((field) => <label className="auth-field" key={field.name}>
            <span>{field.label}</span><input value={fieldValues[field.name] ?? field.defaultValue ?? ""}
              placeholder={field.placeholder || ""} onChange={(e) => updateField(field.name, e.target.value)} />
          </label>)}
        </div>}
        {!!(action.queryFields || []).length && <div className="api-workspace__fields">
          {action.queryFields.map((field) => <label className="auth-field" key={field.name}>
            <span>{field.label}</span><input value={fieldValues[field.name] ?? field.defaultValue ?? ""}
              placeholder={field.placeholder || ""} onChange={(e) => updateField(field.name, e.target.value)} />
          </label>)}
        </div>}
        {canSendBody && <label className="auth-field api-workspace__body">
          <span>Request body (JSON)</span>
          <textarea rows={9} spellCheck="false" value={bodyValue}
            onChange={(e) => setBody((current) => ({ ...current, [selected]: e.target.value }))} />
        </label>}
        <div className="api-workspace__actions">
          <button type="button" className="btn" disabled={busy} onClick={execute}>{busy ? "Working…" : `${method} ${action.label}`}</button>
          <span className="muted">Requests are sent to the authenticated school API.</span>
        </div>
      </div>
      {error && <div className="api-workspace__error" role="alert">{error}</div>}
      {response !== null && <section className="api-workspace__result" aria-live="polite">
        <div className="api-workspace__result-head"><h3>Response</h3><button type="button" className="btn btn--small btn--ghost" onClick={() => navigator.clipboard?.writeText(pretty(response))}>Copy JSON</button></div>
        <pre>{pretty(response)}</pre>
      </section>}
    </section>
  )
}
