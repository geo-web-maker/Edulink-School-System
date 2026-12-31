import { useEffect, useState } from "react"
import {
  Badge, Card, DataList, DEFAULT_PRESET, Form, FormPanel, Page, Sections, SETTING_LABELS, SidePanel, TERMS, errorMessage,
  matchesSearch, parseSettings, previewScore, shortDate, useAction, useLoad, validateDraft, weightTotal,
} from "@edulink/ui"
import { api } from "../../lib/api.js"

const send = (path, method, body) => api(path, { method, body: body === undefined ? undefined : JSON.stringify(body) })
const LEVELS = [{ value: "primary", label: "Primary" }, { value: "o_level", label: "O-level" }, { value: "a_level", label: "A-level" }]
const SCOPE_TYPES = [{ value: "school", label: "Whole school" }, { value: "level", label: "A level" }, { value: "class", label: "One class" }]
const scopeFields = (show) => [
  { name: "scope_type", label: "Scope", type: "select", options: SCOPE_TYPES, value: "school", required: true },
  { name: "level", label: "Level", type: "select", options: LEVELS, required: true, show: (v) => v.scope_type === "level" },
  { name: "class_name", label: "Class name", required: true, placeholder: "S4", show: (v) => v.scope_type === "class" },
]
const toScope = (v) => ({ scope_type: v.scope_type, scope_value: v.scope_type === "level" ? v.level : v.scope_type === "class" ? v.class_name.trim() : null })
const termFields = [
  { name: "term", label: "Term", type: "select", options: TERMS, placeholder: "Every term" },
  { name: "year", label: "Year", type: "number", min: 2000, max: 2100 },
]
const scopeLabel = (p) => (p.scope_type === "school" ? "Whole school" : p.scope_value)

/** Only rows the server accepts: numeric fields as numbers. */
function clean(data) {
  const out = { ...data }
  if (out.components) out.components = out.components.map((c) => ({ ...c, max_score: Number(c.max_score), weight_percent: Number(c.weight_percent), standalone: Boolean(c.standalone) }))
  if (out.bands) out.bands = out.bands.map((b) => ({ ...b, min_percent: Number(b.min_percent), max_percent: Number(b.max_percent) }))
  if ("pass_mark" in out) out.pass_mark = Number(out.pass_mark)
  return out
}

function RowsEditor({ caption, rows, columns, blank, onChange }) {
  const set = (i, key, value) => onChange(rows.map((row, j) => (i === j ? { ...row, [key]: value } : row)))
  return (
    <>
      <table className="data-table data-list" aria-label={caption}>
        <thead><tr>{columns.map((c) => <th key={c.key}>{c.label}</th>)}<th><span className="sr-only">Remove</span></th></tr></thead>
        <tbody>{rows.map((row, i) => (
          <tr key={i}>
            {columns.map((c) => <td key={c.key} data-label={c.label}>
              {c.type === "checkbox"
                ? <input type="checkbox" aria-label={`${c.label}, row ${i + 1}`} checked={c.invert ? !row[c.key] : Boolean(row[c.key])} onChange={(e) => set(i, c.key, c.invert ? !e.target.checked : e.target.checked)} />
                : <input type={c.type || "text"} aria-label={`${c.label}, row ${i + 1}`} value={row[c.key] ?? ""} style={c.type === "number" ? { width: 90 } : undefined} onChange={(e) => set(i, c.key, e.target.value)} />}
            </td>)}
            <td className="data-list__actions"><button type="button" className="btn btn--small btn--ghost" aria-label={`Remove row ${i + 1} from ${caption}`} onClick={() => onChange(rows.filter((_, j) => j !== i))}>Remove</button></td>
          </tr>
        ))}</tbody>
      </table>
      <div><button type="button" className="btn btn--small btn--ghost" onClick={() => onChange([...rows, { ...blank }])}>Add row</button></div>
    </>
  )
}

