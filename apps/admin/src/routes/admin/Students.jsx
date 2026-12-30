import { useEffect, useState } from "react"
import { api } from "../../lib/api"
import { SkeletonList } from "../../components/Skeleton"

// Guide S8: "Tables replace stacked card lists once there's room...
// sortable columns, inline actions, five fields visible at once."
export default function AdminStudents() {
  const [students, setStudents] = useState(null)
  const [form, setForm] = useState({ name: "", class_name: "", parent_phone: "", uneb_index_number: "" })

  const load = () => {
    setStudents(null)
    api("/api/admin/students").then((d) => setStudents(d.students)).catch(() => setStudents([]))
  }
  useEffect(load, [])

  const handleAdd = async (e) => {
    e.preventDefault()
    await api("/api/admin/students", { method: "POST", body: JSON.stringify(form) })
    setForm({ name: "", class_name: "", parent_phone: "", uneb_index_number: "" })
    load()
  }

  const handleDelete = async (id) => {
    await api(`/api/admin/students/${id}`, { method: "DELETE" })
    load()
  }

  return (
    <div>
      <h2 className="page-title">Students</h2>

      <form className="note-form__row" onSubmit={handleAdd}>
        <input placeholder="Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
        <input placeholder="Class" value={form.class_name} onChange={(e) => setForm({ ...form, class_name: e.target.value })} required />
        <input placeholder="Parent phone" value={form.parent_phone} onChange={(e) => setForm({ ...form, parent_phone: e.target.value })} required />
        <input placeholder="UNEB index no. (S3/S4/S6 only)" value={form.uneb_index_number} onChange={(e) => setForm({ ...form, uneb_index_number: e.target.value })} />
        <button className="btn">Add</button>
      </form>

      {students === null ? <SkeletonList /> : (
        <table className="data-table">
          <thead><tr><th>Name</th><th>Class</th><th>Parent phone</th><th>UNEB index</th><th></th></tr></thead>
          <tbody>
            {students.map((s) => (
              <tr key={s.id}>
                <td>{s.name}</td><td>{s.class_name}</td><td>{s.parent_phone}</td><td>{s.uneb_index_number || "-"}</td>
                <td><button className="btn btn--small btn--ghost" onClick={() => handleDelete(s.id)}>Remove</button></td>
              </tr>
            ))}
            {students.length === 0 && <tr><td colSpan={5} className="muted">No students yet.</td></tr>}
          </tbody>
        </table>
      )}
    </div>
  )
}
