import { applyScreens, applyWebUpdate, checkForUpdates, installApk } from "@edulink/config/updates"
import Page from "../components/Page.jsx"
import { useUpdates } from "./Updates.jsx"

const BUILD = typeof __BUILD_LABEL__ === "string" ? __BUILD_LABEL__ : "local"

export default function AppCenter() {
  const state = useUpdates()
  const busy = state.phase !== "idle"
  const nothingNew = !state.webReady && !state.screens && !state.apk
  const runningAs = state.native ? "Android app"
    : window.matchMedia?.("(display-mode: standalone)").matches ? "Installed web app" : "Web browser"

  return (
    <Page title="App Center" subtitle="Your version and any updates.">
      <article className="card">
        <span>Running as: <strong>{runningAs}</strong></span>
        {state.native
          ? <span>App build {state.installed?.nativeCode ?? "…"} · screens {state.installed?.screens ?? "…"}</span>
          : <span>Version {BUILD}</span>}
        {state.checkedAt && <span className="muted">Last checked {state.checkedAt.toLocaleTimeString()}</span>}
        <p role="status" className="muted">{state.phase === "checking" ? "Checking for updates…" : nothingNew && state.checkedAt ? "You have the latest version." : ""}</p>
        {state.error && <p className="auth-error" role="alert">{state.error}</p>}
        <div className="row">
          <button type="button" className="btn btn--ghost" disabled={busy} onClick={() => void checkForUpdates({ manual: true })}>Check for updates</button>
        </div>
      </article>
      {state.webReady && (
        <article className="card">
          <strong>A new version is ready</strong>
          <span className="muted">The page reloads once.</span>
          <div className="row"><button type="button" className="btn" disabled={busy} onClick={applyWebUpdate}>Update now</button></div>
        </article>
      )}
      {state.screens && (
        <article className="card">
          <strong>Screens {state.screens} are ready</strong>
          <span className="muted">Already downloaded. No reinstall needed.</span>
          <div className="row"><button type="button" className="btn" disabled={busy} onClick={() => void applyScreens()}>Update now</button></div>
        </article>
      )}
      {state.apk && (
        <article className="card">
          <strong>App version {state.apk.version}</strong>
          <span className="muted">Android asks you to confirm the install.</span>
          {state.phase === "downloading" && <progress value={state.progress} max={100} aria-label="Download progress" />}
          <div className="row"><button type="button" className="btn" disabled={busy} onClick={() => void installApk()}>Download and install</button></div>
        </article>
      )}
    </Page>
  )
}
