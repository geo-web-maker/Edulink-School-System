/** Fail-closed release gate shared by Android and web-bundle release workflows. */
import { spawnSync } from "node:child_process"

const commands = [
  ["python", ["-m", "pytest", "-q", "backend/tests", "scripts/tests"]],
  ["npm", ["run", "test:ui"]],
  ["npm", ["run", "test:phase2"]],
  ["npm", ["run", "build"]],
  ["npm", ["run", "test:e2e"]],
]

for (const [command, args] of commands) {
  process.stdout.write(`\n> ${command} ${args.join(" ")}\n`)
  const result = spawnSync(command, args, { stdio: "inherit", shell: process.platform === "win32" })
  if (result.error) {
    console.error(`Release gate could not start ${command}: ${result.error.message}`)
    process.exit(1)
  }
  if (result.status !== 0) {
    console.error(`Release gate stopped: ${command} ${args.join(" ")} failed`)
    process.exit(result.status || 1)
  }
}

console.log("EduLink release gate passed. No release artifact was published by this script.")
