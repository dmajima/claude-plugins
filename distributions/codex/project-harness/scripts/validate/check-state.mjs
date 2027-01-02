// For validate_harness.sh. Checks the sync state on standard input like harness.mjs does, and prints what is wrong.
import { readFileSync } from 'node:fs'
import { parseState } from '../sync-state.mjs'

try { parseState(new TextDecoder('utf-8', { fatal: true }).decode(readFileSync(0))) } catch (error) {
  console.log(error instanceof TypeError ? 'Not UTF-8' : error.message)
  process.exitCode = 1
}
