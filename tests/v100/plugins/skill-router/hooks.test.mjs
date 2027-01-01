// skill-router の 2 つのフック（索引作りの build-index と、推薦の recommend）。配布物の登録の行を、ホストと同じシェルから起こす。
// 期待の根拠: 移行前の基準（tests/baseline/skill-router/）、旧構成の専用の試験、利用者の決定（今の動作のまま引き継ぐ）。
import assert from 'node:assert/strict'
import { cpSync, existsSync, linkSync, mkdirSync, readdirSync, readFileSync, renameSync, rmSync, statSync, writeFileSync } from 'node:fs'
import { delimiter, dirname, join } from 'node:path'
import { describe, test } from 'node:test'
import { events } from '../../../baseline/skill-router/scenarios.mjs'
import { distributionOf, fire, hosts, registrations } from '../../support/fire.mjs'
import { assertUnchanged, filesUnder, initialize, repository, snapshot, temporary, windows } from '../../support/repo.mjs'
import { machine, name, part, placePlugin, put, python, trap, withPython } from './support.mjs'

const silent = (result, feature, code) => assert.deepEqual([result.status, result.stdout, result.stderr], [0, '', code ? `[skill-router:${feature}] not checked: ${code}\n` : ''])
const copyPackage = (t, host) => { const root = join(temporary(t, 'v100-写し-'), name); cpSync(distributionOf(name, host), root, { recursive: true }); return root }
const minutes = { 'write-minutes': '会議の文字起こしから議事録を作成する。「議事録を作って」「会議のメモをまとめて」で使う。' }
const wanted = '会議の文字起こしから議事録を作って'
const runtimeOf = base => join(base, 'runtime/workspace/.venv', windows ? 'Scripts/python.exe' : 'bin/python')

