import assert from 'node:assert/strict'
import { pathToFileURL } from 'node:url'
import { join } from 'node:path'

const [entry, host] = process.argv.slice(2)
const { sync } = await import(pathToFileURL(entry))
const checkout = join(process.cwd(), 'stage')
const flags = ['--host', host, '--scope', 'global']
const mapping = ['sync-map-set', ...flags, '--repo', 'https://example.invalid/synthetic/settings',
  '--branch', 'review/absent', '--targets', 'skills']
const plan = sync(mapping)
sync([...mapping, '--apply', plan.digest])
const pull = ['sync-pull', ...flags, '--checkout', checkout]
const attempted = []
// Control: the synthetic branch has one changed file. Even a valid preview digest
// must not allow an apply when the checkout check subsequently fails.
const preview = sync(pull, (dir, selected) => {
  assert.equal(dir, checkout)
  assert.equal(selected.branch, 'review/absent')
})
assert.deepEqual(preview.changes, [{ rel: 'skills/sample/SKILL.md', action: 'modify' }])
assert.throws(() => sync([...pull, '--apply', preview.digest], (dir, selected) => {
  assert.equal(dir, checkout)
  attempted.push(selected.branch)
  throw Error('Missing fixture branch')
}), /Missing fixture branch/)
assert.deepEqual(attempted, ['review/absent'])
const remaining = sync(['sync-map-list', ...flags])
assert.equal(remaining.branch, attempted[0])
console.log(JSON.stringify({ attempted, branch: remaining.branch, preview: preview.changes }))
