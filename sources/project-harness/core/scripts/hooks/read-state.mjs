// SessionStart only. Emit two validated words for Bash without exposing raw state.
import { readFileSync } from 'node:fs'

try {
  const raw = readFileSync(0)
  const state = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(raw))
  const sha = state?.last_synced_commit
  const value = state?.threshold_commits
  if (typeof sha !== 'string' || !/^[0-9a-f]{7,40}$/i.test(sha)) process.exit(1)
  const threshold = Number.isInteger(value) && value >= 1 && value < 1e9 ? value : 10
  process.stdout.write(sha + ' ' + threshold)
} catch {
  process.exitCode = 1
}