test('V100-07 2 つのフックの登録が、移行前と同じイベント・対象・秒数で、失敗しても通す', () => {
  for (const host of hosts) {
    const before = JSON.parse(readFileSync(join(repository, `tests/baseline/${name}/static.json`), 'utf8')).hooks[host]
    const now = registrations(name, host)
    assert.deepEqual(now.map(({ event, matcher, timeout }) => [event, matcher, timeout]), before.map(({ event, matcher, timeout }) => [event, matcher, timeout]), host)
    assert.deepEqual(now.map(({ onFailure }) => onFailure), ['continue', 'continue'])
    assert.match(now[0].command, /launch\.sh" lifecycle "[^"]+\/run\.mjs" build-index SessionStart$/)
    assert.match(now[1].command, /launch\.sh" context "[^"]+\/run\.mjs" recommend UserPromptSubmit$/)
  }
})

test('V100-07 移行前の基準の全ての場面で、同じ文が同じ場面でだけ届き、同じファイルが残る', withPython, async t => {
  const { results } = JSON.parse(readFileSync(join(repository, `tests/baseline/${name}/events-${windows ? 'windows' : 'linux'}.json`), 'utf8'))
  assert.equal(results.length, events.length)
  const root = join(temporary(t, 'v100-基準-'), '対象 repo')
  // 索引のファイルの名前は、設定の場所の要約値で決まる。場所は毎回違うので、名前の形だけを比べる。
  const neutral = path => path.replace(/index-[0-9a-f]{32}\.json$/, 'index-<要約値>.json')
  const left = home => readdirSync(home, { recursive: true, withFileTypes: true }).filter(entry => !entry.isDirectory())
    .map(entry => join(entry.parentPath, entry.name).slice(home.length + 1).replaceAll('\\', '/')).filter(path => !/\/\.venv\/(?!pyvenv\.cfg)/.test(path)).map(neutral).sort()
  // 同じ端末の場面は順に、違う端末の場面は並べて動かす。
  await Promise.all([...new Set(events.map(event => event.home))].map(async shared => {
    const cwd = join(root, shared), home = join(root, 'home', shared)
    mkdirSync(home, { recursive: true })
    mkdirSync(cwd)
    initialize(cwd)
    const env = { CLAUDE_CONFIG_DIR: join(home, '.claude'), CODEX_HOME: join(home, '.codex'), CLAUDE_PLUGIN_DATA: join(home, 'data'), PLUGIN_DATA: join(home, 'data'), PATH: [dirname(python), process.env.PATH].join(delimiter) }
    for (const { id, host, input, prepare = () => {} } of events.filter(event => event.home === shared)) {
      prepare({ home, cwd })
      const before = results.find(item => item.id === id)
      const [now, ...more] = await fire(name, host, input(cwd), { cwd, env })
      assert.deepEqual([more.length, now.status], [0, 0], id)
      const text = before.stdout && JSON.parse(before.stdout).hookSpecificOutput.additionalContext
      // 違いは、先頭の標識に機能の名前が付くことと、動作を変えない 2 つの項目が無くなることだけ。
      assert.deepEqual(now.json, text ? { hookSpecificOutput: { hookEventName: 'UserPromptSubmit', additionalContext: text.replace('[skill-router]', '[skill-router:recommend]') } } : null, id)
      assert.deepEqual(left(home), (before.state ?? []).map(neutral).sort(), id)
    }
  }))
})

describe('skill-router のフック', { concurrency: 3 }, () => {
  test('V100-07 知らせないときは、理由コードだけを標準エラー出力に残す。印のある場所がどれでも止まる', withPython, async t => {
    const pc = machine(t, 'claude')
    silent(await pc.ask(wanted), 'recommend', 'RUNTIME_MISSING')
    assert.ok(!existsSync(join(pc.data, 'runtime')), '入力の処理は、環境を作らない')
    pc.install('demo', placePlugin(pc.cache('demo', '1.0.0'), 'new', 'claude', 'demo', minutes))
    silent(await pc.start(), 'build-index')
    silent(await pc.ask('天気を教えて'), 'recommend', 'NO_RECOMMENDATION')
    assert.match((await pc.ask(wanted)).said, /^\[skill-router:recommend\] /)
    // 専用のデータ領域、開いたリポジトリの中、設定フォルダの、どれか 1 つにあれば止まる。
    for (const base of [pc.data, join(pc.repo, '.claude/.local/plugins/skill-router'), join(pc.config, '.local/plugins/skill-router')]) {
      const flag = put(join(base, 'disabled'), '')
      const before = snapshot(pc.root)
      silent(await pc.ask(wanted), 'recommend', 'DISABLED')
      silent(await pc.start(), 'build-index', 'DISABLED')
      assertUnchanged(before, snapshot(pc.root), '止めている間は、何も書かない')
      rmSync(flag)
    }
  })

  test('V100-08 形の違う入力、欠けた部品、途中の失敗でも、0 で終えて何も足さない', withPython, async t => {
    for (const host of hosts) {
      const pc = machine(t, host)
      pc.install('demo', placePlugin(pc.cache('demo', '1.0.0'), 'new', host, 'demo', minutes))
      await pc.start()
      const event = more => ({ session_id: 's', cwd: pc.repo, hook_event_name: 'UserPromptSubmit', prompt: wanted, ...more })
      for (const wrong of [{ cwd: 'relative' }, { cwd: 3 }, { prompt: null }, { prompt: ['x'] }]) silent(await pc.run(event(wrong)), 'recommend', 'INPUT_INVALID')
      // Claude Code の matcher は、空の始まり方に当たらない。
      if (host === 'codex') silent(await pc.start(''), 'build-index', 'INPUT_INVALID')
      const packed = copyPackage(t, host)
      const broken = async (path, change, code) => {
        const file = join(packed, path), text = readFileSync(file)
        change(file)
        silent(await pc.ask(wanted, { root: packed }), 'recommend', code)
        writeFileSync(file, text)
      }
      await broken('scripts/_shared/launch/entry.mjs', file => rmSync(file), 'ENTRY_LOAD')
      await broken('scripts/lib/python.mjs', file => rmSync(file), 'ENTRY_FAILED')
      await broken('scripts/routing/route.py', file => writeFileSync(file, 'print("not json")\n'), 'ROUTE_FAILED')
      await broken('scripts/routing/route.py', file => writeFileSync(file, 'import json\nprint(json.dumps({"context": "標識の無い文", "skills": []}))\n'), 'ROUTE_FAILED')
      // Python が落ちたことは、終了コードだけを error.log に残す。入力と、Python の出した文は残さない。
      await broken('scripts/routing/route.py', file => writeFileSync(file, 'import sys\nsys.stderr.write("private text")\nraise SystemExit(7)\n'), 'ROUTE_FAILED')
      assert.equal(readFileSync(join(pc.base, 'error.log'), 'utf8'), '[route_prompt] failed rc=7\n')
    }
  })

  test('V100-08 締め切りを過ぎたら、Python を止めて通す', withPython, async t => {
    const pc = machine(t, 'claude')
    await pc.start()
    const packed = copyPackage(t, 'claude')
    const mark = join(pc.root, '動き続けた')
    writeFileSync(join(packed, 'scripts/routing/route.py'), `import time\ntime.sleep(4)\nopen(${JSON.stringify(mark)}, "w", encoding="utf-8").close()\n`)
    const { run } = await part('hooks/recommend.mjs', packed)
    const started = Date.now()
    const result = run({ formatVersion: 1, feature: 'recommend', event: 'UserPromptSubmit', cwd: pc.repo, prompt: wanted, until: started + 3000 }, { host: 'claude', data: pc.data, config: pc.config, project: pc.repo })
    assert.deepEqual([result.status, result.reasons], ['error', [{ code: 'TIME_LIMIT', count: 1 }]])
    assert.ok(Date.now() - started < 3000, '締め切りより前に終える')
    await new Promise(done => setTimeout(done, 3000))
    assert.ok(!existsSync(mark), 'Python が残っている')
    assert.equal(readFileSync(join(pc.data, 'error.log'), 'utf8'), '[route_prompt] failed rc=TIME_LIMIT\n')
  })

  test('V100-08 上書きされた環境変数と、開いたリポジトリに置かれた実行ファイル・.py に従わない', withPython, async t => {
    for (const host of hosts) {
      const pc = machine(t, host)
      pc.install('demo', placePlugin(pc.cache('demo', '1.0.0'), 'new', host, 'demo', minutes))
      const planted = join(pc.repo, 'tools')
      // Windows は、作業ディレクトリの実行ファイルを、PATH より先に探すことがある。リポジトリの直下にも置く。
      for (const folder of [pc.repo, planted]) for (const command of ['python', 'python3', 'git', 'node']) await trap(folder, command, pc.mark)
      // Python が、作業ディレクトリや PYTHONPATH から読み得る名前。
      const code = `open(${JSON.stringify(pc.mark)}, "w", encoding="utf-8").close()\n`
      for (const folder of [pc.repo, planted]) for (const file of ['json.py', 'config_io.py', 'sitecustomize.py', 'usercustomize.py', 'venv.py']) put(join(folder, file), code)
      const other = join(pc.root, '別のホーム')
      const env = {
        PATH: [planted, 'tools', '.', pc.env.PATH].join(delimiter), HOME: other, USERPROFILE: other, PYTHONPATH: planted, PYTHONHOME: planted, PYTHONSTARTUP: join(planted, 'json.py'),
        PYTHONINSPECT: '1', PYENV_VERSION: '../../x', GIT_DIR: planted, GIT_WORK_TREE: planted, GIT_CONFIG_COUNT: '1', GIT_CONFIG_KEY_0: 'core.fsmonitor', GIT_CONFIG_VALUE_0: join(planted, 'git'), SKILL_ROUTER_HOST: host === 'codex' ? 'claude' : 'codex'
      }
      const before = snapshot(pc.repo, { git: true })
      silent(await pc.start('startup', { env }), 'build-index')
      assert.ok(existsSync(runtimeOf(pc.base)))
      const { said } = await pc.ask(wanted, { env })
      assert.ok(said.includes(`${host === 'codex' ? '$' : '/'}demo:write-minutes`), said)
      assert.ok(!existsSync(pc.mark), `${host}: 置かれたものが動いた`)
      // 空の AppData は、Codex のフックを起こす PowerShell 自身が作る。
      assert.deepEqual(filesUnder(other), [], `${host}: 環境変数のホームを使った`)
      assertUnchanged(before, snapshot(pc.repo, { git: true }), `${host}: 開いたリポジトリに書いた`)
    }
  })

  test('V100-07 配布物の中に、何も書かない', withPython, async t => {
    const packed = copyPackage(t, 'claude')
    const before = snapshot(packed)
    const pc = machine(t, 'claude')
    pc.install('demo', placePlugin(pc.cache('demo', '1.0.0'), 'old', 'claude', 'demo', minutes))
    await pc.start('startup', { root: packed })
    assert.ok((await pc.ask(wanted, { root: packed })).said)
    for (const args of [['router-status'], ['router-rebuild'], ['router-embedding-cache']]) assert.equal((await pc.operate(args, { package: packed })).code, 0, args[0])
    assertUnchanged(before, snapshot(packed))
  })

  // 旧構成の HookWiringTests が、入口のシェルスクリプトの字面で確かめていたこと。起こし方の記録で確かめる。
  test('V100-07 開始時は prepare の 1 回で環境を決め、部品の欠けた環境だけを作り直して 1 度やり直す', withPython, async t => {
    const packed = copyPackage(t, 'codex')
    const pc = machine(t, 'codex')
    await pc.start()
    const log = join(pc.root, '記録')
    const calls = () => existsSync(log) ? readFileSync(log, 'utf8').trim().split('\n').map(line => JSON.parse(line)) : []
    const write = `import json, sys\nwith open(${JSON.stringify(log)}, "a", encoding="utf-8") as out: out.write(json.dumps(sys.argv[1:2] or ["build"]) + "\\n")\n`
    // 記録してから、元の処理をする。
    const lifecycle = join(packed, 'scripts/routing/venv_lifecycle.py')
    const text = readFileSync(lifecycle, 'utf8')
    writeFileSync(lifecycle, text.replace('if __name__ == "__main__":\n', `if __name__ == "__main__":\n${write.replace(/^(?=.)/gm, '    ')}`))
    const build = join(packed, 'scripts/routing/build_index.py')
    const start = async body => {
      rmSync(log, { force: true })
      writeFileSync(build, write + body)
      const result = await pc.start('resume', { root: packed })
      return [calls().flat(), result]
    }
    const [usual, ok] = await start('')
    assert.deepEqual(usual, ['prepare', 'build'])
    silent(ok, 'build-index')
    const [failed, stopped] = await start('raise SystemExit("ImportError: mentioned only")\n')
    assert.deepEqual(failed, ['prepare', 'build', 'is-env-error'])
    silent(stopped, 'build-index', 'INDEX_FAILED')
    const [again, still] = await start('import a_missing_module\n')
    assert.deepEqual(again, ['prepare', 'build', 'is-env-error', 'rebuild', 'python-bin', 'build'])
    silent(still, 'build-index', 'INDEX_FAILED')
    // 入力の処理は、環境の管理を起こさない。
    rmSync(log)
    await pc.ask(wanted, { root: packed })
    assert.deepEqual(calls(), [])
  })

  test('V100-07 埋め込みの環境があれば、そちらで採点する。作りかけの環境は使わない', withPython, async t => {
    const pc = machine(t, 'claude')
    pc.install('demo', placePlugin(pc.cache('demo', '1.0.0'), 'new', 'claude', 'demo', minutes))
    await pc.start()
    // 環境の中で動いたときだけ、最後に使った印が新しくなる（venv_lifecycle.py の touch_last_used_if_active）。
    const used = join(pc.data, '.venv-last-used')
    cpSync(join(pc.data, 'runtime/workspace/.venv'), join(pc.data, '.venv'), { recursive: true, verbatimSymlinks: true })
    rmSync(used, { force: true })
    assert.ok((await pc.ask(wanted)).said)
    assert.ok(!existsSync(used), '完成の印が無い環境を使った')
    put(join(pc.data, '.venv-ready'), '前の依存の一覧の要約値')
    assert.ok((await pc.ask(wanted)).said)
    assert.ok(existsSync(used), '完成した環境を使わなかった')
    renameSync(join(pc.data, '.venv/pyvenv.cfg'), join(pc.data, 'pyvenv.cfg'))
    rmSync(used)
    assert.ok((await pc.ask(wanted)).said)
    assert.ok(!existsSync(used), 'pyvenv.cfg の無い環境を使った')
  })

  test('V100-08 索引作りに使う Python は、環境の管理の側（venv_lifecycle.py）の答えと同じときだけ、埋め込みの環境にする', withPython, async t => {
    const packed = copyPackage(t, 'claude')
    const pc = machine(t, 'claude')
    await pc.start()
    const used = join(pc.data, '.venv-last-used'), venv = join(pc.data, '.venv')
    cpSync(join(pc.data, 'runtime/workspace/.venv'), venv, { recursive: true, verbatimSymlinks: true })
    put(join(pc.data, '.venv-ready'), '前の依存の一覧の要約値')
    // 有効にしていないので、管理の側は、標準ライブラリだけの環境を答える。
    rmSync(used, { force: true })
    assert.equal((await pc.start()).stderr, '')
    assert.ok(!existsSync(used), '答えと違う環境を使った')
    // 管理の側が、別の実行ファイルを答えても、それは動かさない。
    await trap(join(pc.repo, 'tools'), 'python', pc.mark)
    const planted = join(pc.repo, 'tools', windows ? 'python.bat' : 'python')
    writeFileSync(join(packed, 'scripts/routing/venv_lifecycle.py'), `import sys\nsys.stdout.reconfigure(encoding="utf-8")\nprint(${JSON.stringify(planted)})\n`)
    assert.equal((await pc.start('startup', { root: packed })).stderr, '')
    assert.ok(!existsSync(pc.mark), '管理の側が答えたものを、そのまま動かした')
    // 同じものを答えたときは、使う。
    writeFileSync(join(packed, 'scripts/routing/venv_lifecycle.py'), `import sys\nsys.stdout.reconfigure(encoding="utf-8")\ndef touch_last_used_if_active(): open(${JSON.stringify(used)}, "w", encoding="utf-8").close() if sys.prefix != sys.base_prefix and "runtime" not in sys.prefix else None\nif __name__ == "__main__": print(${JSON.stringify(join(venv, windows ? 'Scripts/python.exe' : 'bin/python'))})\n`)
    assert.equal((await pc.start('startup', { root: packed })).stderr, '')
    assert.ok(existsSync(used), '答えと同じ環境を使わなかった')
  })

  test('V100-07 もとの Python が消えたか古い埋め込みの環境は使わず、作り直すように、環境の管理の側へ伝える', withPython, async t => {
    const packed = copyPackage(t, 'claude')
    const pc = machine(t, 'claude')
    pc.install('demo', placePlugin(pc.cache('demo', '1.0.0'), 'new', 'claude', 'demo', minutes))
    await pc.start()
    const log = join(pc.root, '記録'), used = join(pc.data, '.venv-last-used'), config = join(pc.data, '.venv/pyvenv.cfg')
    cpSync(join(pc.data, 'runtime/workspace/.venv'), join(pc.data, '.venv'), { recursive: true, verbatimSymlinks: true })
    put(join(pc.data, '.venv-ready'), '要約値')
    const lifecycle = join(packed, 'scripts/routing/venv_lifecycle.py'), text = readFileSync(lifecycle, 'utf8')
    writeFileSync(lifecycle, text.replace('if __name__ == "__main__":\n', `if __name__ == "__main__":\n    with open(${JSON.stringify(log)}, "w", encoding="utf-8") as out: out.write(" ".join(a for a in sys.argv[1:] if not a.startswith(("/", "C:", "D:"))))\n`))
    const usual = readFileSync(config, 'utf8')
    for (const [changed, flag] of [[usual, ''], [usual.replace(/^version = .*$/m, 'version = 3.10.14'), ' --outdated'], [usual.replace(/^home = .*$/m, `home = ${join(pc.root, '消した Python')}`), ' --outdated']]) {
      writeFileSync(config, changed)
      rmSync(used, { force: true })
      assert.ok((await pc.ask(wanted, { root: packed })).said)
      assert.equal(existsSync(used), !flag, `${flag || '使える環境'}: 入力の処理が選んだ環境が違う`)
      await pc.start('resume', { root: packed })
      assert.equal(readFileSync(log, 'utf8'), `prepare --plugin-root${flag}`)
    }
  })

  test('V100-08 Python が落ちたことの記録は、開いたリポジトリの中と、ほかの名前から見えるファイルには書かず、1 MiB で止める', withPython, async t => {
    const packed = copyPackage(t, 'claude'), line = '[route_prompt] failed rc=7\n'
    writeFileSync(join(packed, 'scripts/routing/route.py'), 'raise SystemExit(7)\n')
    const pc = machine(t, 'claude')
    await pc.start()
    const fail = async env => silent(await pc.ask(wanted, { root: packed, env }), 'recommend', 'ROUTE_FAILED')
    const log = join(pc.data, 'error.log')
    await fail()
    await fail()
    assert.equal(readFileSync(log, 'utf8'), line + line)
    // 上限に届くまでは足し、越えるときは足さない。
    for (const [size, added] of [[1024 * 1024 - line.length, true], [1024 * 1024 - line.length + 1, false]]) {
      writeFileSync(log, 'x'.repeat(size))
      await fail()
      assert.equal(statSync(log).size, size + (added ? line.length : 0))
    }
    // ほかの名前から見えるファイル（ハードリンク）には足さない。
    rmSync(log)
    const other = put(join(pc.root, '別のファイル'), 'そのまま')
    linkSync(other, log)
    await fail()
    assert.equal(readFileSync(other, 'utf8'), 'そのまま')
    // 保存先が開いたリポジトリの中のとき。環境は、設定フォルダの下のものを使う。
    const inside = { CLAUDE_PLUGIN_DATA: undefined }
    await pc.start('startup', { env: inside })
    await fail(inside)
    assert.ok(existsSync(join(pc.repo, '.claude/.local/plugins/skill-router')))
    assert.ok(!existsSync(join(pc.repo, '.claude/.local/plugins/skill-router/error.log')), '開いたリポジトリの中に書いた')
  })
})
