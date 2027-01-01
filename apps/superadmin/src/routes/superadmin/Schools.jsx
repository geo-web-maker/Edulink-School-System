import { useState } from "react"
import { Badge, Card, DataList, Form, Page, SidePanel, cycles, handoffUrl, matchesSearch, saveBlob, shortDate, subscriptionSummary, titleCase, useAction, useLoad } from "@edulink/ui"
import { api, apiBlob } from "../../lib/api.js"
import { useAuth } from "../../lib/auth.jsx"

const OWNERSHIP = [{ value: "government", label: "Government" }, { value: "private", label: "Private" }]

const DETAIL_FIELDS = [
  ["district", "District", { required: true }], ["registration_number", "Registration / EMIS number"],
  ["address", "Address"], ["phone", "School phone", { type: "tel" }], ["email", "School email", { type: "email" }],
  ["head_teacher", "Head teacher"], ["billing_contact", "Billing contact"], ["billing_phone", "Billing phone", { type: "tel" }],
  ["notes", "Notes", { type: "textarea" }],
]

function DetailsCard({ school, onChanged }) {
  const data = useLoad(async () => {
    return api(`/api/superadmin/schools/${school.id}/details`)
  }, [school.id])
  const [saved, setSaved] = useState(false)
  if (data.error) return <Card title="School details"><p className="auth-error" role="alert">{data.error}</p></Card>
  if (!data.data) return <Card title="School details"><p className="muted">Loading…</p></Card>
  const { details } = data.data
  return (
    <Card title="School details">
      {!details && <span className="muted">Not recorded yet.</span>}
      <Form submitLabel="Save details" onDone={() => { setSaved(true); onChanged() }}
        onSubmit={(values) => api(`/api/superadmin/schools/${school.id}/details`, { method: "PUT", body: JSON.stringify({ ...values, database_id: null }) })}
        fields={[
          ...DETAIL_FIELDS.map(([name, label, extra]) => ({ name, label, value: details?.[name] || "", ...extra })),
          { name: "ownership", label: "Ownership", type: "select", placeholder: "Not recorded", options: OWNERSHIP, value: details?.ownership || "" },
        ]} />
      {saved && <p className="notice" role="status">Details saved.</p>}
    </Card>
  )
}

function DomainsCard({ school }) {
  const path = `/api/superadmin/schools/${school.id}/domains`
  const data = useLoad(() => api(path), [school.id])
  const action = useAction()
  const [root, setRoot] = useState("")
  const records = data.data?.dns_records

  const save = (event) => {
    event.preventDefault()
    const value = root.trim()
    if (!value) return
    // Replacing a domain discards its verification.
    if (data.data?.items?.length && !window.confirm("Replace the current domain? It will need verifying again.")) return
    action.run(async () => {
      await api(path, { method: "POST", body: JSON.stringify({ root_domain: value }) })
      setRoot("")
      await data.reload()
    }, "Add the records below in the school's DNS settings, then verify.")
  }

  const verify = () => action.run(async () => {
    const result = await api(`${path}/verify`, { method: "POST" })
    if (result.status !== "verified") throw new Error(`Still waiting for: ${(result.missing_records || []).join(", ")}`)
    await data.reload()
  }, "Domain verified.")

  return (
    <Card title="Domains">
      {data.error && <p className="auth-error" role="alert">{data.error}</p>}
      {data.data && (
        <span className="muted">
          {data.data.items?.length ? `${data.data.items[0].root_domain}: ${data.data.status === "verified" ? "verified" : "waiting for DNS"}` : "No domain of its own yet."}
        </span>
      )}
      <form className="form" onSubmit={save}>
        <label className="field"><span>School domain</span><input value={root} onChange={(e) => setRoot(e.target.value)} placeholder="greenhill.sc.ug" /></label>
        <button type="submit" className="btn" disabled={action.busy || !data.data || !root.trim()}>Save domain</button>
      </form>
      {records && (
        <>
          <DataList label="DNS records" rows={[...records.cnames, records.txt]} rowKey={(r) => r.name}
            columns={[
              { key: "type", label: "Type" },
              { key: "name", label: "Name", render: (r) => <span className="mono">{r.name}</span> },
              { key: "value", label: "Value", render: (r) => <span className="mono">{r.value}</span> },
            ]} />
          {data.data.status !== "verified" && <button type="button" className="btn" disabled={action.busy} onClick={verify}>Verify DNS records</button>}
        </>
      )}
      {action.notice}
    </Card>
  )
}

