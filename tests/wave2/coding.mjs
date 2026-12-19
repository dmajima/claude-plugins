import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { existsSync, mkdirSync, readFileSync, readdirSync, symlinkSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const temp = sandbox('coding-')
const target = join(temp, '日本語 試験')
const script = join(repo, 'plugins/coding/references/scripts/conventions/read.mjs')
const docs = join(target, '.agent/references')
const rules = join(docs, 'conventions')
const run = (language, ...args) => spawnSync(process.execPath,
  [script, '--root', target, '--language', language, ...args],
  { cwd: temp, encoding: 'utf8', env: { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, HOME: temp } })
function check(language, ...args) {
  const result = run(language, ...args)
  assert.equal(result.status, 0, result.stderr)
  return JSON.parse(result.stdout)
}
function reject(pattern, language, ...args) {
  const result = run(language, ...args)
  assert.equal(result.status, 1)
  assert.equal(result.stdout, '')
  assert.match(result.stderr, pattern)
}

mkdirSync(docs, { recursive: true })
writeFileSync(join(target, '.agent/project.md'), '[索引](references/README.md)')
reject(/Missing document/, 'csharp')
writeFileSync(join(docs, 'README.md'), '[規約](conventions/README.md)')
assert.equal(check('csharp').documents.length, 2)
mkdirSync(rules)
writeFileSync(join(rules, 'README.md'), '[命名](命名.md) [外部](../../../outside.md)')
writeFileSync(join(rules, 'common.md'), '原則は4スペース')
writeFileSync(join(rules, 'csharp.md'), 'private は m_ から始める')
writeFileSync(join(rules, '命名.md'), '動詞から始める')
writeFileSync(join(temp, 'outside.md'), 'OUTSIDE')
const before = readdirSync(target, { recursive: true }).sort()
for (const language of ['csharp', 'python', 'javascript', 'typescript', 'html', 'css', 'php', 'sql']) {
  const result = check(language)
  assert.equal(result.language, language)
  assert.deepEqual(result.documents.slice(0, 4).map(doc => doc.path), [
    '.agent/project.md', '.agent/references/README.md', '.agent/references/conventions/README.md',
    '.agent/references/conventions/common.md'
  ])
  assert.equal(result.documents.length, language === 'csharp' ? 5 : 4)
  assert.equal(result.profile.path, `skills/coding-${language}/references/conventions.md`)
  assert.equal(result.profile.text, readFileSync(join(repo, 'plugins/coding', result.profile.path), 'utf8'))
  assert.ok(!JSON.stringify(result).includes('OUTSIDE'))
}
const { documents } = check('csharp', '--document', '命名.md')
assert.match(documents[4].text, /m_/)
assert.equal(documents[5].text, '動詞から始める')
assert.deepEqual(readdirSync(target, { recursive: true }).sort(), before)
assert.ok(!existsSync(join(target, '.agent/.local')))
reject(/Specify --language/, '../outside')
for (const file of ['../outside.md', 'C:\\outside.md', '/outside.md', 'sub\\link.md', 'nul.md']) {
  reject(/Expected a Markdown filename/, 'csharp', '--document', file)
}
writeFileSync(join(rules, 'invalid.md'), Buffer.from([0xfe, 0xff]))
reject(/utf-8/i, 'csharp', '--document', 'invalid.md')
console.log('PASS project indices, eight profiles, language overrides, fixed paths and read-only behavior')
const other = join(temp, 'external')
mkdirSync(other)
writeFileSync(join(other, 'csharp.md'), 'OUTSIDE')
symlinkSync(other, join(rules, 'python.md'), 'junction')
reject(/Link or path alias/, 'python')
console.log('PASS link refusal')
