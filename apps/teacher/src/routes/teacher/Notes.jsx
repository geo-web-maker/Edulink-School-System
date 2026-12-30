import { useEffect, useState } from "react"
import { api } from "../../lib/api"
import { SkeletonList } from "../../components/Skeleton"

export default function TeacherNotes() {
  const [notes, setNotes] = useState(null)
  const [filter, setFilter] = useState("all")
  const [form, setForm] = useState({ title: "", content: "", subject: "", class_name: "", share_level: "private" })
  const [saving, setSaving] = useState(false)

  const load = () => {
    setNotes(null)
    api(`/api/teacher/notes?share_level=${filter}`).then((d) => setNotes(d.notes)).catch(() => setNotes([]))
  }

  useEffect(load, [filter])

  const handleCreate = async (e) => {
    e.preventDefault()
    setSaving(true)
    const fd = new FormData()
    Object.entries(form).forEach(([k, v]) => fd.append(k, v))
    try {
      await api("/api/teacher/notes", { method: "POST", body: fd })
      setForm({ title: "", content: "", subject: "", class_name: "", share_level: "private" })
      load()
    } finally {
      setSaving(false)
    }
  }

  return (
    <div>
      <h2 className="page-title">Notes</h2>

      <form className="note-form" onSubmit={handleCreate}>
        <input placeholder="Title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required />
        <div className="note-form__row">
          <input placeholder="Subject" value={form.subject} onChange={(e) => setForm({ ...form, subject: e.target.value })} required />
          <input placeholder="Class" value={form.class_name} onChange={(e) => setForm({ ...form, class_name: e.target.value })} required />
          <select value={form.share_level} onChange={(e) => setForm({ ...form, share_level: e.target.value })}>
            <option value="private">Private</option>
            <option value="school">School</option>
          </select>
        </div>
        <textarea placeholder="Content" rows={3} value={form.content} onChange={(e) => setForm({ ...form, content: e.target.value })} required />
        <button className="btn" disabled={saving}>{saving ? "Saving..." : "Add note"}</button>
      </form>

      <div className="marks-toolbar">
        <label>
          Show:
          <select value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="all">All</option>
            <option value="mine">Mine</option>
            <option value="school">School</option>
          </select>
        </label>
      </div>

      {notes === null ? <SkeletonList /> : (
        <div className="note-list">
          {notes.map((n) => (
            <div className="note-card" key={n.id}>
              <div className="note-card__header">
                <h3>{n.title}</h3>
                <span className="badge">{n.share_level}</span>
              </div>
              <p className="muted">{n.subject} - {n.class_name} - {n.teacher_name}</p>
              <p>{n.content}</p>
            </div>
          ))}
          {notes.length === 0 && <p className="muted">No notes yet.</p>}
        </div>
      )}
    </div>
  )
}
