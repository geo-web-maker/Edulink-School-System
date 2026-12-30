import test from "node:test"
import assert from "node:assert/strict"
import { createSyncEngine } from "../src/engine.js"

class FakePendingWrites {
  constructor() {
    this.rows = []
    this.nextId = 1
  }

  async add(row) {
    const localId = this.nextId++
    this.rows.push({ ...row, localId })
    return localId
  }

  orderBy() {
    return {
      toArray: async () => [...this.rows].sort((a, b) => a.createdAt.localeCompare(b.createdAt)),
    }
  }

  async delete(localId) {
    this.rows = this.rows.filter((row) => row.localId !== localId)
  }

  async count() {
    return this.rows.length
  }

  where(field) {
    return {
      equals: (value) => ({
        count: async () => this.rows.filter((row) => row[field] === value).length,
      }),
    }
  }
}

function fakeDatabase() {
  return { pendingWrites: new FakePendingWrites() }
}

test("a queue drain pins requests to the original account and preserves remaining writes after a switch", async () => {
  const originalNavigator = globalThis.navigator
  Object.defineProperty(globalThis, "navigator", { value: { onLine: false }, configurable: true })
  let token = "parent-session-A"
  let activeDatabase = fakeDatabase()
  const databaseA = activeDatabase
  const databaseB = fakeDatabase()
  const seenAuthorizations = []
  let requests = 0

  const apiClient = {
    getToken: () => token,
    api: async (_endpoint, options) => {
      seenAuthorizations.push(options.headers.Authorization)
      requests += 1
      // Simulate the user signing out and another account signing in while
      // the first request is in flight.
      token = "parent-session-B"
      activeDatabase = databaseB
      return { ok: true }
    },
  }
  const engine = createSyncEngine(apiClient, () => activeDatabase)

  await engine.queueWrite({ endpoint: "/api/notes/1", body: { value: "first" }, entityType: "note" })
  await engine.queueWrite({ endpoint: "/api/notes/2", body: { value: "second" }, entityType: "note" })

  // Keep the database stable while initially queueing. The current DB is
  // changed by the API mock only after the first request starts.
  activeDatabase = databaseA
  Object.defineProperty(globalThis, "navigator", { value: { onLine: true }, configurable: true })
  await engine.drainQueue()
  if (originalNavigator) Object.defineProperty(globalThis, "navigator", { value: originalNavigator, configurable: true })
  else delete globalThis.navigator

  assert.equal(requests, 1, "the second write must not run after the account switch")
  assert.deepEqual(seenAuthorizations, ["Bearer parent-session-A"])
  assert.equal(await databaseA.pendingWrites.count(), 1, "the remaining old-account write stays queued")
  assert.equal(await databaseB.pendingWrites.count(), 0, "the new account's queue is untouched")
})

test("offline writes cannot be queued without an authenticated session", async () => {
  const engine = createSyncEngine({ getToken: () => null, api: async () => ({}) }, fakeDatabase())
  await assert.rejects(
    engine.queueWrite({ endpoint: "/api/notes", body: { value: "draft" } }),
    /Sign in before queueing offline changes/,
  )
})
