import { useEffect, useState } from "react"
import { useNavigate } from "react-router-dom"
import { api } from "../../lib/api"
import { useAuth } from "../../lib/auth"
import { SkeletonList } from "../../components/Skeleton"

// Guide S5/S12, revised per chat: superadmin's job is provisioning +
// oversight, not day-to-day school operation. This page replaces the old
// /admin/enrollment (routes/admin/SchoolEnrollment.jsx) -- moved to its own
// /superadmin/* tree, no longer sharing AdminShell/AdminNav with school
// admin. "Pick school name -> Level -> Cycles (O/A-level)" still applies;
// enrollment now also creates the school's first admin account so there's
// a real handoff point, and each row offers "View as admin" (impersonation)
// instead of superadmin operating Students/Teachers/Submissions directly.

function BrandingEditor({ school, onClose }) {
  const [primaryColor, setPrimaryColor] = useState(school.primary_color)
  const [secondaryColor, setSecondaryColor] = useState(school.secondary_color)
  const [logoFile, setLogoFile] = useState(null)
  const [error, setError] = useState("")
  const [saving, setSaving] = useState(false)

  const save = async (e) => {
    e.preventDefault()
    setError(""); setSaving(true)
    const fd = new FormData()
    fd.append("primary_color", primaryColor)
    fd.append("secondary_color", secondaryColor)
    if (logoFile) fd.append("logo", logoFile)
    try {
      await api(`/api/superadmin/schools/${school.id}/branding`, { method: "PUT", body: fd })
      onClose(true)
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="modal-backdrop" onClick={() => onClose(false)}>
      <form className="modal" onClick={(e) => e.stopPropagation()} onSubmit={save}>
        <h3>Branding — {school.name}</h3>
        <p className="muted">Slug: {school.slug} (used as VITE_SCHOOL_SLUG for that school's frontend deploy)</p>
        {school.logo_url && (
          <p><img src={school.logo_url} alt="" style={{ height: "48px" }} /></p>
        )}
        <label className="auth-field">
          <span>Logo</span>
          <input type="file" accept="image/*" onChange={(e) => setLogoFile(e.target.files[0])} />
        </label>
        <div className="note-form__row">
          <label className="auth-field">
            <span>Primary color</span>
            <input type="color" value={primaryColor} onChange={(e) => setPrimaryColor(e.target.value)} />
          </label>
          <label className="auth-field">
            <span>Secondary color</span>
            <input type="color" value={secondaryColor} onChange={(e) => setSecondaryColor(e.target.value)} />
          </label>
        </div>
        {error && <p className="auth-error">{error}</p>}
        <div className="modal__actions">
          <button type="button" className="btn btn--ghost" onClick={() => onClose(false)}>Cancel</button>
          <button className="btn" disabled={saving}>{saving ? "Saving..." : "Save branding"}</button>
        </div>
      </form>
    </div>
  )
}

export default function SuperadminSchools() {
  const navigate = useNavigate()
  const { impersonateSchool } = useAuth()
  const [schools, setSchools] = useState(null)
  const [form, setForm] = useState({
    name: "", location: "", level: "secondary", offers_o_level: true, offers_a_level: false,
    admin_name: "", admin_phone: "",
  })
  const [result, setResult] = useState("")
  const [error, setError] = useState("")
  const [editingBranding, setEditingBranding] = useState(null)
  const [impersonating, setImpersonating] = useState(null)

  const load = () => {
    setSchools(null)
    api("/api/superadmin/schools").then((d) => setSchools(d.schools)).catch(() => setSchools([]))
  }
  useEffect(load, [])

  const handleEnroll = async (e) => {
    e.preventDefault()
    setError("")
    try {
      const data = await api("/api/superadmin/schools", { method: "POST", body: JSON.stringify(form) })
      setResult(
        `Enrolled "${data.school.name}" (slug: ${data.school.slug}) with ${data.grading_scheme_ids.length} grading scheme(s). ` +
        `Admin account created for ${data.admin.name} -- login details sent by SMS.`
      )
      setForm({ name: "", location: "", level: "secondary", offers_o_level: true, offers_a_level: false, admin_name: "", admin_phone: "" })
      load()
    } catch (err) {
      setError(err.message)
    }
  }

  const handleViewAsAdmin = async (schoolId) => {
    setImpersonating(schoolId)
    try {
      await impersonateSchool(schoolId)
      navigate("/admin/dashboard")
    } catch (err) {
      setError(err.message)
      setImpersonating(null)
    }
  }

  return (
    <div>
      <h2 className="page-title">Schools</h2>

      <form className="note-form" onSubmit={handleEnroll}>
        <input placeholder="School name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
        <input placeholder="Location" value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} />

        <div className="note-form__row">
          <label>
            <input type="radio" checked={form.level === "primary"} onChange={() => setForm({ ...form, level: "primary" })} /> Primary
          </label>
          <label>
            <input type="radio" checked={form.level === "secondary"} onChange={() => setForm({ ...form, level: "secondary" })} /> Secondary
          </label>
        </div>

        {form.level === "secondary" && (
          <div className="note-form__row">
            <label>
              <input type="checkbox" checked={form.offers_o_level} onChange={(e) => setForm({ ...form, offers_o_level: e.target.checked })} /> O-level
            </label>
            <label>
              <input type="checkbox" checked={form.offers_a_level} onChange={(e) => setForm({ ...form, offers_a_level: e.target.checked })} /> A-level
            </label>
          </div>
        )}

        {/* Admin-account-on-enrollment (guide-driven fix): without this,
            a newly enrolled school has nobody who can log in. */}
        <div className="note-form__row">
          <input placeholder="School admin name" value={form.admin_name} onChange={(e) => setForm({ ...form, admin_name: e.target.value })} required />
          <input placeholder="School admin phone" value={form.admin_phone} onChange={(e) => setForm({ ...form, admin_phone: e.target.value })} required />
        </div>

        <button className="btn">Enroll school</button>
      </form>
      {error && <p className="auth-error">{error}</p>}
      {result && <p className="muted">{result}</p>}

      <h3 className="page-subtitle">Enrolled schools</h3>
      {schools === null ? <SkeletonList /> : (
        <table className="data-table">
          <thead><tr><th>Name</th><th>Level</th><th>Cycles</th><th>Students</th><th>Teachers</th><th>Branding</th><th></th></tr></thead>
          <tbody>
            {schools.map((s) => (
              <tr key={s.id}>
                <td>{s.name}</td>
                <td>{s.level}</td>
                <td>{[s.offers_o_level && "O-level", s.offers_a_level && "A-level"].filter(Boolean).join(", ") || "-"}</td>
                <td>{s.student_count}</td>
                <td>{s.teacher_count}</td>
                <td>
                  {s.logo_url && <img src={s.logo_url} alt="" style={{ height: "20px", verticalAlign: "middle", marginRight: "6px" }} />}
                  <span style={{ display: "inline-block", width: "12px", height: "12px", borderRadius: "3px", background: s.primary_color, marginRight: "4px" }} />
                  <span style={{ display: "inline-block", width: "12px", height: "12px", borderRadius: "3px", background: s.secondary_color }} />
                </td>
                <td>
                  <button className="btn btn--small btn--ghost" onClick={() => setEditingBranding(s)}>Edit branding</button>{" "}
                  <button
                    className="btn btn--small"
                    disabled={!s.has_admin || impersonating === s.id}
                    title={!s.has_admin ? "No admin account yet" : "Open this school's admin dashboard"}
                    onClick={() => handleViewAsAdmin(s.id)}
                  >
                    {impersonating === s.id ? "Opening..." : "View as admin"}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {editingBranding && (
        <BrandingEditor
          school={editingBranding}
          onClose={(changed) => { setEditingBranding(null); if (changed) load() }}
        />
      )}
    </div>
  )
}
