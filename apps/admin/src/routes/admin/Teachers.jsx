import { useEffect, useState } from "react"
import { api } from "../../lib/api"
import { SkeletonList } from "../../components/Skeleton"

function SubjectsEditor({ teacher, onClose }) {
  const [rows, setRows] = useState(null)
  const [error, setError] = useState("")

  useEffect(() => {
    api(`/api/admin/teachers/${teacher.id}/subjects`)
      .then((d) => setRows(d.assignments.map((a) => ({ subject: a.subject, class_name: a.class_name }))))
      .catch(() => setRows([]))
  }, [teacher.id])

  const addRow = () => setRows([...rows, { subject: "", class_name: "" }])
  const updateRow = (i, field, value) => {
    const next = [...rows]
    next[i] = { ...next[i], [field]: value }
    setRows(next)
  }
  const removeRow = (i) => setRows(rows.filter((_, idx) => idx !== i))

  const save = async () => {
    setError("")
    try {
      const clean = rows.filter((r) => r.subject && r.class_name)
      await api(`/api/admin/teachers/${teacher.id}/subjects`, { method: "PUT", body: JSON.stringify(clean) })
      onClose()
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <h3>Subjects & classes — {teacher.name}</h3>
        <p className="muted">
          This controls which classes {teacher.name.split(" ")[0]} can submit marks/UNEB entries for.
          Leave empty to allow submitting for any class under their display subject ({teacher.subject}).
        </p>
        {rows === null ? <SkeletonList /> : (
          <>
            {rows.map((r, i) => (
              <div className="note-form__row" key={i}>
                <input placeholder="Subject" value={r.subject} onChange={(e) => updateRow(i, "subject", e.target.value)} />
                <input placeholder="Class (e.g. S4 Blue)" value={r.class_name} onChange={(e) => updateRow(i, "class_name", e.target.value)} />
                <button type="button" className="btn btn--small btn--ghost" onClick={() => removeRow(i)}>Remove</button>
              </div>
            ))}
            <button type="button" className="btn btn--small" onClick={addRow}>+ Add row</button>
          </>
        )}
        {error && <p className="auth-error">{error}</p>}
        <div className="modal__actions">
          <button className="btn btn--ghost" onClick={onClose}>Cancel</button>
          <button className="btn" onClick={save}>Save</button>
        </div>
      </div>
    </div>
  )
}

export default function AdminTeachers() {
  const [teachers, setTeachers] = useState(null)
  const [form, setForm] = useState({ name: "", subject: "", phone: "", can_teach: true, is_admin: false })
  const [formError, setFormError] = useState("")
  const [lastCreated, setLastCreated] = useState(null)
  const [editingSubjects, setEditingSubjects] = useState(null)

  const load = () => {
    setTeachers(null)
    api("/api/admin/teachers").then((d) => setTeachers(d.teachers)).catch(() => setTeachers([]))
  }
  useEffect(load, [])

  const handleAdd = async (e) => {
    e.preventDefault()
    setFormError("")
    setLastCreated(null)
    try {
      const res = await api("/api/admin/teachers", { method: "POST", body: JSON.stringify(form) })
      setForm({ name: "", subject: "", phone: "", can_teach: true, is_admin: false })
      setLastCreated(res.teacher)
      load()
    } catch (err) {
      setFormError(err.message)
    }
  }

  const handleRevoke = async (id) => {
    await api(`/api/admin/teachers/${id}/revoke`, { method: "POST" })
    load()
  }

  const handleReactivate = async (id) => {
    await api(`/api/admin/teachers/${id}/reactivate`, { method: "POST" })
    load()
  }

  return (
    <div>
      <h2 className="page-title">Teachers</h2>

      <form className="note-form__row" onSubmit={handleAdd}>
        <input placeholder="Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
        <input placeholder="Subject" value={form.subject} onChange={(e) => setForm({ ...form, subject: e.target.value })} required />
        <input placeholder="Phone" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} required />
        <label className="auth-field auth-field--inline"><input type="checkbox" checked={form.can_teach} onChange={(e) => setForm({ ...form, can_teach: e.target.checked })} /> Can teach</label>
        <label className="auth-field auth-field--inline"><input type="checkbox" checked={form.is_admin} onChange={(e) => setForm({ ...form, is_admin: e.target.checked })} /> School admin</label>
        <button className="btn">Add</button>
      </form>
      {formError && <p className="auth-error">{formError}</p>}
      {lastCreated && (
        <p className="muted">
          {lastCreated.name} was created and sent a one-time temporary password by SMS.
          They'll be asked to set a new password on first login.
        </p>
      )}

      {teachers === null ? <SkeletonList /> : (
        <table className="data-table">
          <thead><tr><th>Name</th><th>Subject</th><th>Phone</th><th>Access</th><th>Status</th><th></th></tr></thead>
          <tbody>
            {teachers.map((t) => (
              <tr key={t.id}>
                <td>{t.name}</td><td>{t.subject}</td><td>{t.phone}</td><td><span className="badge">{[t.can_teach && "Teacher", t.is_admin && "Admin"].filter(Boolean).join(" + ") || "No app access"}</span></td>
                <td>
                  {t.active
                    ? <span className="badge badge--approved">Active</span>
                    : <span className="badge badge--danger">Revoked</span>}
                  {t.must_change_password && <span className="badge" title="Hasn't set a real password yet"> Pending setup</span>}
                </td>
                <td>
                  {t.can_teach && (
                    <button className="btn btn--small btn--ghost" onClick={() => setEditingSubjects(t)}>Subjects</button>
                  )}
                  {t.active ? (
                    <button className="btn btn--small btn--ghost" onClick={() => handleRevoke(t.id)}>Revoke</button>
                  ) : (
                    <button className="btn btn--small" onClick={() => handleReactivate(t.id)}>Reactivate</button>
                  )}
                </td>
              </tr>
            ))}
            {teachers.length === 0 && <tr><td colSpan={6} className="muted">No teachers yet.</td></tr>}
          </tbody>
        </table>
      )}

      {editingSubjects && (
        <SubjectsEditor teacher={editingSubjects} onClose={() => { setEditingSubjects(null); load() }} />
      )}
    </div>
  )
}
