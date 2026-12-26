// ハーネスの試験の案件。1 つ以上のコミットがあり、骨格はまだ無い。計画では何も書かず、適用で書いたものが計画と同じことを、作るたびに確かめる。
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { mkdirSync } from 'node:fs'
import { join } from 'node:path'
import { files, forward, notice, open } from './lib.mjs'
import { bash, plugin, sandbox } from './place.mjs'

export const home = sandbox('harness-')
// PowerShell, which Codex starts on Windows, keeps files of its own in the home folder, so the notices get another one.
const account = sandbox('harness-hooks-')
export const { state } = files
export const local = '.agent/.local/'
export const rule = '/' + local
export const entries = { codex: ['AGENTS.md'], claude: ['CLAUDE.md'], both: ['AGENTS.md', 'CLAUDE.md'] }
let count = 0
// 1 つ以上のコミットがある案件。骨格はまだ無い。
export function project(contents = {}, name = '検証 repo') {
  const root = join(home, `${++count} ${name}`)
  mkdirSync(root)
  const made = open(root, home)
  made.git('init', '-q', '-b', 'example')
  for (const [file, body] of Object.entries({ 'source.txt': 'initial', ...contents })) made.put(file, body)
  made.commit('starting point')
  // init の計画と適用。計画では何も書かず、適用で書いたものが計画と同じことを、いつも確かめる。
  made.init = (args = ['--host', 'both'], fail) => {
    const before = made.tree()
    const plan = made.harness(['init', ...args], fail)
    assert.deepEqual(made.tree(), before, '計画で何かが書かれた')
    if (fail) { made.harness(['init', ...args, '--apply'], fail); assert.deepEqual(made.tree(), before, '断ったのに何かが書かれた'); return plan }
    assert.equal(plan.mode, 'preview')
    const done = made.harness(['init', ...args, '--apply'])
    assert.deepEqual([done.mode, done.files], ['apply', plan.files])
    const after = made.tree()
    assert.deepEqual([...new Set([...Object.keys(before), ...Object.keys(after)])].filter(path => before[path] !== after[path]).sort(), [...plan.files].sort())
    return { plan, done }
  }
  return made
}
export const validate = (made, ...args) => spawnSync(bash, ['--noprofile', '--norc', forward(join(plugin, 'scripts/validate/validate_harness.sh')), ...args, '.'],
  { ...made.options, cwd: made.root })
export const passes = (made, ...args) => { const { status, stdout, stderr } = validate(made, ...args); assert.equal(status, 0, stdout + stderr); assert.match(stdout, /全項目合格/) }
export const told = (made, host) => notice({ root: made.root, env: { HOME: account } }, host)
