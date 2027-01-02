// V100-14・V100-15　手順書に書いた命令が、Git Bash でも PowerShell でも、同じ 1 行のまま動くこと。命令は手順書から取り出す。
import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { readFileSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { linkDirectory } from '../support/links.mjs'
import { temporary } from '../support/repo.mjs'
import { environment, home, project, standard, wide, windows, work } from './bench.mjs'

const toolkit = fileURLToPath(new URL('../../../sources/extension-toolkit/core', import.meta.url))
// 作業 ID の手順は、全てのプラグインに配る共有の手順書。
const guide = fileURLToPath(new URL('../../../sources/_shared/work/guide.md', import.meta.url))
const license = join(toolkit, 'skills/mit-license-toolkit/references/procedures.md')
const commands = document => readFileSync(document, 'utf8').split('\n').filter(line => line.startsWith('node "$WORK" '))
// 手順書から、words を全て含む命令を 1 つ取り出す。
function commandIn(document, ...words) {
  const found = commands(document).filter(line => words.every(word => line.includes(` ${word} `)))
  assert.equal(found.length, 1, `${document} に、${words.join(' ')} の命令が 1 行だけ要る`)
  return found[0]
}

const posix = {
  options: ['--noprofile', '--norc', '-c'],
  assign: (name, value) => `${name}='${value}'`,
  finish: ''
}
const powershell = {
  options: ['-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command'],
  assign: (name, value) => `$${name} = '${value}'`,
  finish: '; exit $LASTEXITCODE'
}
// PATH の先頭にある bash.exe は、WSL のものであることがある。Git に同梱のものを、git の場所から求める。
function shells() {
  if (!windows) return [['bash', '/bin/bash', posix]]
  const git = execFileSync('git', ['--exec-path'], { env: environment, encoding: 'utf8' }).trim()
  return [['Git Bash', resolve(git, '../../../bin/bash.exe'), posix],
    ['Windows PowerShell 5.1', join(environment.SystemRoot, 'System32/WindowsPowerShell/v1.0/powershell.exe'), powershell],
    ['PowerShell 7', 'pwsh.exe', powershell]]
}

for (const [name, program, { options, assign, finish }] of shells()) {
  const env = { ...process.env, ...environment }
  const found = !spawnSync(program, [...options, 'exit 0'], { env, windowsHide: true, stdio: 'ignore' }).error
  test(`V100-15 手順書の命令は、${name} で書いたとおりに動き、日本語の値が化けない`, { skip: !found && 'このシェルが入っていない' }, () => {
    const sample = project()
    const variables = {
      WORK: standard, ROOT: sample.root, OWNER: 'claude-code:3f2a', SHA: 'none',
      LICENSE_DIR: join(toolkit, 'skills/mit-license-toolkit/scripts/license'), DRAFT: join(home, `下書き ${name}.json`)
    }
    const run = line => {
      for (const value of Object.values(variables)) assert.ok(!value.includes("'"))
      const script = [...Object.entries(variables).map(([key, value]) => assign(key, value)), line].join('; ') + finish
      const { status, stdout, stderr } = spawnSync(program, [...options, script], { cwd: home, encoding: 'utf8', windowsHide: true, env })
      assert.equal(status, 0, `${line}\n${stdout}\n${stderr}`)
    }

    // ライセンス情報の保存と読み直し。
    const entry = { id: 'hanako', type: 'MIT', copyright_year: '2026', copyright_holder: '山田 花子', label: '個人の作品「第1版」と控え' }
    const info = { formatVersion: 1, version: 1, licenses: [entry] }
    writeFileSync(variables.DRAFT, JSON.stringify(info))
    run(commandIn(license, 'settings', 'get'))
    run(commandIn(license, 'settings', 'put'))
    assert.deepEqual(JSON.parse(sample.load('.agent/.local/plugins/extension-toolkit/license-info.json')), info)
    run(commandIn(license, 'settings', 'get'))

    // 作業 ID を採れないときの、リポジトリの中のフォルダ。番号は使わない。
    run(commandIn(guide, 'folder'))
    const [folder] = sample.list(work)
    assert.match(folder, /^no-id-/)

    // 作業の開始から更新まで。
    run(commandIn(guide, 'start'))
    const [task] = sample.list(work).filter(name => name !== folder)
    assert.match(task, /^\d{8}_01_作業内容$/)
    run(commandIn(guide, 'list'))
    variables.TASK = task
    run(commandIn(guide, 'resume'))
    const progress = () => sample.load(`${work}/${task}/progress.md`)
    variables.SHA = createHash('sha256').update(progress()).digest('hex')
    run(commandIn(guide, 'update'))
    for (const row of [`- 目的・完了条件${wide}目的`, `- 完了${wide}済んだこと`, `- 次の作業${wide}次の行動`]) {
      assert.ok(progress().includes(row + '\n'), row)
    }
  })
}

for (const [name, program, { options, finish }] of shells()) {
  const env = { ...process.env, ...environment }
  const found = !spawnSync(program, [...options, 'exit 0'], { env, windowsHide: true, stdio: 'ignore' }).error
  test(`V100-15 一時フォルダを作る命令は、${name} でも、環境の準備にそのまま渡せる実際のパスを返す`, { skip: !found && 'このシェルが入っていない' }, t => {
    const section = readFileSync(guide, 'utf8').split('### 一時フォルダを使うとき\n')[1]
    const lines = section.split('\n').filter(line => line.startsWith('node -p '))
    assert.equal(lines.length, 1)
    assert.match(section, /環境を準備・撤去するスクリプトには、`--outside-git` を付ける/)
    const real = temporary(t), place = temporary(t)
    linkDirectory(place, '別名', real)
    const TMP = join(place, '別名')
    // 後の 2 つは、Git Bash が、引数の綴りを Windows の綴りに直すのを止める設定。
    for (const kept of [{}, { MSYS_NO_PATHCONV: '1', MSYS2_ARG_CONV_EXCL: '*' }]) {
      const made = spawnSync(program, [...options, lines[0] + finish], { cwd: home, encoding: 'utf8', windowsHide: true, env: { ...env, TMP, TEMP: TMP, TMPDIR: TMP, ...kept } })
      assert.equal(made.status, 0, made.stderr)
      const folder = made.stdout.trim()
      assert.equal(dirname(folder), real)
      const checked = spawnSync(process.execPath, [join(toolkit, 'scripts/setup/check-workspace.mjs'), join(folder, 'workspace'), '--outside-git'], { cwd: home, encoding: 'utf8', windowsHide: true })
      assert.equal(checked.status, 0, checked.stderr)
    }
  })
}

test('V100-14 手順書の、ロックを取る命令には、全て所有者がある', () => {
  for (const document of [guide, license]) {
    const locking = commands(document).filter(line => line.includes(' --apply') && !/ (?:unlock|folder) /.test(line))
    assert.ok(locking.length)
    for (const line of locking) assert.ok(line.includes(' --owner "$OWNER" '), line)
  }
})
