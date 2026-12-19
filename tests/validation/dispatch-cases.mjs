// Offline dispatch only. Do not treat a model-boundary check as a behavioral verdict.
// node tests/parity/dispatch.mjs codex --cases [start] [count] [workers]
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { repo } from '../wave0/sandbox.mjs'
import { expand } from '../wave0/probe.mjs'

const hash = data => createHash('sha256').update(data).digest('hex')
const read = file => readFileSync(join(repo, file), 'utf8').replaceAll('\r\n', '\n')
export function scenarios() {
  const cases = []
  for (const item of readdirSync(join(repo, 'plugins'), { recursive: true })) {
    const file = 'plugins/' + item.replaceAll('\\', '/')
    if (!/^plugins\/[\w-]+\/(?:skills\/[\w-]+\/)?evals\/case-[\w-]+\.md$/.test(file)) continue
    const body = read(file)
    if (/^---\n(?:(?!\n---)[\s\S])*^runnable:\s*true\s*$/m.test(body)) continue
    const input = body.match(/^## 入力[^\n]*\n([\s\S]*?)(?=^## )/m)?.[1].trim()
    assert.ok(input, file)
    const [, name, sub, id] = file.split('/')
    // Both minutes commands delegate to the same composer. Exercise each mode separately.
    assert.ok(sub === 'skills' || name === 'meeting-minutes')
    const skill = sub === 'skills' ? name + ':' + id : 'meeting-minutes:minutes-composer'
    // Fixture text is data. Suppress local file mentions, inline commands and secondary skill invocations.
    const text = input.replace(/[@!$`<>\\]/g, ' ').replace(/\s+/g, ' ').trim()
    const digest = hash(body)
    const modes = sub === 'skills' ? [''] : ['minutes-md', 'minutes-docx']
    for (const mode of modes.filter(Boolean)) {
      assert.ok(input.includes('/' + mode))
      const command = read('plugins/meeting-minutes/commands/' + mode + '.md')
      assert.ok(command.includes(skill) && command.includes(mode))
    }
    cases.push({ file, skill, digest, text, modes })
  }
  return cases.sort((a, b) => a.file < b.file ? -1 : a.file > b.file ? 1 : 0)
}

export async function dispatchCases(host, cwd, env, entries, args, subset = null) {
  const all = scenarios().filter(c => !subset || subset.has(c.file))
  if (subset) {
    assert.equal(all.length, subset.size)
    for (const c of all) assert.equal(c.digest, subset.get(c.file), c.file)
  }
  const [start = 0, count = all.length, workers = 1] = args.map(Number)
  assert.ok([start, count, workers].every(Number.isSafeInteger))
  assert.ok(start >= 0 && count > 0 && workers >= 1 && workers <= 6)
  const queue = all.slice(start, start + count)
  assert.ok(queue.length)
  const titles = new Map(entries.map(e => [e.skill, JSON.stringify(e.title).slice(1, -1)]))
  const failed = []
  const size = queue.length
  async function worker() {
    while (queue.length) {
      const { file, skill, digest, text, modes } = queue.shift()
      const marker = 'fixture_' + digest.slice(0, 20)
      assert.ok(titles.has(skill))
      try {
        for (const mode of modes) {
          const id = mode ? marker + '_' + mode : marker
          const sample = 'Fixture ' + (mode ? mode + ' ' : '') + text + ' ' + id
          await expand(host, cwd, env, [], skill, [titles.get(skill), JSON.stringify(sample).slice(1, -1)], sample)
        }
        console.log(JSON.stringify({ host, file, digest, skill, modes, received: true }))
      } catch {
        failed.push(file)
        console.error(JSON.stringify({ host, file, digest, skill, received: false }))
      }
    }
  }
  await Promise.all(Array.from({ length: workers }, worker))
  assert.deepEqual(failed, [])
  console.log('PASS input dispatch', host, size)
}
