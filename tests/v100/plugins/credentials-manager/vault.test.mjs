// credentials-manager の、OS の保管先の操作（scripts/local_vault.py）と、その Python の環境の準備。
// 本物の保管先（Windows の資格情報マネージャー、Secret Service）は、開かない・読まない・書かない。登録・更新・削除は、vault.py がメモリの中の偽の保管先で確かめる。
// ここから起こす子プロセスは端末でないので、保管先を開く前に断られる。その順番が壊れても開けないように、あれば断られる変数（KEYRING_ で始まるもの）も渡す。
// Python を使う試験は、環境変数 V100_PLUGIN_PYTHON に、Python 3.11 以上の仮想環境の python の絶対パスがあるときだけ動く。
// 期待の根拠: 旧構成の tests/extra/vault.py・tests/repair/setup.mjs（自分の分）と、references/local-vault.md。
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { delimiter, dirname, join, resolve } from 'node:path'
import { describe, test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { packaged, project } from '../../support/packaged.mjs'
import { assertUnchanged, launch, snapshot, temporary, windows } from '../../support/repo.mjs'
import { name, plugin } from './support.mjs'

const python = process.env.V100_PLUGIN_PYTHON
const skip = python ? false : '環境変数 V100_PLUGIN_PYTHON（Python 3.11 以上の仮想環境の python の絶対パス）が無い'
const tool = join(plugin, 'scripts/local_vault.py')
// PATH の先頭にある bash.exe は、WSL のものであることがある。Git に同梱のものを、git の場所から求める。
const bash = windows ? resolve(execFileSync('git', ['--exec-path'], { encoding: 'utf8' }).trim(), '../../../bin/bash.exe') : '/bin/bash'
const slashed = path => path.replaceAll('\\', '/')

const home = temporary(null, 'v100-home-')
const isolated = { HOME: home, USERPROFILE: home, KEYRING_CLOSED_FOR_TESTS: '1', PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8', PIP_NO_INDEX: '1', PIP_CONFIG_FILE: windows ? 'NUL' : '/dev/null' }
const vault = (args, flags = ['-I', '-B']) => launch(python, [...flags, tool, ...args], { cwd: home, env: isolated })
const operations = ['status', 'save', 'update', 'delete']
const target = ['--host', 'codex', '--alias', 'example-dev']

describe('credentials-manager OS の保管先の操作', { concurrency: 4, skip }, () => {
  test('V100-14 メモリの中の偽の保管先で、確認・登録・更新・削除・競合・ホストの区別が、決めたとおりに動く', async () => {
    const { code, stdout, stderr } = await launch(python, ['-I', '-B', fileURLToPath(new URL('vault.py', import.meta.url)), tool], { cwd: home, env: { ...isolated, KEYRING_CLOSED_FOR_TESTS: undefined } })
    assert.deepEqual([code, stdout.trim()], [0, 'PASS'], stderr)
  })

  test('V100-14 プレビューは、標準ライブラリだけで動き、引数だけを返し、何も書かない', async () => {
    const before = snapshot(home)
    for (const host of ['codex', 'claude']) for (const action of operations) {
      const { code, stdout, stderr } = await vault([action, '--host', host, '--alias', 'example-dev'], ['-I', '-S', '-B']) // -S は、入れた部品を見せない
      assert.deepEqual([code, stderr, JSON.parse(stdout)], [0, '', { host, action, preview: true }])
    }
    assertUnchanged(before, snapshot(home))
  })

  test('V100-14 端末でない起動と、分離しない Python では、--apply を断る', async () => {
    for (const action of operations) {
      const { code, stdout, stderr } = await vault([action, ...target, '--apply'])
      assert.deepEqual([code, stdout, stderr.trim()], [1, '', 'A private interactive terminal is required.'], action)
    }
    const { code, stdout, stderr } = await vault(['status', ...target, '--apply'], ['-B'])
    assert.deepEqual([code, stdout, stderr.trim()], [1, '', 'Run in an isolated virtual environment with -I.'])
  })

  test('V100-14 引数の誤りは、渡された値を映さずに断る', async () => {
    const value = 'synthetic-only-value'
    const wrong = [[], ['read', ...target], ['status', '--host', 'copilot', '--alias', 'example-dev'], ['status', '--alias', 'example-dev'], ['status', '--host', 'codex'], ['save', ...target, '--value', value], ['save', ...target, value],
      ['save', ...target, '--approved', 'true'], ['status', '--host', 'codex', '--ali', 'example-dev'], ...['Example', '1example', 'example dev', 'example_dev', 'a'.repeat(41), '例', '-x', ''].map(alias => ['status', '--host', 'codex', `--alias=${alias}`])]
    for (const args of wrong) {
      const { code, stdout, stderr } = await vault(args)
      assert.deepEqual([code, stdout], [1, ''], args.join(' '))
      assert.match(stderr.trim(), /^Invalid (request\. Use --help\. Never supply a secret as an argument|alias\. Use a short non-secret label)\.$/, args.join(' '))
    }
    assert.equal((await vault(['status', '--host', 'codex', '--alias', 'a'.repeat(40)])).code, 0)
  })
})

// 手順書のコードの塊を、変数に値を入れて、書いてあるとおりに Bash で動かす。
const guide = readFileSync(join(plugin, 'references/local-vault.md'), 'utf8')
const [commands, ...steps] = [...guide.matchAll(/```sh\n([\s\S]*?)```/g)].map(([, code]) => code.trimEnd())
function shell(code, variables, env = {}) {
  const lines = Object.entries(variables).map(([key, value]) => `${key}='${slashed(value)}'`)
  return launch(bash, ['--noprofile', '--norc', '-c', ['set -eu', ...lines, code].join('\n')], { cwd: home, env: { ...isolated, ...env } })
}
// 作ったプラグインの印だけを置いた、中身の無い環境。準備のスクリプトは、自分の印があれば残し、無ければ触らない。
function environment(workspace, owner = name, place = join(workspace, '.venv')) {
  mkdirSync(join(workspace, '.venv'), { recursive: true })
  writeFileSync(join(workspace, '.venv/pyvenv.cfg'), 'home = x\n')
  if (owner) writeFileSync(join(workspace, '.venv/.agent-venv-owner'), JSON.stringify([owner, place]))
}

describe('credentials-manager Python の環境', { concurrency: 3 }, () => {
  test('V100-14 依存は、OS の保管先を使う keyring と、それが要るものだけを、版と SHA-256 で固定する', () => {
    const text = readFileSync(join(plugin, 'scripts/setup/requirements.txt'), 'utf8').replaceAll('\\\n', ' ')
    const rows = text.split('\n').filter(line => line.trim() && !/^\s*(#|--)/.test(line))
    assert.deepEqual(rows.map(row => /^([a-z0-9-]+)==\d[\w.]*\s/.exec(row)?.[1]), ['backports-tarfile', 'cffi', 'cryptography', 'importlib-metadata', 'jaraco-classes', 'jaraco-context', 'jaraco-functools', 'jeepney', 'keyring', 'lazy-importer',
      'more-itertools', 'pycparser', 'pywin32-ctypes', 'secretstorage', 'zipp'])
    for (const row of rows) assert.match(row, /--hash=sha256:[0-9a-f]{64}/)
  })

  test('V100-14 手順書の命令が、書いてあるとおりに、依存を入れずに動く。依存は、入れる指定を付けたときだけ入れようとする', { skip, timeout: 240_000 }, async t => {
    const { folder } = project(t)
    const variables = { SETUP: join(plugin, 'scripts/_shared/venv/setup_venv.sh'), TOOL: tool, TASK_DIR: folder, PY: join(folder, 'workspace/.venv', windows ? 'Scripts/python.exe' : 'bin/python') }
    // 環境を作る Python は、この試験の Python にする。
    const env = { PATH: [dirname(python), process.env.PATH].join(delimiter) }
    const { code, stdout, stderr } = await shell(commands, variables, env)
    assert.equal(code, 0, stderr)
    assert.match(stdout, /依存は入れていない/)
    assert.deepEqual(stdout.trim().split('\n').slice(-2).map(line => JSON.parse(line)), [{ host: 'codex', action: 'save', preview: true }, { host: 'claude', action: 'status', preview: true }])
    // PIP_NO_INDEX なので、入れようとすれば必ず失敗する。環境は残る。
    const [first] = commands.split('\n')
    assert.ok(first.includes('--no-packages'))
    assert.equal((await shell(first.replace('--no-packages', '--install-existing'), variables, env)).code, 1)
    assert.ok(existsSync(variables.PY))
  })

  // 名前は配布物の manifest から決まるので、manifest の置き場が違う 2 つで確かめる。
  for (const host of ['claude-code', 'codex']) test(`V100-14 ${host} 版は、ほかが作った環境に触れず、自分の環境だけを使い、片付ける`, async t => {
    const { folder } = project(t)
    const workspace = join(folder, 'workspace'), own = join(workspace, name, 'workspace')
    const run = (script, place, ...more) => shell([`bash "$PLUGIN/scripts/_shared/venv/${script}_venv.sh" -WorkDir "$PLACE"`, ...more].join(' '), { PLUGIN: packaged(name, host), PLACE: place })
    const refused = async (...args) => { const { code, stdout, stderr } = await run(...args); assert.equal(code, 1, stdout); assert.match(stderr, /作った環境でない/) }
    // 印の無い環境、ほかのプラグインの環境、別の場所の印を写した環境。
    for (const [owner, place] of [[null], ['connector'], [name, join(folder, 'elsewhere/.venv')]]) {
      environment(workspace, owner, place)
      const before = snapshot(folder)
      for (const more of [['--no-packages'], ['--install-existing']]) await refused('setup', workspace, ...more)
      await refused('teardown', workspace, '--apply')
      assertUnchanged(before, snapshot(folder))
      rmSync(workspace, { recursive: true })
    }
    environment(workspace, 'connector')
    environment(own)
    const kept = await run('setup', own, '--no-packages')
    assert.deepEqual([kept.code, /既にある環境を残した/.test(kept.stdout)], [0, true], kept.stderr)
    assert.match((await run('teardown', own)).stdout, /プレビュー/)
    assert.ok(existsSync(join(own, '.venv')))
    assert.equal((await run('teardown', own, '--apply')).code, 0)
    assert.deepEqual([existsSync(join(own, '.venv')), existsSync(join(workspace, '.venv/pyvenv.cfg'))], [false, true])
    // 決まった場所のほかでは作らない。
    assert.equal((await run('setup', join(workspace, 'wrong/workspace'), '--no-packages')).code, 1)
  })

  test('V100-14 準備と片付けの命令が、手順書のとおりに動く。作業 ID の無いフォルダでも、リポジトリの中ならそのまま、Git の外なら --outside-git を足して動く', async t => {
    // 作業 ID を採れない場所でも止めない（利用者の決定。2026-12-28）。リポジトリの中では、作業領域に置く（2027-01-02）。足すものは、手順書に書いてある。
    assert.match(guide, /作業 ID を採れないとき（Git の外、コミットの無いリポジトリ、ブランチの上にいない状態）も止めない。[^\n]*リポジトリの中なら[^\n]*命令はそのまま[^\n]*Git の外なら[^\n]*1 行目の末尾に `--outside-git` を足す/)
    const outside = join(temporary(t, 'v100-Git の外-'), '決めた場所')
    mkdirSync(outside)
    const unrecorded = join(dirname(project(t).folder), 'no-id-1a2b3c4d')
    mkdirSync(unrecorded)
    const scripts = ['setup', 'teardown'].map(script => join(plugin, `scripts/_shared/venv/${script}_venv.sh`)), [first] = commands.split('\n')
    assert.equal(steps.length, 2)
    for (const [folder, more] of [[project(t).folder, ''], [unrecorded, ''], [outside, ' --outside-git']]) {
      environment(join(folder, 'workspace'))
      const run = line => shell(line + more, { SETUP: scripts[0], TEARDOWN: scripts[1], TASK_DIR: folder }), left = () => existsSync(join(folder, 'workspace/.venv'))
      const results = []
      for (const line of [first, ...steps]) { const { code, stdout } = await run(line); results.push([code, /既にある環境を残した|プレビュー|消した/.exec(stdout)?.[0], left()]) }
      assert.deepEqual(results, [[0, '既にある環境を残した', true], [0, 'プレビュー', true], [0, '消した', false]], more)
    }
    environment(join(outside, 'workspace'))
    for (const line of [first, ...steps]) { const { code, stderr } = await shell(line, { SETUP: scripts[0], TEARDOWN: scripts[1], TASK_DIR: outside }); assert.equal(code, 1, line); assert.match(stderr, /作業フォルダとして使えない/) }
    assert.ok(existsSync(join(outside, 'workspace/.venv')))
  })

  test('V100-14 作業先が Git の除外に入っていなくても、環境の準備は止めずに知らせる', async t => {
    const { folder } = project(t, { ignored: false })
    environment(join(folder, 'workspace'))
    const { code, stdout, stderr } = await shell(commands.split('\n')[0], { SETUP: join(plugin, 'scripts/_shared/venv/setup_venv.sh'), TASK_DIR: folder })
    assert.equal(code, 0, stderr)
    assert.match(stdout + stderr, /ignored: false/)
    assert.match(guide, /`ignored: false` と表示されたら/)
  })
})
