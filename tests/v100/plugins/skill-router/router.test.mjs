// 自動推薦の操作（scripts/commands/router.mjs）と、フックとの受け渡し。
// 期待の根拠: 旧構成の専用の試験（tests/parity/router.mjs、tests/business/paired/router-safety.mjs、router-toggle.mjs）。
// 保存先が Git の除外の設定に入っていないときは、旧構成と違い、止めずに続けて知らせる（inventory-ignore-stops.md の停-47〜49）。
import assert from 'node:assert/strict'
import { existsSync, mkdirSync, readFileSync, renameSync, utimesSync, writeFileSync } from 'node:fs'
import { delimiter, dirname, join } from 'node:path'
import { describe, test } from 'node:test'
import { hosts } from '../../support/fire.mjs'
import { linkDirectory } from '../../support/links.mjs'
import { assertUnchanged, filesUnder, git, initialize, launch, snapshot } from '../../support/repo.mjs'
import { machine, placePlugin, put, python, scriptsOf, trap, withPython } from './support.mjs'

const read = path => JSON.parse(readFileSync(path, 'utf8'))
const wanted = 'invoice export 日本語 見積書 作成'
const skill = 'finance:estimate'
const refusal = 'skill-router: toggle failed. Check permissions, links and tracked storage.\n'

// 操作を 1 つ起こし、終了コードを確かめる。
async function operate(pc, args, code = 0, options) {
  const result = await pc.operate(args, options)
  assert.equal(result.code, code, `${pc.host} ${args.join(' ')}: ${result.stderr || result.stdout}`)
  return result
}
const answer = async (...given) => JSON.parse((await operate(...given)).stdout)
const names = path => read(path).skills.map(item => item.qualified_name)

// 見積書のプラグインを 1 つ入れた端末。Codex の manifest は、1 つのスキルだけを選ぶ。
function finance(t, host) {
  const pc = machine(t, host)
  const folder = pc.cache('finance', '1.0.0')
  placePlugin(folder, 'old', host, 'finance', { estimate: `「${wanted}」を作成する。`, ...(host === 'codex' && { unlisted: 'hidden' }) },
    host === 'codex' ? { '.codex-plugin/plugin.json': { name: 'finance', skills: './skills/estimate/' } } : {})
  pc.install('finance', folder)
  return { pc, folder, call: (host === 'codex' ? '$' : '/') + skill, index: async () => join(pc.base, (await answer(pc, ['router-status'])).snapshot) }
}

