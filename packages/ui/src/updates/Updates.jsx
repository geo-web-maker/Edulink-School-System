import { useEffect, useState, useSyncExternalStore } from "react"
import { applyScreens, applyWebUpdate, getUpdateState, installApk, startUpdates, subscribeUpdates } from "@edulink/config/updates"
import { ClientUpdateNotice } from "../ClientUpdateNotice.jsx"

export const useUpdates = () => useSyncExternalStore(subscribeUpdates, getUpdateState, getUpdateState)

/** Mount once per app: starts the checks and shows a notice while the app is in use. */
export default function Updates({ app, apiBaseUrl, client }) {
  const state = useUpdates()
  const [dismissed, setDismissed] = useState("")
  useEffect(() => { startUpdates({ app, apiBaseUrl: () => apiBaseUrl, client }) }, [app, apiBaseUrl, client])

  const offer = state.apk ? { id: `apk-${state.apk.version}`, text: `Version ${state.apk.version} of the app is ready to install.`, label: "Update app", run: installApk }
    : state.screens ? { id: `screens-${state.screens}`, text: "An update is ready.", label: "Update now", run: applyScreens }
    : state.webReady ? { id: "web", text: "A new version of EduLink is available.", label: "Update now", run: applyWebUpdate }
    : null
  const busy = state.phase === "downloading" || state.phase === "installing"

  return (
    <>
      <ClientUpdateNotice />
      {offer && dismissed !== offer.id && (
        <aside className="update-notice" role="status" aria-label="Update available">
          <span>
            {state.phase === "downloading" ? `Downloading… ${state.progress}%`
              : state.phase === "installing" ? "Updating…"
              : state.error || offer.text}
          </span>
          {!busy && (
            <div className="update-notice__actions">
              <button type="button" className="btn btn--small" onClick={() => void offer.run()}>{offer.label}</button>
              <button type="button" className="btn btn--small btn--ghost" onClick={() => setDismissed(offer.id)}>Later</button>
            </div>
          )}
        </aside>
      )}
    </>
  )
}
