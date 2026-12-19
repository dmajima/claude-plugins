// Verify published commands including ambiguous short names on both catalogues.
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { repo } from '../wave0/sandbox.mjs'

const script = join(repo, 'plugins/skill-router/references/scripts/suggest.mjs')
const table = readFileSync(join(repo, '.agent/references/commands.md'), 'utf8')
const commands = table.split(/\r?\n/).filter(line => line.startsWith('| `/'))
assert.equal(commands.length, 57)
for (const host of ['claude', 'codex']) {
  for (const line of commands) {
    const [, source, target] = line.split('|')
    const input = source.split(':').at(-1).split('`')[0]
    const expected = target.trim().slice(2).split(/[ `]/)[0]
    const response = execFileSync(process.execPath, [script, '--root', repo, '--host', host], {
      encoding: 'utf8', input, cwd: repo, windowsHide: true
    })
    const { candidates } = JSON.parse(response)
    assert.ok(candidates.some(row => row.id === expected && row.byAlias === 1), host + ' ' + line)
    assert.equal(candidates[0].byAlias, 1)
  }
  console.log('PASS command aliases and corresponding public skills', host, commands.length)
}
