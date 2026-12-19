import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { existsSync, mkdirSync, readFileSync, readdirSync, symlinkSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const python = resolve(process.argv[2] || '')
assert.match(python, /[\\/]workspace[\\/]\.venv[\\/](Scripts|bin)[\\/]python(\.exe)?$/i)
const plugin = process.argv[3] && process.argv[3] !== '--links'
  ? resolve(process.argv[3]) : join(repo, 'plugins/meeting-minutes')
const tool = join(plugin, 'references/scripts/minutes/local_minutes.py')
const root = join(sandbox('minutes-'), '会議 検証')
const task = '20261213_01_定例'
const dir = join(root, '.agent/.local/work', task)
const env = { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, HOME: root, USERPROFILE: root,
  GIT_CONFIG_NOSYSTEM: '1', PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8', TEMP: root, TMP: root }
const git = (...args) => execFileSync('git', ['-c', 'core.hooksPath=disabled', ...args], { cwd: root, env })
const ignore = pattern => writeFileSync(join(root, '.gitignore'), pattern + '\n')
const path = (...parts) => join(dir, ...parts)
const read = file => readFileSync(path(file), 'utf8')
const put = (file, data) => writeFileSync(path(file), data)
const input = 'inputs/議題 一覧.vtt'
const progress = '# 既存の進捗\n- 状態　進行中\n'
const raw = 'WEBVTT\n\n00:00:00.000 --> 00:00:08.000\n<v 青木>次回までに資料を共有します。</v>\n'
const prepare = ['prepare', '--input', input]
const render = ['render']
function run(args, fail = false, id = task, target = root) {
  const p = spawnSync(python, ['-I', '-B', tool, ...args, '--root', target, '--task', id], {
    cwd: root, encoding: 'utf8', timeout: 15000, windowsHide: true,
    env: { ...env, GIT_INDEX_FILE: join(root, 'alternate-index') }
  })
  assert.equal(p.status, fail ? 1 : 0, p.stderr)
  if (!fail) return JSON.parse(p.stdout)
}

mkdirSync(path('inputs'), { recursive: true })
git('init', '-q')
ignore('/.agent/.local/')
put(input, raw)
run([...prepare, '--apply'], true)
put('progress.md', progress)
for (const pattern of ['', '/.agent/.local/work/probe', '/.agent/.local/*',
  '/.agent/.local/\n!/.agent/.local/\nprogress.md']) {
  ignore(pattern)
  run(prepare, true)
  run([...prepare, '--apply'], true)
  assert.ok(!existsSync(path('workspace')))
}
ignore('/.agent/.local/')
if (process.argv.includes('--links')) {
  const alias = root + '-alias'
  symlinkSync(root, alias, process.platform === 'win32' ? 'junction' : 'dir')
  run([...prepare, '--apply'], true, task, alias)
  assert.ok(!existsSync(path('workspace')))
}
run(prepare, true, '../outside')
for (const bad of ['inputs/../progress.md', 'C:/outside', '/outside', 'inputs/sub\\file.vtt', 'inputs/aux.txt']) {
  run(['prepare', '--input', bad, '--apply'], true)
}
assert.equal(run(prepare).preview, true)
assert.deepEqual(readdirSync(dir).sort(), ['inputs', 'progress.md'])
assert.deepEqual(run([...prepare, '--apply']).outputs, ['workspace/transcript.txt', 'workspace/metadata.json'])
const transcript = read('workspace/transcript.txt')
assert.match(transcript, /青木: 次回までに資料を共有します。/)
const sha = text => createHash('sha256').update(text).digest('hex')
const metadata = JSON.parse(read('workspace/metadata.json'))
assert.equal(metadata.duration, 8)
const transcriptSHA256 = sha(transcript)
assert.equal(metadata.transcriptSHA256, transcriptSHA256)
run([...prepare, '--apply'], true)
run([...render, '--apply'], true)
put('workspace/minutes.json', '{}')
run([...render, '--apply'], true)
assert.ok(!existsSync(path('minutes.md')))
// Substitute the factual composition step with an explicit offline fixture.
const data = {
  version: '2.0', metadata: { title: '定例', date: '不明', transcriptSHA256,
    participants: [{ name: '青木', role: 'host' }] },
  agendas: [{ id: 1, title: '共有', discussions: ['青木が資料の共有を予定'] }],
  actionItems: [{ id: 1, assignee: '青木', deadline: '次回まで', content: '資料を共有する' }]
}
const minutes = '\ufeff' + JSON.stringify(data, null, 2).replaceAll('\n', '\r\n')
const logPath = 'workspace/verification-log.md'
const header = (json, source = transcriptSHA256) =>
  `# 突合検証ログ\n\n- transcriptSHA256 ${source}\n- minutesSHA256 ${sha(json)}\n`
const evidence = '\n青木の発言で資料の共有と期限を確認。開催日は不明。\n'
const log = header(minutes) + evidence
put('workspace/minutes.json', minutes)
run([...render, '--apply'], true) // Missing review.
const otherSHA = sha('別会議')
const other = JSON.stringify({ ...data, metadata: { title: '別会議', transcriptSHA256: otherSHA } })
const legacy = JSON.stringify({ ...data, metadata: { title: '定例' } })
for (const [json, review] of [
  [legacy, header(legacy) + evidence],
  [other, log], // The transcript and its metadata are unchanged.
  [other, header(other) + evidence], // Even a matching JSON hash cannot override the source.
  [minutes, header(minutes, otherSHA) + evidence],
  [minutes, header(minutes)],
  [minutes.replace('定例', '別会議'), log] // Edited after review, same transcript hash.
]) {
  put('workspace/minutes.json', json)
  put(logPath, review)
  run(render, true)
  run([...render, '--apply'], true)
  assert.ok(!existsSync(path('minutes.md')))
  assert.equal(read('workspace/minutes.json'), json)
  assert.equal(read(logPath), review)
  assert.equal(read('workspace/transcript.txt'), transcript)
  assert.deepEqual(JSON.parse(read('workspace/metadata.json')), metadata)
}
put('workspace/minutes.json', minutes)
put(logPath, log)
put('workspace/transcript.txt', '変更済み')
run([...render, '--apply'], true)
put('workspace/transcript.txt', transcript)
assert.equal(run(render).preview, true)
const gate = [...render, '--require-review']
run([...gate, '--apply'], true)
put('progress.md', progress + '- 独立査読　必須\n')
run(render, true)
run([...render, '--apply'], true)
put('progress.md', progress)
const resultPath = 'workspace/review-result.json'
const inputHashes = { transcriptSHA256, minutesSHA256: sha(minutes) }
const clean = { inputHashes, corrections: [], additions: [] }
for (const invalid of [
  {}, { inputHashes, corrections: [] }, { ...clean, additions: null },
  { ...clean, inputHashes: { ...inputHashes, minutesSHA256: sha('old') } },
  { ...clean, inputHashes: { ...inputHashes, transcriptSHA256: sha('other') } },
  { ...clean, inputHashes: { ...inputHashes, responseSHA256: sha('external') } },
  { ...clean, corrections: [{ problem: '要修正' }] }, { ...clean, additions: [{ problem: '要追加' }] }
]) {
  const body = JSON.stringify(invalid)
  put(resultPath, body)
  run(gate, true)
  run([...render, '--apply'], true)
  assert.equal(read(resultPath), body)
  assert.ok(!existsSync(path('minutes.md')))
}
put(resultPath, JSON.stringify(clean))
put(logPath, header(minutes) + '- responseSHA256 ' + sha('external') + '\n' + evidence)
run(gate, true)
put(logPath, log)
assert.equal(run(gate).preview, true)
assert.ok(!existsSync(path('minutes.md')))
ignore('minutes.md')
run([...render, '--apply'], true)
assert.ok(!existsSync(path('minutes.md')))
ignore('/.agent/.local/')
const tracked = '.agent/.local/work/' + task + '/progress.md'
git('add', '-f', '--', tracked)
run(render, true)
run([...render, '--apply'], true)
assert.ok(!existsSync(path('minutes.md')))
git('update-index', '--force-remove', '--', tracked)
assert.deepEqual(run([...render, '--apply']).outputs, ['minutes.md'])
const text = read('minutes.md')
assert.match(text, /【会議議事録】定例/)
assert.match(text, /場所: 不明/)
assert.match(text, /担当: 青木\s+期限: 次回まで\s+内容: 資料を共有する/)
run([...render, '--apply'], true)
assert.equal(read('minutes.md'), text)
assert.equal(read(input), raw)
assert.equal(read('progress.md'), progress)
assert.equal(read('workspace/minutes.json'), minutes)
assert.equal(read(logPath), log)
// Resume the same task from a standalone conversion, without another prepare.
const resume = '20261213_03_resume'
const resumed = join(root, '.agent/.local/work', resume)
const workspace = join(resumed, 'workspace')
const converter = join(plugin, 'skills/transcript-converter/references/scripts/convert/convert_transcript.py')
const source = (raw + '\n00:00:08.000 --> 00:00:10.000\n<v 青木>以上です。</v>\n').replaceAll('\n', '\r\n')
mkdirSync(join(resumed, 'inputs'), { recursive: true })
writeFileSync(join(resumed, 'progress.md'), progress)
writeFileSync(join(resumed, input), source)
function convert(output, fail = false) {
  const p = spawnSync(python, ['-I', '-B', converter, '--input', input, '--output', output], {
    cwd: resumed, env, encoding: 'utf8', timeout: 15000, windowsHide: true
  })
  assert.equal(p.status, fail ? 1 : 0, p.stderr)
  if (fail) assert.match(p.stderr, /Output already exists/)
}
convert('workspace')
const bytes = readFileSync(join(workspace, 'transcript.txt'))
const meta = readFileSync(join(workspace, 'metadata.json'))
assert.ok(bytes.includes(10) && !bytes.includes(13))
assert.equal(JSON.parse(meta).transcriptSHA256, sha(bytes))
convert('workspace', true)
run([...prepare, '--apply'], true, resume)
assert.deepEqual(readFileSync(join(workspace, 'transcript.txt')), bytes)
assert.deepEqual(readFileSync(join(workspace, 'metadata.json')), meta)
const composed = JSON.stringify({ ...data, metadata: { ...data.metadata, transcriptSHA256: sha(bytes) } })
const hashes = { transcriptSHA256: sha(bytes), minutesSHA256: sha(composed) }
writeFileSync(join(workspace, 'minutes.json'), composed)
writeFileSync(join(resumed, logPath), header(composed, sha(bytes)) + evidence)
assert.equal(run(render, false, resume).preview, true)
for (const changed of ['\uFEFF' + bytes, bytes.toString().replaceAll('\n', '\r\n')]) {
  writeFileSync(join(workspace, 'transcript.txt'), changed)
  run([...render, '--apply'], true, resume)
  assert.ok(!existsSync(join(resumed, 'minutes.md')))
}
writeFileSync(join(workspace, 'transcript.txt'), bytes)
writeFileSync(join(resumed, resultPath), JSON.stringify({ ...clean, inputHashes: hashes }))
assert.equal(run(gate, false, resume).preview, true)
assert.deepEqual(run([...gate, '--apply'], false, resume).outputs, ['minutes.md'])
assert.equal(readFileSync(join(resumed, 'minutes.md'), 'utf8'), text)
assert.equal(readFileSync(join(resumed, input), 'utf8'), source)
for (const existing of ['metadata.json', 'transcript.txt']) {
  const partial = join(workspace, 'existing-' + existing)
  mkdirSync(partial)
  writeFileSync(join(partial, existing), 'keep')
  convert(partial, true)
  assert.deepEqual(readdirSync(partial), [existing])
  assert.equal(readFileSync(join(partial, existing), 'utf8'), 'keep')
}
if (process.argv.includes('--links')) {
  const other = '20261213_02_link'
  const linked = join(root, '.agent/.local/work', other)
  mkdirSync(linked)
  writeFileSync(join(linked, 'progress.md'), progress)
  symlinkSync(path('inputs'), join(linked, 'inputs'), 'junction')
  run([...prepare, '--apply'], true, other)
  assert.ok(!existsSync(join(linked, 'workspace')))
}
console.log('PASS local minutes: Git exclusion and index, VTT, standalone resume, transcript and review hashes, mixed meetings, Markdown, scope and no overwrite')
