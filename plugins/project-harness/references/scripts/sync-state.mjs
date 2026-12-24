// The Git baseline of the project's harness (.agent/references/.sync-state.json). It is only read here.
import { assert } from './project-files.mjs'

export const stateFile = '.agent/references/.sync-state.json'
// The version of structure-spec.md that a new harness gets, and those that can be used as they are.
export const specVersion = '2.1'
const accepted = ['2.0', '2.1']
const steps = '. Nothing was changed. The recovery steps are in section 1 of references/sync-spec.md'
const shown = value => JSON.stringify(String(value).slice(0, 40))

export function parseState(text) {
  let data
  try { data = JSON.parse(text.replace(/^\uFEFF/, '')) } catch (error) {
    throw Error('Invalid sync state JSON: ' + error.message.slice(0, 200) + steps)
  }
  assert(data && typeof data === 'object' && !Array.isArray(data), 'Invalid sync state JSON: not an object' + steps)
  const { harness_spec_version: version, last_synced_commit: baseline, threshold_commits: threshold } = data
  assert(accepted.includes(version), 'Review harness version before migration: found ' + shown(version) +
    ', and this plugin reads ' + accepted.join(' and ') + steps + ', and those for another version in section 5')
  assert(typeof baseline === 'string' && /^[a-f0-9]{40}$/i.test(baseline), 'Invalid sync SHA' + steps)
  assert(Number.isInteger(threshold) && threshold > 0 && threshold < 1e9, 'Invalid threshold' + steps)
  return { version, baseline, threshold }
}

export function checkBaseline(git, baseline, head) {
  assert(git.ask('', 'merge-base', '--is-ancestor', baseline, head).status === 0,
    'Unreachable baseline: audit before changing sync state' + steps)
}