function Editor({ draft, onChange, jsonText, onJsonText, mode, onMode }) {
  const set = (key, value) => onChange({ ...draft, [key]: value })
  const parsed = parseSettings(jsonText)
  return (
    <>
      <Sections label="Editor type" value={mode} onChange={onMode} items={[{ value: "visual", label: "Visual editor" }, { value: "json", label: "JSON" }]} />
      {mode === "json" ? (
        <label className="field">
          <span>Settings (JSON)</span>
          <textarea className="code" rows={20} spellCheck="false" value={jsonText} onChange={(e) => onJsonText(e.target.value)} />
          {parsed.error && <span className="auth-error" role="alert">{parsed.error}</span>}
        </label>
      ) : (
        <>
          <h3>What makes up the mark</h3>
          <RowsEditor caption="Components" rows={draft.components || []} onChange={(rows) => set("components", rows)}
            blank={{ name: "", max_score: 100, weight_percent: 0, standalone: false }}
            columns={[{ key: "name", label: "Component" }, { key: "max_score", label: "Out of", type: "number" }, { key: "weight_percent", label: "Weight %", type: "number" }, { key: "standalone", label: "In grade", type: "checkbox", invert: true }]} />
          <span className="muted">Weights total {weightTotal(draft.components)}%</span>
          <h3>Grade bands</h3>
          <RowsEditor caption="Grade bands" rows={draft.bands || []} onChange={(rows) => set("bands", rows)}
            blank={{ label: "", min_percent: 0, max_percent: 0 }}
            columns={[{ key: "label", label: "Grade" }, { key: "min_percent", label: "From", type: "number" }, { key: "max_percent", label: "To", type: "number" }]} />
          <div className="filters">
            <label className="field"><span>Pass mark</span><input type="number" min="0" max="100" value={draft.pass_mark ?? ""} onChange={(e) => set("pass_mark", e.target.value)} /></label>
            <label className="field"><span>Outcome type</span>
              <select value={draft.outcome_type || "letter"} onChange={(e) => set("outcome_type", e.target.value)}><option value="letter">Letter</option><option value="points">Points</option><option value="division">Division</option></select>
            </label>
            <label className="field"><span>Decimal places</span>
              <select value={draft.rounding?.decimals ?? 0} onChange={(e) => set("rounding", { decimals: Number(e.target.value), method: "half_up" })}><option>0</option><option>1</option><option>2</option></select>
            </label>
          </div>
        </>
      )}
    </>
  )
}

function ScorePreview({ draft }) {
  const [scores, setScores] = useState({})
  const components = (draft.components || []).filter((c) => !c.standalone && c.name)
  const result = previewScore(draft, scores)
  return (
    <Card title="Try a score">
      {components.length === 0 && <span className="muted">Add a component to test a score.</span>}
      {components.map((c) => (
        <label className="field" key={c.name}><span>{c.name} (out of {c.max_score})</span>
          <input type="number" min="0" max={c.max_score} value={scores[c.name] ?? ""} onChange={(e) => setScores({ ...scores, [c.name]: e.target.value })} />
        </label>
      ))}
      <div className="score" role="status">{result ? `${result.percent}% · ${result.grade ?? "No band"}` : "—"}</div>
      <span className="muted">Uses the settings on screen, including unsaved changes.</span>
    </Card>
  )
}

function ApplyPanel({ preset, schools, onClose, onApplied }) {
  const [review, setReview] = useState(null)
  const nameOf = (id) => schools.find((s) => s.id === id)?.name || `School ${id}`
  const toBody = (v) => ({
    school_ids: v.school_ids, scopes: [toScope(v)], term: v.term || null, year: v.year, force: v.force, reason: v.reason.trim(),
  })
  return (
    <SidePanel title={review ? "Review changes" : `Apply ${preset.name}`} onClose={onClose}>
      <div hidden={Boolean(review)}>
        <Form submitLabel="Review changes" fields={[
          { name: "school_ids", label: "Schools", type: "checks", options: schools.map((s) => ({ value: s.id, label: s.name })) },
          ...scopeFields(), ...termFields,
          { name: "force", label: "Apply even if results were already released", type: "checkbox" },
          { name: "reason", label: "Reason", type: "textarea", rows: 3, hint: "Required for schools with released results." },
        ]} onSubmit={async (v) => {
          if (!v.school_ids.length) throw new Error("Choose at least one school.")
          const body = toBody(v)
          const result = await send(`/api/superadmin/grading/presets/${preset.id}/apply?dry_run=true`, "POST", body)
          setReview({ body, changes: result.changes })
        }} />
      </div>
      {review && <>
        <DataList label="Planned changes" rows={review.changes} rowKey={(c) => `${c.school_id}:${c.scope_type}:${c.scope_value}`} columns={[
          { key: "school_id", label: "School", render: (c) => nameOf(c.school_id) },
          { key: "scope", label: "Scope", render: scopeLabel },
          { key: "existing", label: "Change", render: (c) => (c.existing_profile_id ? "Update profile" : "New profile") },
          { key: "keys", label: "Settings", render: (c) => c.keys.map((k) => SETTING_LABELS[k] || k).join(", ") },
        ]} />
        <Form submitLabel="Apply preset" fields={[]} onSubmit={() => send(`/api/superadmin/grading/presets/${preset.id}/apply`, "POST", review.body)}
          onDone={(result) => { onApplied(`Applied to ${result.applied} profile(s).`); onClose() }} />
        <button type="button" className="btn btn--ghost" onClick={() => setReview(null)}>Back</button>
      </>}
    </SidePanel>
  )
}