function DatabaseCard({ school, onChanged }) {
  const [saved, setSaved] = useState(false)
  if (!school.database_name) {
    return <Card title="Database"><span className="muted">Enrolled before schools had their own databases. It uses the central one.</span></Card>
  }
  return (
    <Card title="Database">
      <span>{school.database_name}</span>
      <span className="mono">{school.database_host}</span>
      <Form submitLabel="Test and save" onDone={() => { setSaved(true); onChanged() }}
        onSubmit={(values) => api(`/api/superadmin/schools/${school.id}/database`, { method: "PUT", body: JSON.stringify(values) })}
        fields={[
          { name: "name", label: "Name", value: school.database_name, required: true },
          { name: "url", label: "New connection string", type: "password", required: true, hint: "For a changed password or address. It must already hold this school's data." },
        ]} />
      {saved && <p className="notice" role="status">Connection saved.</p>}
    </Card>
  )
}

function VisitLog({ school }) {
  const log = useLoad(() => api(`/api/superadmin/schools/${school.id}/visit-actions`), [school.id])
  const actions = log.data?.actions || []
  if (!actions.length) return null
  return (
    <Card title="Changes made while viewing as admin">
      {actions.map((a) => (
        <span key={a.id} className="muted">
          {new Date(a.at).toLocaleString()} · {a.requested_by} · <code>{a.method} {a.path}</code> · {a.status_code < 400 ? "done" : `refused (${a.status_code})`}
        </span>
      ))}
    </Card>
  )
}

function AccessCard({ school, onChanged, onDeleted }) {
  const action = useAction()
  const [name, setName] = useState("")
  const [withoutBackup, setWithoutBackup] = useState(false)
  const disabled = Boolean(school.disabled_at)

  const toggle = () => {
    if (!disabled && !window.confirm(`Disable ${school.name}? Its admins, teachers and parents will be locked out.`)) return
    action.run(async () => {
      await api(`/api/superadmin/schools/${school.id}/access`, { method: "PUT", body: JSON.stringify({ disabled: !disabled }) })
      onChanged()
    }, disabled ? "School enabled." : "School disabled.")
  }

  const remove = (event) => {
    event.preventDefault()
    action.run(async () => {
      const result = await api(`/api/superadmin/schools/${school.id}/delete`, { method: "POST", body: JSON.stringify({ confirm_name: name, without_backup: withoutBackup }) })
      onDeleted(result)
    }, "School deleted.")
  }

  return (
    <Card title="Access">
      <span className="muted">{disabled ? `Disabled on ${shortDate(school.disabled_at)}. Nobody at the school can sign in.` : "The school is open."}</span>
      <div className="row">
        <button type="button" className="btn btn--ghost" disabled={action.busy} onClick={toggle}>{disabled ? "Enable school" : "Disable school"}</button>
      </div>
      {disabled && (
        <form className="form" onSubmit={remove}>
          <span className="muted">Deleting erases the school, its records and its billing history. The backups are removed after the retention period (30 days unless changed).</span>
          <label className="field"><span>Type {school.name} to confirm</span><input value={name} onChange={(e) => setName(e.target.value)} /></label>
          <label className="row"><input type="checkbox" checked={withoutBackup} onChange={(e) => setWithoutBackup(e.target.checked)} /><span>Delete without a backup</span></label>
          <button type="submit" className="btn" disabled={action.busy || name.trim() !== school.name.trim()}>Delete school</button>
        </form>
      )}
      {action.notice}
    </Card>
  )
}

