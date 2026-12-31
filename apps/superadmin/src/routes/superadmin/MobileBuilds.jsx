import { useState } from "react"
import { Badge, DataList, Page, SidePanel, formatBytes, matchesSearch, useLoad } from "@edulink/ui"
import { api } from "../../lib/api.js"

const TONES = { succeeded: "approved", failed: "danger", running: "submitted", queued: "submitted" }

export default function SuperadminMobileBuilds() {
  const builds = useLoad(async () => {
    const [{ items }, schools] = await Promise.all([
      api("/api/superadmin/mobile-builds"),
      api("/api/superadmin/schools").then((d) => d.schools).catch(() => []),
    ])
    const names = new Map(schools.map((s) => [s.id, s.name]))
    return (items || []).map((b) => ({ ...b, school: names.get(b.school_id) || `School ${b.school_id}` }))
  }, [])
  const [search, setSearch] = useState("")
  const [status, setStatus] = useState("")
  const [openId, setOpenId] = useState(null)
  const rows = builds.data?.filter((b) => (!status || b.status === status) && matchesSearch(b, search, ["school", "version"]))
  const open = builds.data?.find((b) => b.id === openId)

  return (
    <Page title="Mobile builds" subtitle="Signed APK builds across all schools. School owners request them from their own Mobile apps page."
      search={search} onSearch={setSearch} searchLabel="Search builds"
      filter={{ label: "Status", value: status, onChange: setStatus, options: [{ value: "", label: "All statuses" }, ...["queued", "running", "succeeded", "failed"].map((v) => ({ value: v, label: v }))] }}
      action={{ label: "Refresh", onClick: builds.reload }}>
      <DataList label="Mobile builds" rows={rows} error={builds.error} onRetry={builds.reload} emptyTitle="No builds to show" columns={[
        { key: "school", label: "School" },
        { key: "app", label: "App" },
        { key: "version", label: "Version" },
        { key: "status", label: "Status", render: (b) => <Badge tone={TONES[b.status]}>{b.status}</Badge> },
      ]} actions={(b) => <>
        <button type="button" className="btn btn--small btn--ghost" aria-label={`Details of build ${b.id}`} onClick={() => setOpenId(b.id)}>Details</button>
        {b.download_url && <a className="btn btn--small" href={b.download_url} target="_blank" rel="noreferrer">Download</a>}
      </>} />
      {open && <SidePanel title={`${open.school} · ${open.version}`} onClose={() => setOpenId(null)}>
        <span>Build #{open.id} · version code {open.version_code}</span>
        <span>APK size: {formatBytes(open.size_bytes)}</span>
        {open.certificate_fingerprint && <><strong>Certificate</strong><span className="mono">{open.certificate_fingerprint}</span></>}
        {open.sha256 && <><strong>SHA-256</strong><span className="mono">{open.sha256}</span></>}
        {open.failure_reason && <p className="auth-error">{open.failure_reason}</p>}
      </SidePanel>}
    </Page>
  )
}