function PresetWorkspace({ presets, schools, search, selected, onSelect, onSaved }) {
  const [draft, setDraft] = useState(selected.data)
  const [name, setName] = useState(selected.name)
  const [description, setDescription] = useState(selected.description || "")
  const [mode, setMode] = useState("visual")
  const [jsonText, setJsonText] = useState(() => JSON.stringify(selected.data, null, 2))
  const [dirty, setDirty] = useState(!selected.id)
  const [applying, setApplying] = useState(false)
  const action = useAction()

  const change = (next) => { setDraft(next); setJsonText(JSON.stringify(next, null, 2)); setDirty(true) }
  const changeJson = (text) => {
    setJsonText(text)
    setDirty(true)
    const parsed = parseSettings(text)
    if (parsed.data) setDraft(parsed.data)
  }
  const jsonError = mode === "json" ? parseSettings(jsonText).error : null
  const problems = jsonError ? [jsonError] : validateDraft(draft)

  const save = () => action.run(async () => {
    if (!name.trim()) throw new Error("Give the preset a name.")
    const body = { name: name.trim(), description, data: clean(draft) }
    const saved = selected.id
      ? await send(`/api/superadmin/grading/presets/${selected.id}`, "PUT", body)
      : await send("/api/superadmin/grading/presets", "POST", body)
    setDirty(false)
    onSaved(saved.id)
  }, "Preset saved.")

  const remove = () => {
    if (!window.confirm(`Delete the preset "${selected.name}"? Profiles already applied keep their settings.`)) return
    action.run(async () => { await send(`/api/superadmin/grading/presets/${selected.id}`, "DELETE"); onSaved(null) })
  }

  return (
    <div className="columns">
      <Card title="Presets">
        {presets.filter((p) => matchesSearch(p, search, ["name", "description"])).map((p) => (
          <button key={p.id} type="button" className={`btn${p.id === selected.id ? "" : " btn--ghost"}`} aria-pressed={p.id === selected.id} onClick={() => onSelect(p.id)}>{p.name}</button>
        ))}
        {!presets.length && <span className="muted">No presets yet.</span>}
      </Card>
      <Card title={selected.id ? "Edit preset" : "New preset"} actions={<Badge tone={dirty ? "submitted" : "approved"}>{dirty ? "Unsaved changes" : "Saved"}</Badge>}>
        <label className="field"><span>Name</span><input value={name} onChange={(e) => { setName(e.target.value); setDirty(true) }} /></label>
        <label className="field"><span>Description</span><input value={description} onChange={(e) => { setDescription(e.target.value); setDirty(true) }} /></label>
        <Editor draft={draft} onChange={change} jsonText={jsonText} onJsonText={changeJson} mode={mode} onMode={setMode} />
        {problems.length > 0 && <ul className="auth-error" aria-label="Problems">{problems.map((p) => <li key={p}>{p}</li>)}</ul>}
        {action.notice}
        <div className="row">
          <button type="button" className="btn" disabled={action.busy || problems.length > 0} onClick={save}>Save preset</button>
          {selected.id && <button type="button" className="btn btn--ghost" disabled={action.busy} onClick={remove}>Delete preset</button>}
        </div>
      </Card>
      <div className="page">
        <ScorePreview draft={draft} />
        <Card title="Apply to schools">
          <span className="muted">{dirty ? "Save the preset first." : "Choose schools and scope, then review before applying."}</span>
          <button type="button" className="btn" disabled={dirty || !selected.id} onClick={() => setApplying(true)}>Apply to schools</button>
        </Card>
      </div>
      {applying && <ApplyPanel preset={selected} schools={schools} onClose={() => setApplying(false)} onApplied={(text) => action.run(async () => null, text)} />}
    </div>
  )
}