function EnrollPanel({ onClose, onEnrolled }) {
  const presets = useLoad(() => api("/api/superadmin/grading/presets").then((d) => d.presets), [])
  const submit = async (values) => {
    const body = { ...values, grading_preset_id: values.grading_preset_id ? Number(values.grading_preset_id) : null }
    return api("/api/superadmin/schools", { method: "POST", body: JSON.stringify(body) })
  }
  const secondary = (v) => v.level === "secondary"
  return (
    <SidePanel title="Enroll school" onClose={onClose}>
      {presets.data === null && !presets.error ? <p className="muted">Loading…</p> : (
        <Form submitLabel="Enroll school" onSubmit={submit} onDone={(data) => { onEnrolled(`Enrolled ${data.school.name}. Admin login details for ${data.admin.name} were sent by SMS.`); onClose() }} fields={[
          { name: "name", label: "School name", required: true },
          { name: "district", label: "District", required: true },
          { name: "location", label: "Location" },
          { name: "registration_number", label: "Registration / EMIS number (optional)" },
          { name: "ownership", label: "Ownership (optional)", type: "select", placeholder: "Not recorded", options: OWNERSHIP },
          { name: "level", label: "Level", type: "select", value: "secondary", required: true, options: [{ value: "primary", label: "Primary" }, { value: "secondary", label: "Secondary" }] },
          { name: "offers_o_level", label: "Offers O-level", type: "checkbox", value: true, show: secondary },
          { name: "offers_a_level", label: "Offers A-level", type: "checkbox", show: secondary },
          { name: "database_name", label: "Database name", required: true },
          { name: "database_url", label: "Database connection string", type: "password", required: true, hint: "An empty PostgreSQL database, used by this school only. In Neon, use the pooled string." },
          { name: "admin_name", label: "School admin name", required: true },
          { name: "admin_phone", label: "School admin phone", type: "tel", required: true },
          { name: "grading_preset_id", label: "Starting grading preset (optional)", type: "select", placeholder: "None", options: (presets.data || []).map((p) => ({ value: String(p.id), label: p.name })) },
        ]} />
      )}
    </SidePanel>
  )
}