describe('skill-router の操作', { concurrency: 4 }, () => {
  test('V100-07 両ホストで、索引・推薦・操作が同じ流れで動き、判定と点数が同じになる', withPython, async t => {
    const totals = await Promise.all(hosts.map(async host => {
      const { pc, call, index } = finance(t, host)
      const said = async (text = wanted, options) => (await pc.ask(text, options)).said
      assert.equal(await said(), null)
      assert.ok(!existsSync(join(pc.base, 'runtime')), '入力の処理が、環境を作った')
      await operate(pc, ['router-rebuild', 'unexpected'], 2)
      await pc.start()
      assert.ok(existsSync(join(pc.base, 'runtime/workspace/.venv/pyvenv.cfg')))
      assert.ok(!existsSync(join(pc.base, '.venv')), '埋め込みの環境は、有効にするまで作らない')

      // ここから先は、PATH の Python を使わない。
      for (const command of ['python', 'python3']) await trap(join(pc.root, 'shim'), command, pc.mark)
      pc.env.PATH = join(pc.root, 'shim') + delimiter + pc.env.PATH
      const file = await index()
      assert.match(file, /index-[0-9a-f]{32}\.json$/)
      assert.deepEqual(read(file).inverted.index.invoice, [skill])
      assert.deepEqual(names(file), [skill])
      assert.ok((await said()).includes(call))
      assert.equal(await said(`${call} ${wanted}`), null, '利用者が自分で呼んだ入力には、何も足さない')
      const status = await answer(pc, ['router-status'])
      assert.deepEqual([status.toggle, status.base, status.venv_base, status.ignored], ['on', pc.base, pc.base, null])
      assert.equal(Object.values(status.recent).reduce((sum, count) => sum + count, 0), 1)

      // 止めている間は、推薦せず、索引も作り直さない。
      assert.equal((await operate(pc, ['router-toggle', 'off'])).stdout, `skill-router toggled OFF (flag: ${join(pc.base, 'disabled')})\n`)
      assert.equal((await answer(pc, ['router-status'])).toggle, 'off')
      assert.equal(await said(), null)
      const before = readFileSync(file)
      await pc.start()
      assert.ok(before.equals(readFileSync(file)))
      assert.equal((await operate(pc, ['router-toggle', 'on'])).stdout, 'skill-router toggled ON (cleared 1 flag(s))\n')
      assert.equal((await operate(pc, ['router-toggle'])).stdout, 'skill-router: ON\n')
      assert.equal((await operate(pc, ['router-rebuild'])).stdout, '')
      assert.ok(!before.equals(readFileSync(file)))

      // 埋め込みのキャッシュ。候補を見せるだけでは消さず、モデルは残す。
      const cache = join(pc.base, 'embeddings_cache')
      put(join(cache, 'manifest.json'), { entries: { [skill]: { model: 'sample', idx: 0 } } })
      put(join(cache, 'models/keep.txt'), 'sample')
      assert.equal((await answer(pc, ['router-embedding-cache', '--show', skill])).entry.idx, 0)
      const clear = await answer(pc, ['router-embedding-cache', '--clear'])
      assert.deepEqual([clear.applied, clear.clear], [false, ['manifest.json']])
      assert.equal((await answer(pc, ['router-embedding-cache'])).entries, 1)
      assert.equal((await answer(pc, ['router-embedding-cache', '--clear', '--apply', clear.digest])).applied, true)
      assert.equal((await answer(pc, ['router-embedding-cache'])).entries, 0)
      assert.ok(existsSync(join(cache, 'models/keep.txt')))

      assert.ok(!existsSync(pc.mark), 'PATH の Python を使った')
      assert.ok(!existsSync(join(pc.root, host === 'codex' ? '.claude' : '.codex')), '別のホストの場所に触れた')
      return [status.recent, status.scores]
    }))
    assert.deepEqual(totals[0], totals[1])
  })

  test('V100-08 無効にしたもの、別の案件だけに入れたものは、古い索引が残っていても勧めない', withPython, async t => {
    const id = 'finance@market'
    const codex = async () => {
      const { pc, folder, index } = finance(t, 'codex')
      await pc.start()
      assert.ok((await pc.ask(wanted)).said)
      const settings = join(pc.config, 'config.toml'), enabled = `[plugins."${id}"]\nenabled = true\n`
      put(settings, `${enabled}\n[[skills.config]]\npath = ${JSON.stringify(join(folder, 'skills/estimate/SKILL.md'))}\nenabled = false\n`)
      assert.equal((await pc.ask(wanted)).said, null, '止めたスキルを勧めた')
      put(settings, enabled.replace('true', 'false'))
      assert.equal((await pc.ask(wanted)).said, null, '止めたプラグインを勧めた')
      const file = await index()
      assert.deepEqual(names(file), [skill], '索引は、まだ古いまま')
      await operate(pc, ['router-rebuild'])
      assert.deepEqual(names(file), [])
      // 版が 2 つあって決められないものは、対象にしない。
      put(settings, enabled)
      await operate(pc, ['router-rebuild'])
      assert.deepEqual(names(file), [skill])
      placePlugin(pc.cache('finance', '2.0.0'), 'new', 'codex', 'finance', { estimate: '別の版' })
      assert.equal((await pc.ask(wanted)).said, null, '版を決められないのに勧めた')
    }
    const claude = async () => {
      const { pc, folder, index } = finance(t, 'claude')
      const other = join(pc.root, '別の案件')
      const registry = join(pc.config, 'plugins/installed_plugins.json'), project = join(pc.repo, '.claude/settings.local.json')
      const register = (...items) => put(registry, { version: 2, plugins: { [id]: items } })
      const local = value => put(project, value === undefined ? {} : { enabledPlugins: { [id]: value } })
      mkdirSync(other)
      const another = placePlugin(pc.cache('finance', '2.0.0'), 'old', 'claude', 'finance', { other: 'Wrong project' })
      const here = { installPath: folder, scope: 'project', projectPath: pc.repo, installedAt: '2025-01-01T00:00:00Z' }
      register(here, { ...here, installPath: another, projectPath: other, installedAt: '2026-01-01T00:00:00Z' })
      await pc.start()
      const file = await index()
      assert.deepEqual(names(file), [skill], '別の案件の、新しいほうを選んだ')
      assert.ok((await pc.ask(wanted)).said)
      register({ ...here, projectPath: other })
      assert.equal((await pc.ask(wanted)).said, null, '別の案件だけに入れたものを勧めた')
      register(here)
      // 案件の側の設定で止めたものも、値が真偽値でないものも、勧めず、索引にも入れない。
      for (const value of [false, null]) {
        local(value)
        assert.equal((await pc.ask(wanted)).said, null, `${value}: 止めたものを勧めた`)
        await operate(pc, ['router-rebuild'])
        assert.deepEqual(names(file), [], String(value))
        local()
        await operate(pc, ['router-rebuild'])
        assert.deepEqual(names(file), [skill])
      }
      put(join(pc.config, 'settings.json'), { enabledPlugins: { [id]: false } })
      assert.equal((await pc.ask(wanted)).said, null, '止めたプラグインを勧めた')
      put(registry, { version: 2, plugins: {} })
      await operate(pc, ['router-rebuild'])
      assert.deepEqual(names(file), [])
    }
    await Promise.all([codex(), claude()])
  })

  test('V100-13 記録とキャッシュの整理は、見せた候補と同じときだけ消す', withPython, async t => {
    const pc = machine(t, 'codex')
    const at = path => join(pc.base, path)
    const secret = '残してはいけない文'
    const age = path => { utimesSync(path, 1, 1); utimesSync(dirname(path), 1, 1) }
    const session = name => put(at(`sessions/${name}/prompts.jsonl`), secret)
    const run = async (args, code = 0, options) => {
      const { stdout, stderr } = await operate(pc, args, code, options)
      assert.ok(!(stdout + stderr).includes(secret), '入力の本文を出した')
      return code ? null : JSON.parse(stdout)
    }
    const clean = ['router-status', '--clean'], clear = ['router-embedding-cache', '--clear']
    const legacy = async (args, code) => {
      const env = { SKILL_ROUTER_HOST: 'codex', CODEX_HOME: pc.config }
      const result = await launch(python, ['-I', '-B', '-X', 'utf8', join(scriptsOf('codex'), 'commands/clean_old_sessions.py'), pc.base, ...args], { env })
      assert.equal(result.code, code, result.stderr)
      return code ? null : JSON.parse(result.stdout)
    }

    const old = session('old'), recent = session('recent'), foreign = put(at('sessions/mixed/note.txt'), '別の用途')
    for (const path of [old, foreign]) age(path)
    const first = await run(clean)
    assert.deepEqual([first.expired_sessions, first.applied], [['old'], false])
    assert.match(first.digest, /^[a-f0-9]{64}$/)
    await run([...clean, '--apply'], 1)
    await legacy(['--apply'], 1)
    // 同じ場所でも、違うホストの照合値は使えない。
    await run([...clean, '--apply', first.digest], 1, { as: 'claude', env: { CLAUDE_PLUGIN_DATA: pc.base } })
    age(recent) // 承認を待つ間に、もう 1 つが期限を過ぎる。
    await run([...clean, '--apply', first.digest], 1)
    await legacy(['--apply', first.digest], 1)
    assert.ok(existsSync(old) && existsSync(recent))
    const current = await legacy([], 0)
    assert.deepEqual(current.expired_sessions, ['old', 'recent'])
    assert.equal((await run([...clean, '--apply', current.digest])).applied, true)
    assert.ok(!existsSync(old) && !existsSync(recent) && existsSync(foreign))

    const model = put(at('embeddings_cache/models/model.onnx'), 'keep'), vector = put(at('embeddings_cache/vectors.npz'), 'abc'), manifest = at('embeddings_cache/manifest.json')
    age(vector)
    const previous = await run(clear)
    await run([...clear, '--apply'], 1)
    writeFileSync(vector, 'xyz')
    age(vector) // 名前・大きさ・時刻が同じで、中身だけが違う。
    await run([...clear, '--apply', previous.digest], 1)
    const next = await run(clear)
    put(manifest, '{}')
    await run([...clear, '--apply', next.digest], 1)
    assert.equal(readFileSync(vector, 'utf8'), 'xyz')
    assert.ok(existsSync(manifest))
    assert.equal((await run([...clear, '--apply', (await run(clear)).digest])).applied, true)
    assert.ok(!existsSync(vector) && !existsSync(manifest) && existsSync(model))

    // リンクを通る置き場では、動かない。
    linkDirectory(pc.root, 'other', pc.base)
    await run(clear, 1, { as: 'claude', env: { CLAUDE_PLUGIN_DATA: join(pc.root, 'other') } })
    renameSync(at('sessions'), join(pc.root, '移した記録'))
    linkDirectory(pc.base, 'sessions', join(pc.root, '移した記録'))
    await run(clean, 1)
    assert.ok(existsSync(join(pc.root, '移した記録/mixed/note.txt')))
  })

  test('V100-12 停止と再開。未除外なら続けて足す行を知らせ、追跡済みの印には触れない', async t => {
    await Promise.all(hosts.map(async host => {
      const pc = machine(t, host)
      const local = `.${host}/.local/plugins/skill-router`, flag = join(pc.repo, local, 'disabled')
      for (const folder of [pc.repo, join(pc.repo, 'tools')]) await trap(folder, 'git', pc.mark)
      // 設定フォルダを、開いたリポジトリの中に置く（設定を Git で管理している場合）。
      const inside = { CLAUDE_PLUGIN_DATA: undefined, CODEX_HOME: join(pc.repo, '.codex'), PATH: [join(pc.repo, 'tools'), 'tools', pc.env.PATH].join(delimiter) }
      const toggle = async (action, more) => (await operate(pc, ['router-toggle', action], 0, { env: { ...inside, ...more } })).stdout
      const refuse = async (action, more) => {
        const { stdout, stderr } = await operate(pc, ['router-toggle', action], 1, { env: { ...inside, ...more } })
        assert.deepEqual([stdout, stderr], ['', refusal], `${host} ${action}`)
      }
      const rules = readFileSync(join(pc.repo, '.gitignore'), 'utf8')
      const [done, notice, ...rest] = (await toggle('off')).split('\n')
      assert.equal(done, `skill-router toggled OFF (flag: ${flag})`)
      assert.ok(notice.startsWith('ignored: false') && notice.includes(` /.${host}/.local/ `), notice)
      assert.deepEqual(rest, [''])
      assert.equal(readFileSync(flag, 'utf8'), '')
      assert.equal(await toggle('status'), 'skill-router: OFF\n')
      assert.equal(await toggle('on'), 'skill-router toggled ON (cleared 1 flag(s))\n')
      assert.equal(await toggle('on'), 'skill-router toggled ON (cleared 0 flag(s))\n')
      assert.ok(!existsSync(flag))
      assert.equal(readFileSync(join(pc.repo, '.gitignore'), 'utf8'), rules, '利用者の .gitignore を変えた')

      put(join(pc.repo, '.gitignore'), `/.${host}/.local/\n`)
      assert.equal(await toggle('off'), `skill-router toggled OFF (flag: ${flag})\n`)
      git(pc.repo, 'add', '--force', '--', `${local}/disabled`)
      // 何も追跡していない別のリポジトリや、空の索引を指す変数があっても、追跡済みと分かる。
      const unrelated = join(pc.root, 'unrelated')
      mkdirSync(unrelated)
      initialize(unrelated)
      const before = snapshot(pc.root, { git: true })
      await refuse('on', { GIT_DIR: join(unrelated, '.git'), GIT_WORK_TREE: pc.repo })
      await refuse('on', { GIT_INDEX_FILE: join(unrelated, 'index') })
      await refuse('off')
      assertUnchanged(before, snapshot(pc.root, { git: true }), host)
      if (host === 'claude') {
        // 後ろの場所の印が追跡済みなら、前の場所の印も消さない。
        const layered = { CLAUDE_PLUGIN_DATA: pc.data }
        await toggle('off', layered)
        await refuse('on', layered)
        assert.ok(existsSync(join(pc.data, 'disabled')))
      }
      // Git の外の置き場では、除外を尋ねない。開いたリポジトリの印には触れない。
      const outside = { CLAUDE_PLUGIN_DATA: join(pc.root, '別の置き場'), CODEX_HOME: join(pc.root, '別の置き場'), CLAUDE_PROJECT_DIR: pc.root }
      assert.equal((await toggle('off', outside)).split('\n').length, 2)
      assert.equal(await toggle('status', outside), 'skill-router: OFF\n')
      await toggle('on', outside)
      assert.equal(await toggle('status', outside), 'skill-router: ON\n')
      assert.ok(existsSync(flag))
      assert.ok(!existsSync(pc.mark), '開いたリポジトリの git を使った')
    }))
  })

  test('V100-12 未除外の置き場でも、索引・推薦・記録を続けて状態を返す。追跡済みなら、何も読まず、書かない', withPython, async t => {
    const { pc, call } = finance(t, 'claude')
    const env = { CLAUDE_PLUGIN_DATA: undefined }
    const base = join(pc.repo, '.claude/.local/plugins/skill-router')
    const rules = readFileSync(join(pc.repo, '.gitignore'), 'utf8')
    await pc.start('startup', { env })
    const state = await answer(pc, ['router-status'], 0, { env })
    assert.deepEqual([state.base, state.venv_base, state.ignored, state.ignore_line], [base, join(pc.config, '.local/plugins/skill-router'), false, '/.claude/.local/'])
    assert.ok(state.snapshot && state.stats.total_skills_indexed === 1)
    assert.ok((await pc.ask(wanted, { env })).said.includes(call))
    // 記録を残すときに、置き場の中に自分の .gitignore を置く。利用者のものは変えない。
    assert.ok(existsSync(join(base, 'sessions')) && existsSync(join(base, '.gitignore')))
    const after = await answer(pc, ['router-status'], 0, { env })
    assert.deepEqual([after.ignored, 'ignore_line' in after, Object.keys(after.recent).length], [true, false, 1])
    assert.equal(readFileSync(join(pc.repo, '.gitignore'), 'utf8'), rules)
    // 追跡されていれば、受け取ったリポジトリの内容かもしれないので、使わない。
    git(pc.repo, 'add', '--force', '--', '.claude')
    const before = snapshot(base)
    assert.equal((await pc.ask(wanted, { env })).said, null)
    await pc.start('startup', { env })
    assertUnchanged(before, snapshot(base))
  })

  test('V100-08 引数の誤りは終了コード 2、動けないときは 1 と理由コード。どちらも、何も書かない', async t => {
    for (const host of hosts) {
      const pc = machine(t, host)
      const before = snapshot(pc.root)
      for (const args of [['router-toggle', 'both'], ['router-toggle', 'OFF'], ['router-toggle', 'on', 'now'], ['router-rebuild', '--apply'], ['unknown'], ['--help']]) {
        const { stdout, stderr } = await operate(pc, args, 2)
        assert.equal(stdout, '')
        assert.match(stderr, /^使い方: node router\.mjs <claude\|codex> /)
      }
      await operate(pc, ['router-status'], 2, { as: 'copilot' })
      const missing = async (code, env) => assert.equal((await operate(pc, ['router-status'], 1, { env })).stderr, `skill-router: 操作できない（${code}）\n`)
      await missing('PYTHON_MISSING', { PATH: pc.root })
      await missing('PLACE_UNKNOWN', { CLAUDE_PLUGIN_DATA: undefined, CLAUDE_PROJECT_DIR: pc.root, CLAUDE_CONFIG_DIR: 'relative', CODEX_HOME: 'relative' })
      assert.equal((await operate(pc, ['router-toggle', 'on'], 1, { env: { CLAUDE_CONFIG_DIR: 'relative', CODEX_HOME: 'relative' } })).stderr, refusal)
      // 専用のデータ領域は、使えるかを見るために作る。中には何も置かない。
      assert.deepEqual(filesUnder(pc.data), [])
      assertUnchanged(before, snapshot(pc.root, { except: ['data'] }), host)
    }
  })
})