function ProfilePanel({ school, profile, onClose, onSaved }) {
  const initial = profile?.data && Object.keys(profile.data).length ? profile.data : DEFAULT_PRESET
  const [draft, setDraft] = useState(initial)
  const [mode, setMode] = useState("visual")
  const [jsonText, setJsonText] = useState(() => JSON.stringify(initial, null, 2))
  const change = (next) => { setDraft(next); setJsonText(JSON.stringify(next, null, 2)) }
  const changeJson = (text) => { setJsonText(text); const p = parseSettings(text); if (p.data) setDraft(p.data) }
  const jsonError = mode === "json" ? parseSettings(jsonText).error : null
  const problems = jsonError ? [jsonError] : validateDraft(draft)
  const scope = profile ? [] : [...scopeFields(), ...termFields]
  return (
    <SidePanel title={profile ? `Profile: ${scopeLabel(profile)}` : `New profile for ${school.name}`} onClose={onClose}>
      <Editor draft={draft} onChange={change} jsonText={jsonText} onJsonText={changeJson} mode={mode} onMode={setMode} />
      {problems.length > 0 && <ul className="auth-error">{problems.map((p) => <li key={p}>{p}</li>)}</ul>}
      <Form submitLabel="Save profile" fields={[...scope, { name: "reason", label: "Reason", type: "textarea", rows: 3, hint: "Required if this school has released results." }]}
        onSubmit={(v) => {
          if (problems.length) throw new Error(problems[0])
          const where = profile
            ? { scope_type: profile.scope_type, scope_value: profile.scope_value, term: profile.term, year: profile.year }
            : { ...toScope(v), term: v.term || null, year: v.year }
          return send(`/api/superadmin/schools/${school.id}/grading/profile`, "PUT", { ...where, set: clean(draft), reason: v.reason.trim() })
        }}
        onDone={() => { onSaved(); onClose() }} />
    </SidePanel>
  )
}

function SchoolGrading({ school }) {
  const base = `/api/superadmin/schools/${school.id}/grading`
  const grading = useLoad(() => api(base), [school.id])
  const history = useLoad(() => api(`${base}/history`).then((d) => d.history), [school.id])
  const [view, setView] = useState("profiles")
  const [panel, setPanel] = useState(null)
  const action = useAction()
  const refresh = () => { grading.reload(); history.reload() }

  const revert = (row) => {
    if (!window.confirm(`Undo version ${row.version} of this profile?`)) return
    action.run(async () => {
      await send(`${base}/revert/${row.version}`, "POST", { profile_id: row.profile_id, reason: "Reverted from the grading console" })
      refresh()
    }, "Change undone.")
  }

  return (
    <div className="page">
      <Sections label="School grading" value={view} onChange={setView} items={[
        { value: "profiles", label: "Profiles" }, { value: "mirrors", label: "Mirror settings" }, { value: "history", label: "History" }, { value: "release", label: "Re-release results" },
      ]} />
      {action.notice}
      {view === "profiles" && <Card title="School profiles" actions={<button type="button" className="btn btn--small" onClick={() => setPanel({})}>New profile</button>}>
        <DataList label="School profiles" rows={grading.data?.profiles} error={grading.error} onRetry={grading.reload} emptyTitle="No profiles yet" columns={[
          { key: "scope", label: "Scope", render: scopeLabel },
          { key: "term", label: "Term", render: (p) => [p.term, p.year].filter(Boolean).join(" ") || "Every term" },
          { key: "version", label: "Version" },
          { key: "data", label: "Settings", render: (p) => Object.keys(p.data).map((k) => SETTING_LABELS[k] || k).join(", ") || "—" },
        ]} actions={(p) => <button type="button" className="btn btn--small btn--ghost" onClick={() => setPanel({ profile: p })}>Edit</button>} />
      </Card>}

      {view === "mirrors" && <Card title="What school admins can see" actions={<button type="button" className="btn btn--small" onClick={() => setPanel({ mirror: true })}>Set access</button>}>
        <span className="muted">Settings without a rule are hidden from the school.</span>
        <DataList label="Mirror settings" rows={grading.data?.mirrors} error={grading.error} emptyTitle="Everything is hidden" columns={[
          { key: "setting_key", label: "Setting", render: (m) => SETTING_LABELS[m.setting_key] || m.setting_key },
          { key: "scope", label: "Scope", render: scopeLabel },
          { key: "access", label: "Access" },
        ]} />
      </Card>}

      {view === "history" && <Card title="Change history">
        <DataList label="Grading history" rows={history.data} error={history.error} onRetry={history.reload} emptyTitle="No changes yet" columns={[
          { key: "at", label: "Date", render: (h) => shortDate(h.at) },
          { key: "setting_key", label: "Setting", render: (h) => SETTING_LABELS[h.setting_key] || h.setting_key },
          { key: "version", label: "Version" },
          { key: "actor_type", label: "By" },
          { key: "reason", label: "Reason", render: (h) => h.reason || "—" },
        ]} actions={(h) => h.setting_key !== "revert" && <button type="button" className="btn btn--small btn--ghost" disabled={action.busy} onClick={() => revert(h)}>Undo</button>} />
      </Card>}

      {view === "release" && <Card title="Re-release published results">
        <span className="muted">Recalculates already published results with the current grading profile. The reason is kept in the audit log.</span>
        <Form submitLabel="Re-release results" danger fields={[
          { name: "class_name", label: "Class", required: true, placeholder: "S4" },
          { name: "term", label: "Term", type: "select", options: TERMS, required: true },
          { name: "year", label: "Year", type: "number", required: true, value: String(new Date().getFullYear()) },
          { name: "reason", label: "Reason", type: "textarea", rows: 3, required: true, minLength: 8 },
        ]} onSubmit={async (v) => {
          if (!window.confirm(`Re-release ${v.class_name}, ${v.term} ${v.year}? Parents will see the new grades.`)) return false
          const query = new URLSearchParams({ class_name: v.class_name.trim(), term: v.term, year: String(v.year) })
          await send(`${base}/rerelease?${query}`, "POST", { reason: v.reason.trim() })
          return true
        }} onDone={(ok) => ok && action.run(async () => refresh(), "Results re-released.")} />
      </Card>}

      {panel && !panel.mirror && <ProfilePanel school={school} profile={panel.profile} onClose={() => setPanel(null)} onSaved={refresh} />}
      {panel?.mirror && <FormPanel title="Set admin access" onClose={() => setPanel(null)} onDone={refresh} fields={[
        { name: "settings", label: "Settings", type: "checks", options: Object.entries(SETTING_LABELS).map(([value, label]) => ({ value, label })) },
        ...scopeFields(),
        { name: "access", label: "Access", type: "select", required: true, value: "view", options: [{ value: "hidden", label: "Hidden" }, { value: "view", label: "Can view" }, { value: "edit", label: "Can edit" }] },
      ]} onSubmit={async (v) => {
        if (!v.settings.length) throw new Error("Choose at least one setting.")
        return send(`${base}/mirror`, "PUT", v.settings.map((key) => ({ ...toScope(v), setting_key: key, access: v.access })))
      }} />}
    </div>
  )
}