function ManagePanel({ school, onClose, onChanged, onDeleted }) {
  const { impersonateSchool } = useAuth()
  const action = useAction()
  const status = subscriptionSummary(school)

  const createKey = () => action.run(async () => {
    await api(`/api/superadmin/schools/${school.id}/signing-key`, { method: "POST" })
    onChanged()
  }, "Signing key created. The private key stays encrypted in the vault.")

  const backupKey = () => action.run(async () => {
    const file = await apiBlob(`/api/superadmin/schools/${school.id}/signing-key/backup`)
    saveBlob({ blob: file.blob, filename: file.filename || `edulink-school-${school.id}-signing-key.zip` })
  }, "Encrypted backup downloaded. Store it offline with the master-key recovery procedure.")

  const restoreKey = (file) => file && action.run(async () => {
    const body = new FormData()
    body.append("backup", file)
    await api(`/api/superadmin/schools/${school.id}/signing-key/restore`, { method: "POST", body })
    onChanged()
  }, "Signing key restored.")

  const [link, setLink] = useState("")
  const [editing, setEditing] = useState(false)

  const adminLink = async () => {
    const session = await impersonateSchool(school.id, { canEdit: editing })
    // The school's own admin domain when it has one, otherwise the shared admin app.
    const target = session.admin_app_url || session.adminAppUrl
    // Without an address the link would point back at this app and silently return to Schools.
    if (!target || target === "/") throw new Error("This school has no verified admin domain, and VITE_ADMIN_APP_URL is not set for the shared admin app.")
    return handoffUrl(target, school, session.handoff_code, window.location.origin, `${window.location.origin}/schools`)
  }

  const viewAsAdmin = () => action.run(async () => { window.location.assign(await adminLink()) })
  const createLink = () => action.run(async () => { setLink(await adminLink()) })

  const saveBranding = async (values) => {
    const body = new FormData()
    body.append("primary_color", values.primary_color)
    body.append("secondary_color", values.secondary_color)
    if (values.logo) body.append("logo", values.logo)
    await api(`/api/superadmin/schools/${school.id}/branding`, { method: "PUT", body })
  }

  return (
    <SidePanel title={school.name} onClose={onClose}>
      <Card title="Overview">
        <div className="row"><Badge tone={status.tone}>{status.label}</Badge><span className="muted">{titleCase(school.plan || "basic_trial")} · until {shortDate(school.access_end)}</span></div>
        <span className="muted">{school.database_ok === false ? "Its database cannot be reached." : `${school.student_count} students · ${school.teacher_count} teachers`}</span>
        <span className="muted">Slug: <code>{school.slug}</code></span>
        <label className="row">
          <input type="checkbox" checked={editing} onChange={(e) => { setEditing(e.target.checked); setLink("") }} />
          <span>Allow editing during this visit</span>
        </label>
        <div className="row">
          <button type="button" className="btn" disabled={!school.has_admin || action.busy} onClick={viewAsAdmin}>View as admin</button>
          <button type="button" className="btn btn--ghost" disabled={!school.has_admin || action.busy} onClick={createLink}>Create link</button>
          {!school.has_admin && <span className="muted">This school has no admin account.</span>}
        </div>
        {link && (
          <label className="field">
            <span>Works once, within 2 minutes</span>
            <input readOnly value={link} onFocus={(e) => e.target.select()} />
            <button type="button" className="btn btn--ghost btn--small" onClick={() => navigator.clipboard?.writeText(link)}>Copy</button>
          </label>
        )}
      </Card>

      <DatabaseCard school={school} onChanged={onChanged} />

      <VisitLog school={school} />

      <DetailsCard school={school} onChanged={onChanged} />

      <DomainsCard school={school} />

      <Card title="Branding">
        {school.logo_url && <img src={school.logo_url} alt={`${school.name} logo`} style={{ height: 48, alignSelf: "flex-start" }} />}
        <BrandingForm school={school} onSave={saveBranding} onSaved={onChanged} />
      </Card>

      <Card title="Signing key">
        <span className="muted">{school.mobile_signing_key_ready ? "Ready" : "Not configured"}</span>
        {school.mobile_signing_certificate_fingerprint && <span className="mono">{school.mobile_signing_certificate_fingerprint}</span>}
        <div className="row">
          {!school.mobile_signing_key_ready && <button type="button" className="btn" disabled={action.busy} onClick={createKey}>Create key</button>}
          {school.mobile_signing_key_ready && <button type="button" className="btn btn--ghost" disabled={action.busy} onClick={backupKey}>Download encrypted backup</button>}
        </div>
        <label className="field">
          <span>Restore from backup (.zip)</span>
          <input type="file" accept=".zip,application/zip" disabled={action.busy} onChange={(e) => { const file = e.target.files?.[0]; e.target.value = ""; restoreKey(file) }} />
        </label>
      </Card>
      {action.notice}

      <AccessCard school={school} onChanged={onChanged} onDeleted={onDeleted} />
    </SidePanel>
  )
}

