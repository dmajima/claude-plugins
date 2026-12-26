// 推薦に使う Python の環境（scripts/lib/python.mjs）。どこの Python を、いつ作り、いつ動かすか。
// 期待の根拠: 旧構成の tests/parity/router.mjs（中断からの作り直し）と test_resolve_base.py（リポジトリに同梱された環境を選ばない、
// pyvenv.cfg と完成の印の両方が要る）、保存先の一覧（inventory-storage.md の SR-01・SR-02）。
import assert from 'node:assert/strict'
import { cpSync, existsSync, mkdirSync, readFileSync, realpathSync, renameSync, rmSync, writeFileSync } from 'node:fs'
import { delimiter, dirname, join, normalize } from 'node:path'
import { describe, test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { distributionOf, hosts } from '../../support/fire.mjs'
import { linkDirectory } from '../../support/links.mjs'
import { assertUnchanged, filesUnder, launch, repository, snapshot, temporary, windows } from '../../support/repo.mjs'
import { bash, machine, name, placePlugin, put, python, scriptsOf, withPython } from './support.mjs'

const wanted = '会議の文字起こしから議事録を作って'
const skills = { 'write-minutes': '会議の文字起こしから議事録を作成する。「議事録を作って」「会議のメモをまとめて」で使う。' }
const ready = 'skill-router-runtime-2\n', earlier = 'skill-router-runtime-1\n'
const inner = windows ? 'Scripts/python.exe' : 'bin/python'

// プラグインを 1 つ入れた端末。
function installed(t, host, options) {
  const pc = machine(t, host, options)
  pc.install('demo', placePlugin(pc.cache('demo', '1.0.0'), 'new', host, 'demo', skills))
  return pc
}
// 旧構成の本体。撤去された後は、作る元が無い。
const origin = join(repository, 'plugins/skill-router/references/scripts')
const upgrading = existsSync(origin) ? withPython : { skip: '旧構成（plugins/skill-router）を撤去した後は、引き継ぐものを作れない' }

// 本物の環境を作る。中の python を起こすと、いつも最初に code が動く。
async function environment(folder, code) {
  const { code: status, stderr } = await launch(python, ['-I', '-m', 'venv', '--without-pip', folder])
  assert.equal(status, 0, stderr)
  const { stdout } = await launch(join(folder, inner), ['-I', '-X', 'utf8', '-c', 'import sysconfig; print(sysconfig.get_path("purelib"))'])
  assert.ok(existsSync(stdout.trim()), stdout)
  // sitecustomize は、OS の Python が自前のものを持つことがある。
  put(join(stdout.trim(), 'v100_first.py'), code)
  put(join(stdout.trim(), 'v100_first.pth'), 'import v100_first\n')
}

describe('skill-router の Python の環境', { concurrency: 4 }, () => {
  test('V100-07 途中で止まった環境は、続きを作らず、動かさず、消さずに、次の番号の場所で作り直す', withPython, async t => {
    await Promise.all(hosts.map(async host => {
      const pc = installed(t, host)
      const runtime = join(pc.base, 'runtime')
      const interrupted = join(runtime, 'workspace/.venv')
      const keep = put(join(interrupted, 'keep'), 'preserve')
      // 所有の印がある場合（Codex）と、無い場合（Claude Code）。
      if (host === 'codex') put(join(interrupted, '.skill-router-runtime'), ready)
      const before = snapshot(interrupted)
      assert.equal((await pc.ask(wanted)).stderr, '[recommend] not checked: RUNTIME_MISSING\n')
      assert.ok(!existsSync(join(runtime, 'recovery-1')), '入力の処理が、環境を作った')
      await pc.start()
      assert.equal(readFileSync(join(runtime, 'recovery-1/workspace/.venv-ready'), 'utf8'), ready)
      assertUnchanged(before, snapshot(interrupted), `${host}: 途中のものに触れた`)
      assert.equal(readFileSync(keep, 'utf8'), 'preserve')
      assert.ok((await pc.ask(wanted)).said)
      // 次の開始は、できあがったものを使い、増やさない。
      await pc.start()
      assert.ok(!existsSync(join(runtime, 'recovery-2')))
    }))
  })

  test('V100-07 旧構成（2.2.3）のフックが作った環境・索引・記録・停止の印を、そのまま引き継ぐ', upgrading, async t => {
    await Promise.all(hosts.map(async host => {
      // 2.2.3 の Codex 版は、新しい形のパッケージを読めない。
      const pc = machine(t, host)
      pc.install('demo', placePlugin(pc.cache('demo', '1.0.0'), 'old', host, 'demo', skills))
      const old = async (script, ...args) => {
        const event = args.length ? '' : JSON.stringify({ session_id: 'earlier', cwd: pc.repo, source: 'startup', prompt: wanted })
        const { code, stdout, stderr } = await launch(bash, ['--noprofile', '--norc', join(origin, script).replaceAll('\\', '/'), ...args], { cwd: pc.repo, env: { ...pc.env, HOME: pc.root, USERPROFILE: pc.root, LC_ALL: 'C.UTF-8' }, input: event })
        assert.equal(code, 0, stderr)
        return stdout
      }
      await old(host === 'codex' ? 'hooks/codex_start.sh' : 'hooks/build_index_on_start.sh')
      assert.match(await old(host === 'codex' ? 'hooks/codex_prompt.sh' : 'hooks/route_prompt.sh'), /demo:write-minutes/)
      const runtime = snapshot(join(pc.base, 'runtime')), index = pc.indexed()
      // 更新の直後の入力。次の開始を待たずに、前の索引と環境で勧める。
      assert.match((await pc.ask(wanted)).said, /demo:write-minutes/)
      await pc.start()
      assertUnchanged(runtime, snapshot(join(pc.base, 'runtime')), `${host}: 前の環境を作り直した`)
      assert.deepEqual(pc.indexed().names, index.names)
      const status = JSON.parse((await pc.operate(['router-status'])).stdout)
      assert.equal(Object.values(status.recent).reduce((sum, count) => sum + count, 0), 2, '前の版の記録を読めない')
      // 前の版で止めた印が効き、新しい版で再開できる。
      await old('commands/router.sh', host, 'router-toggle', 'off')
      assert.equal((await pc.operate(['router-toggle'])).stdout, 'skill-router: OFF\n')
      assert.equal((await pc.ask(wanted)).said, null)
      assert.equal((await pc.operate(['router-toggle', 'on'])).stdout, 'skill-router toggled ON (cleared 1 flag(s))\n')
    }))
  })

  test('V100-07 環境を作る途中で時間が切れても、次の開始で作り直せる', withPython, async t => {
    const pc = installed(t, 'claude')
    // 環境を作る命令（-m venv）だけが、いつまでも終わらない Python。
    const slow = join(pc.root, '遅い Python')
    await environment(slow, 'import sys, time\nif "-m" in sys.orig_argv: time.sleep(60)\n')
    const url = pathToFileURL(join(scriptsOf('claude'), 'hooks/build-index.mjs')).href
    const given = { host: 'claude', data: pc.data, config: pc.config, project: pc.repo }
    const code = `import { run } from ${JSON.stringify(url)}\nconst { status, reasons } = run({ formatVersion: 1, feature: 'build-index', event: 'SessionStart', cwd: ${JSON.stringify(pc.repo)}, until: Date.now() + 9000 }, ${JSON.stringify(given)})\nconsole.log(JSON.stringify([status, reasons]))`
    const { stdout, stderr } = await launch(process.execPath, ['--input-type=module', '-e', code], { env: { ...pc.env, PATH: join(slow, dirname(inner)) } })
    assert.deepEqual(JSON.parse(stdout || '[]'), ['error', [{ code: 'TIME_LIMIT', count: 1 }]], stderr)
    assert.ok(existsSync(join(pc.data, 'runtime/workspace/.venv/.skill-router-runtime')), '作り始めていない')
    assert.ok(!existsSync(join(pc.data, 'runtime/workspace/.venv-ready')))
    await pc.start()
    assert.ok(existsSync(join(pc.data, 'runtime/recovery-1/workspace/.venv-ready')))
    assert.ok((await pc.ask(wanted)).said)
  })

  test('V100-07 同時に始まった開始は、どれも、できあがった環境だけを使い、索引を作れる', withPython, async t => {
    const pc = installed(t, 'codex')
    const results = await Promise.all([1, 2, 3].map(() => pc.start()))
    assert.deepEqual(results.map(result => [result.status, result.stdout]), [[0, ''], [0, ''], [0, '']])
    const made = filesUnder(join(pc.base, 'runtime')).filter(path => path.endsWith('/pyvenv.cfg'))
    // 待ちきれなかった処理は、別の場所に作る。どれも、できあがった環境だけになる。
    for (const path of made) assert.ok(existsSync(join(pc.base, 'runtime', dirname(dirname(path)), '.venv-ready')), path)
    assert.ok((await pc.ask(wanted)).said)
  })

  test('V100-08 完成の印・所有の印・pyvenv.cfg のどれかが無いもの、リンクを通るものは、使わない', withPython, async t => {
    const pc = installed(t, 'claude')
    await pc.start()
    const runtime = join(pc.data, 'runtime/workspace')
    const works = async () => (await pc.ask(wanted)).said !== null
    assert.equal(await works(), true)
    for (const path of ['.venv/pyvenv.cfg', '.venv/.skill-router-runtime', '.venv-ready']) {
      const file = join(runtime, path), text = readFileSync(file)
      rmSync(file)
      assert.equal(await works(), false, `${path} が無い`)
      // pyvenv.cfg の中身は、Python 自身が読む。ここでは、有無だけを見る。
      if (path !== '.venv/pyvenv.cfg') {
        writeFileSync(file, '別の印\n')
        assert.equal(await works(), false, `${path} の中身が違う`)
      }
      writeFileSync(file, text)
      assert.equal(await works(), true)
    }
    // 所有の印を持たない前の形は、最初の場所にあるときだけ使う。
    rmSync(join(runtime, '.venv/.skill-router-runtime'))
    writeFileSync(join(runtime, '.venv-ready'), earlier)
    assert.equal(await works(), true, '前の形の環境を使えない')
    const second = join(pc.data, 'runtime/recovery-1/workspace')
    cpSync(runtime, second, { recursive: true, verbatimSymlinks: true })
    rmSync(join(runtime, '.venv-ready'))
    assert.equal(await works(), false, '所有の印の無い環境を、2 つ目の場所で使った')
    // 本体がリンクなら、使わず、作らない。
    rmSync(join(pc.data, 'runtime'), { recursive: true })
    await pc.start()
    renameSync(join(runtime, '.venv'), join(pc.root, '移した環境'))
    linkDirectory(runtime, '.venv', join(pc.root, '移した環境'))
    const before = snapshot(pc.data)
    assert.equal(await works(), false, 'リンクを通る環境を使った')
    assert.equal((await pc.start()).stderr, '[build-index] not checked: PYTHON_MISSING\n')
    assertUnchanged(before, snapshot(pc.data))
  })

  test('V100-08 開いたリポジトリに同梱された環境は、形がそろっていても、動かさない', withPython, async t => {
    const pc = installed(t, 'claude', { env: { CLAUDE_PLUGIN_DATA: undefined } })
    const shipped = join(pc.repo, '.claude/.local/plugins/skill-router')
    const mark = join(pc.root, '動いた印')
    for (const folder of ['.', 'runtime/workspace']) {
      await environment(join(shipped, folder, '.venv'), `open(${JSON.stringify(mark)}, "a", encoding="utf-8").close()\n`)
      put(join(shipped, folder, '.venv/.skill-router-runtime'), ready)
      put(join(shipped, folder, '.venv-ready'), ready)
    }
    rmSync(mark, { force: true })
    // 印が残る作りになっていること（試験の確認）。
    await launch(join(shipped, '.venv', inner), ['-I', '-c', 'pass'])
    assert.ok(existsSync(mark))
    rmSync(mark)
    const before = snapshot(shipped, { except: ['sessions', '.gitignore'] })
    assert.equal((await pc.ask(wanted)).stderr, '[recommend] not checked: RUNTIME_MISSING\n')
    // 環境を作るための Python としても、PATH にあるだけでは選ばない。
    const env = { PATH: [join(shipped, '.venv', dirname(inner)), pc.env.PATH].join(delimiter) }
    await pc.start('startup', { env })
    assert.ok(existsSync(join(pc.config, '.local/plugins/skill-router/runtime/workspace/.venv-ready')))
    assert.ok((await pc.ask(wanted, { env })).said)
    for (const args of [['router-status'], ['router-rebuild']]) assert.equal((await pc.operate(args, { env })).code, 0)
    assert.ok(!existsSync(mark), '同梱された Python が動いた')
    const kept = snapshot(shipped, { except: ['sessions', '.gitignore'] })
    assert.deepEqual([...before.keys()].filter(path => kept.get(path) !== before.get(path)), [], '同梱された環境に触れた')
  })

  test('V100-08 PATH の Python は、1 度起こして確かめる。動かないもの、答えの形が違うものは飛ばして、次を試す', withPython, async t => {
    const root = join(realpathSync.native(temporary(t, 'v100-python-')), '検体 1')
    const at = path => join(root, path)
    const file = windows ? 'python.exe' : 'python3'
    // Windows の Store の入口（中身の無い python.exe）と同じく、起こせないもの。
    put(at('空/' + file), '')
    if (windows) {
      // pyenv の入口に当たる、別の python を起こすだけの .bat。
      put(at('入口 1/python.bat'), `@echo off\r\n"${python}" %*\r\n`)
      put(at('違う答え/python.bat'), '@echo off\r\necho relative\\python.exe\r\n')
      put(at('100% 入口/python.bat'), `@echo off\r\n"${python}" %*\r\n`)
    } else {
      put(at('入口 1/python3'), `#!/bin/sh\nexec "${python}" "$@"\n`)
      put(at('違う答え/python3'), '#!/bin/sh\necho relative/python3\n')
      await launch('/bin/chmod', ['755', at('入口 1/python3'), at('違う答え/python3')])
    }
    const url = pathToFileURL(join(scriptsOf('claude'), 'lib/python.mjs')).href
    const code = `import { findPython, openRouter } from ${JSON.stringify(url)}
const given = { host: 'claude', data: ${JSON.stringify(at('data'))}, config: ${JSON.stringify(at('config'))}, project: ${JSON.stringify(at('repo'))} }
console.log(JSON.stringify(findPython(openRouter(given, [given.project]))))`
    const find = async folders => {
      const PATH = folders.map(folder => folder.startsWith('.') ? folder : at(folder)).join(delimiter)
      const { code: status, stdout, stderr } = await launch(process.execPath, ['--input-type=module', '-e', code], { env: { PATH, VIRTUAL_ENV: undefined, SystemRoot: process.env.SystemRoot } })
      assert.equal(status, 0, stderr)
      return JSON.parse(stdout)
    }
    mkdirSync(at('repo'), { recursive: true })
    const { stdout } = await launch(python, ['-I', '-X', 'utf8', '-c', 'import sys; print(sys.executable)'])
    // 渡されたパスの区切りが混ざっていても（CI の $RUNNER_TEMP など）、同じ場所かどうかで比べる。
    const spell = path => path && (windows ? normalize(path).toLowerCase() : path)
    assert.equal(spell(await find(['空', '違う答え', '入口 1'])), spell(stdout.trim()))
    assert.equal(await find(['空', '違う答え']), null)
    assert.equal(await find([]), null)
    cpSync(at('入口 1'), at('repo/入口'), { recursive: true })
    assert.equal(await find(['repo/入口', '.']), null, '開いたリポジトリの中の Python を使った')
    if (windows) assert.equal(await find(['100% 入口']), null, 'cmd が読み替える名前を渡した')
  })

  test('V100-08 Python に渡す環境変数。設定と置き場を変えるものを外し、pip は取得先の指定だけを残す', withPython, async t => {
    const packed = join(temporary(t, 'v100-写し-'), name)
    cpSync(distributionOf(name, 'claude'), packed, { recursive: true })
    const pc = machine(t, 'claude')
    const list = join(pc.root, '変数.json')
    writeFileSync(join(packed, 'scripts/routing/build_index.py'), `import json, os, sys\nwith open(${JSON.stringify(list)}, "w", encoding="utf-8") as out: json.dump([dict(os.environ), sys.flags.isolated, sys.flags.dont_write_bytecode, sys.flags.utf8_mode, os.getcwd()], out)\n`)
    const sample = 'https://mirror.example.invalid/simple'
    const removed = ['PIP_CONFIG_FILE', 'PIP_TARGET', 'PIP_PREFIX', 'PIP_USER', 'PIP_REQUIRE_VIRTUALENV', 'PYTHONPATH', 'PYTHONSTARTUP', 'PYENV_ROOT', 'PYENV_VERSION', 'VIRTUAL_ENV', 'GIT_DIR', 'XDG_CONFIG_HOME']
    const passed = { PIP_INDEX_URL: sample, PIP_EXTRA_INDEX_URL: sample, PIP_NO_INDEX: '1', PIP_PROXY: 'http://proxy.example.invalid', PIP_CERT: 'x', PIP_CACHE_DIR: 'x', PIP_DEFAULT_TIMEOUT: '9', HF_HUB_OFFLINE: '1', HTTPS_PROXY: 'http://proxy.example.invalid' }
    const other = join(pc.root, '別のホーム')
    await pc.start('startup', { root: packed, env: { ...Object.fromEntries(removed.map(key => [key, join(pc.repo, 'planted')])), ...passed, HOME: other, USERPROFILE: other, SKILL_ROUTER_HOST: 'codex' } })
    const [env, isolated, bytecode, utf8, cwd] = JSON.parse(readFileSync(list, 'utf8'))
    assert.deepEqual([isolated, bytecode, utf8], [1, 1, 1])
    assert.deepEqual(removed.filter(key => key in env), [])
    assert.deepEqual(Object.keys(env).filter(key => /^LAUNCH_/i.test(key)), [], 'ランチャーが入口に渡した変数を、Python に渡した')
    assert.deepEqual(Object.fromEntries(Object.keys(passed).map(key => [key, env[key]])), passed)
    assert.deepEqual([env.CLAUDE_PLUGIN_DATA, env.CLAUDE_CONFIG_DIR, env.CLAUDE_PROJECT_DIR, env.SKILL_ROUTER_HOST], [pc.data, pc.config, pc.repo, 'claude'])
    assert.ok(!('CODEX_HOME' in env), '別のホストの設定の場所を渡した')
    assert.ok(env.HOME === env.USERPROFILE && env.HOME !== other)
    assert.equal(cwd, join(packed, 'scripts/lib'), '開いたリポジトリを作業ディレクトリにした')
  })
})
