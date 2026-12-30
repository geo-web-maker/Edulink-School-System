import { useEffect, useState } from "react"
import { api } from "../../lib/api"

export default function SchoolDomains() {
  const [domain, setDomain] = useState("")
  const [data, setData] = useState(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState("")

  const refresh = async () => {
    try { setData(await api("/api/admin/domains")) }
    catch (error) { setMessage(error.message || "Could not load school domains.") }
  }

  useEffect(() => { void refresh() }, [])

  const submit = async (event) => {
    event.preventDefault()
    setBusy(true)
    setMessage("")
    try {
      const next = await api("/api/admin/domains", {
        method: "POST",
        body: JSON.stringify({ root_domain: domain.trim() || null }),
      })
      setData(next)
      setMessage(next.status === "using_edulink_domain" ? "EduLink-managed school domains are active." : "DNS instructions generated. Add the records, then verify them here.")
    } catch (error) {
      setMessage(error.message || "Could not save the domain.")
    } finally { setBusy(false) }
  }

  const verify = async () => {
    setBusy(true)
    setMessage("")
    try {
      const result = await api("/api/admin/domains/verify", { method: "POST" })
      setMessage(result.status === "verified" ? "All four domains have been verified." : `DNS is still pending: ${(result.missing_records || []).join(", ")}`)
      await refresh()
    } catch (error) {
      setMessage(error.message || "DNS verification could not be completed.")
    } finally { setBusy(false) }
  }

  const records = data?.dns_records
  const fallback = data?.fallback_domains || data?.domains

  return (
    <section>
      <h2 className="page-title">School domains</h2>
      <p className="muted">Use the EduLink-managed fallback domains or connect a domain owned by the school. The API host determines the tenant; a login form cannot switch schools.</p>
      <form className="note-form__row" onSubmit={submit}>
        <input aria-label="School root domain" placeholder="school.example.org (leave blank for EduLink domain)" value={domain} onChange={(event) => setDomain(event.target.value)} />
        <button className="btn" disabled={busy}>{busy ? "Saving…" : "Save domain"}</button>
      </form>
      {message && <p className="muted" role="status">{message}</p>}
      {fallback && (
        <article className="skeleton-card" style={{ background: "var(--surface)", marginTop: "1rem" }}>
          <strong>EduLink-managed domains</strong>
          {Object.entries(fallback).map(([kind, value]) => <p key={kind}><span className="muted">{kind}: </span><code>{value}</code></p>)}
          <p className="muted">These are the fallback hostnames. Your organisation does not need to manage DNS for them.</p>
        </article>
      )}
      {records && (
        <article className="skeleton-card" style={{ background: "var(--surface)", marginTop: "1rem" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "1rem" }}>
            <strong>DNS verification</strong><span className="muted">{data.status}</span>
          </div>
          <p><strong>TXT record</strong></p>
          <p><code>{records.txt.name}</code> → <code>{records.txt.value}</code></p>
          <p><strong>CNAME records</strong></p>
          {records.cnames.map((record) => <p key={record.name}><code>{record.name}</code> → <code>{record.value}</code></p>)}
          <button className="btn btn--small" disabled={busy} onClick={verify}>Verify DNS records</button>
        </article>
      )}
    </section>
  )
}