function BrandingForm({ school, onSave, onSaved }) {
  const [primary, setPrimary] = useState(school.primary_color || "#1d4ed8")
  const [secondary, setSecondary] = useState(school.secondary_color || "#0f766e")
  const [logo, setLogo] = useState(null)
  const action = useAction()
  const submit = (event) => {
    event.preventDefault()
    action.run(async () => {
      await onSave({ primary_color: primary, secondary_color: secondary, logo })
      onSaved()
    }, "Branding saved.")
  }
  return (
    <form className="form" onSubmit={submit}>
      <label className="field"><span>Logo</span><input type="file" accept="image/*" onChange={(e) => setLogo(e.target.files?.[0] || null)} /></label>
      <div className="row">
        <label className="field"><span>Primary color</span><input type="color" value={primary} onChange={(e) => setPrimary(e.target.value)} /></label>
        <label className="field"><span>Secondary color</span><input type="color" value={secondary} onChange={(e) => setSecondary(e.target.value)} /></label>
      </div>
      {action.notice}
      <button type="submit" className="btn" disabled={action.busy}>{action.busy ? "Saving…" : "Save branding"}</button>
    </form>
  )
}

/** Figures across every school's database. */
function Totals({ schools }) {
  const sum = (key) => schools.reduce((total, s) => total + (s[key] || 0), 0)
  const down = schools.filter((s) => s.database_ok === false).length
  return (
    <p className="muted" role="status">
      {schools.length} schools · {sum("student_count")} students · {sum("teacher_count")} teachers
      {down > 0 && <span className="auth-error"> · {down} database{down === 1 ? "" : "s"} unreachable, not counted</span>}
    </p>
  )
}

export default function SuperadminSchools() {
  const schools = useLoad(() => api("/api/superadmin/schools").then((d) => d.schools), [])
  const [search, setSearch] = useState("")
  const [level, setLevel] = useState("")
  const [managing, setManaging] = useState(null)
  const [enrolling, setEnrolling] = useState(false)
  const [message, setMessage] = useState("")
  const rows = schools.data?.filter((s) => (!level || s.level === level) && matchesSearch(s, search, ["name", "district", "location", "slug"]))
  const selected = schools.data?.find((s) => s.id === managing)

  return (
    <Page
      title="Schools"
      search={search} onSearch={setSearch} searchLabel="Search schools"
      filter={{ label: "Level", value: level, onChange: setLevel, options: [{ value: "", label: "All levels" }, { value: "primary", label: "Primary" }, { value: "secondary", label: "Secondary" }] }}
      action={{ label: "Enroll school", onClick: () => setEnrolling(true) }}
    >
      {message && <p className="notice" role="status">{message}</p>}
      {schools.data?.length > 0 && <Totals schools={schools.data} />}
      <DataList
        label="Schools" rows={rows} error={schools.error} onRetry={schools.reload}
        emptyTitle={schools.data?.length ? "No schools match" : "No schools yet"}
        emptyHint={schools.data?.length ? "Change the search or filter." : "Use Enroll school to add the first one."}
        selectedKey={managing}
        columns={[
          { key: "name", label: "School" },
          { key: "level", label: "Level", render: (s) => cycles(s) || titleCase(s.level) },
          { key: "student_count", label: "Students", render: (s) => s.student_count ?? "—" },
          { key: "plan", label: "Plan", render: (s) => titleCase(s.plan || "basic_trial") },
          { key: "status", label: "Status", render: (s) => { if (s.disabled_at) return <Badge tone="danger">Disabled</Badge>; const st = subscriptionSummary(s); return <Badge tone={st.tone}>{st.label}</Badge> } },
        ]}
        actions={(s) => <button type="button" className="btn btn--small btn--ghost" aria-label={`Manage ${s.name}`} onClick={() => setManaging(s.id)}>Manage</button>}
      />
      {selected && <ManagePanel key={selected.id} school={selected} onClose={() => setManaging(null)} onChanged={schools.reload}
        onDeleted={(result) => { setManaging(null); setMessage(`Deleted ${result.deleted}.${result.backup ? ` Final backup, kept ${result.keep_days} days: ${result.backup}` : ""}`); schools.reload() }} />}
      {enrolling && <EnrollPanel onClose={() => setEnrolling(false)} onEnrolled={(text) => { setMessage(text); schools.reload() }} />}
    </Page>
  )
}
