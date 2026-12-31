import { useId, useState } from "react"
import { errorMessage } from "../logic/format.js"
import SidePanel from "./SidePanel.jsx"

const initialValue = (field) => field.value ?? (field.type === "checkbox" ? false : field.type === "checks" ? [] : "")

const toOption = (option) => (typeof option === "object" ? option : { value: option, label: String(option) })

function Field({ field, value, onChange }) {
  const id = useId()
  const options = (field.options || []).map(toOption)
  if (field.type === "checkbox") {
    return <label className="field field--inline"><input type="checkbox" checked={Boolean(value)} onChange={(e) => onChange(e.target.checked)} /><span>{field.label}</span></label>
  }
  if (field.type === "checks") {
    const toggle = (item, checked) => onChange(checked ? [...value, item] : value.filter((v) => v !== item))
    return (
      <fieldset className="field">
        <legend>{field.label}</legend>
        {options.length === 0 && <span className="muted">No choices available.</span>}
        {options.map((o) => <label key={o.value} className="field--inline"><input type="checkbox" checked={value.includes(o.value)} onChange={(e) => toggle(o.value, e.target.checked)} /><span>{o.label}</span></label>)}
      </fieldset>
    )
  }
  const shared = { id, value, required: field.required, onChange: (e) => onChange(e.target.value), "aria-describedby": field.hint ? `${id}-hint` : undefined }
  return (
    <div className="field">
      <label htmlFor={id}>{field.label}</label>
      {field.type === "select" ? (
        <select {...shared}>
          <option value="">{field.placeholder || "Choose…"}</option>
          {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
      ) : field.type === "textarea" ? (
        <textarea {...shared} rows={field.rows || 4} minLength={field.minLength} />
      ) : (
        <>
          <input {...shared} type={field.type || "text"} min={field.min} max={field.max} minLength={field.minLength} placeholder={field.placeholder} list={options.length ? `${id}-list` : undefined} />
          {options.length > 0 && <datalist id={`${id}-list`}>{options.map((o) => <option key={o.value} value={o.value} />)}</datalist>}
        </>
      )}
      {field.hint && <small id={`${id}-hint`} className="muted">{field.hint}</small>}
    </div>
  )
}

/**
 * fields: [{ name, label, type, options, required, value, hint, show?(values) }]
 * Number fields are converted to numbers before onSubmit; empty ones become null.
 */
export function Form({ fields, submitLabel = "Save", onSubmit, onDone, danger = false, children }) {
  const [values, setValues] = useState(() => Object.fromEntries(fields.map((f) => [f.name, initialValue(f)])))
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const visible = fields.filter((f) => !f.show || f.show(values))

  const submit = async (event) => {
    event.preventDefault()
    setError("")
    setBusy(true)
    const output = { ...values }
    for (const field of fields) {
      if (field.type === "number") output[field.name] = values[field.name] === "" ? null : Number(values[field.name])
    }
    try {
      const result = await onSubmit(output)
      onDone?.(result)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="form" onSubmit={submit}>
      {children}
      {visible.map((field) => <Field key={field.name} field={field} value={values[field.name] ?? initialValue(field)} onChange={(v) => setValues((current) => ({ ...current, [field.name]: v }))} />)}
      {error && <p className="auth-error" role="alert">{error}</p>}
      <button type="submit" className={`btn${danger ? " btn--danger" : ""}`} disabled={busy}>{busy ? "Working…" : submitLabel}</button>
    </form>
  )
}

export function FormPanel({ title, onClose, onDone, ...props }) {
  return (
    <SidePanel title={title} onClose={onClose}>
      <Form {...props} onDone={(result) => { onDone?.(result); onClose() }} />
    </SidePanel>
  )
}