export default function Grading() {
  const presets = useLoad(() => api("/api/superadmin/grading/presets").then((d) => d.presets), [])
  const schools = useLoad(() => api("/api/superadmin/schools").then((d) => d.schools), [])
  const [search, setSearch] = useState("")
  const [schoolId, setSchoolId] = useState("")
  const [selectedId, setSelectedId] = useState(null)
  const list = presets.data
  const selected = selectedId === "new"
    ? { id: null, name: "", description: "", data: DEFAULT_PRESET }
    : list?.find((p) => p.id === selectedId) || list?.[0] || { id: null, name: "", description: "", data: DEFAULT_PRESET }
  const school = schools.data?.find((s) => String(s.id) === schoolId)

  useEffect(() => {
    if (selectedId === null && list?.length) setSelectedId(list[0].id)
  }, [list, selectedId])

  const saved = async (id) => { await presets.reload(); setSelectedId(id) }

  return (
    <Page
      title="Grading" subtitle={school ? `Profiles for ${school.name}` : "Shared presets. Edit, test, then apply."}
      search={search} onSearch={school ? undefined : setSearch} searchLabel="Search presets"
      filter={{ label: "Working on", value: schoolId, onChange: setSchoolId, options: [{ value: "", label: "Shared presets" }, ...(schools.data || []).map((s) => ({ value: String(s.id), label: s.name }))] }}
      action={school ? undefined : { label: "New preset", onClick: () => setSelectedId("new") }}
    >
      {schools.error && <p className="auth-error" role="alert">{errorMessage({ message: schools.error })}</p>}
      {school ? <SchoolGrading key={school.id} school={school} />
        : presets.error ? <p className="auth-error" role="alert">{presets.error}</p>
        : !list ? <p className="muted">Loading presets…</p>
        : <PresetWorkspace key={selected.id ?? "new"} presets={list} schools={schools.data || []} search={search} selected={selected} onSelect={setSelectedId} onSaved={saved} />}
    </Page>
  )
}
