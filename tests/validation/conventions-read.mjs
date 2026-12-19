import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import {
  linkSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, realpathSync, symlinkSync, writeFileSync
} from 'node:fs'
import { join } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'

// A caller may provide its own isolated workspace. No user settings or Git needed.
const area = process.argv[2] && process.argv[2] !== '--links'
  ? mkdtempSync(join(realpathSync.native(process.argv[2]), 'coding-')) : sandbox('coding-')
const root = join(area, '空白 と日本語')
const script = join(repo, 'plugins/coding/references/scripts/conventions/read.mjs')
const docs = join(root, '.agent/references')
const rules = join(docs, 'conventions')
const file = join(rules, 'csharp.md')
const save = (name, data) => writeFileSync(name, data, {flag: 'wx'})
function run(target, language, error) {
  const r = spawnSync(process.execPath, [script, '--root', target, '--language', language], {
    cwd: area, encoding: 'utf8', windowsHide: true
  })
  assert.equal(r.status, error ? 1 : 0, r.stderr)
  if (error) {
    assert.equal(r.stdout, '')
    assert.match(r.stderr, error)
  } else return JSON.parse(r.stdout)
}
mkdirSync(rules, {recursive: true})
save(join(docs, 'README.md'), '# 共通規約')
save(file, 'private は m_ で開始。インデント 4')
save(join(root, '.editorconfig'), '[*.cs]\nindent_size = 2\n')
run(root, 'csharp', /Missing document/)
save(join(root, '.agent/project.md'), '# 試験案件')
const before = readdirSync(root, {recursive: true})
const result = run(root, 'csharp')
const project = result.documents.find(row => row.path === '.agent/references/conventions/csharp.md')
assert.equal(project.text, 'private は m_ で開始。インデント 4')
assert.match(result.profile.path, /^skills\/coding-csharp\//)
run(root, '../csharp', /Specify --language/)
assert.deepEqual(readdirSync(root, {recursive: true}), before)
assert.equal(readFileSync(join(root, '.editorconfig'), 'utf8'), '[*.cs]\nindent_size = 2\n')
if (process.argv.includes('--links')) {
  const outside = join(area, 'outside.md')
  save(outside, '別のプロジェクト')
  linkSync(outside, join(rules, 'css.md'))
  run(root, 'css', /unlinked file/)
  const alias = join(area, 'alias')
  symlinkSync(root, alias, process.platform === 'win32' ? 'junction' : 'dir')
  run(alias, 'csharp', /root link/)
  console.log('PASS external document and root alias refusal')
}
console.log('PASS explicit root, missing index, profile selection and invalid language')
