// anaguma の配布物の構成と、入口（bb.sh）が作業フォルダを作る前に止まる場面。Python は使わない。
// 期待値は、利用者の決定（配布先は Claude Code だけ、ライセンスは MIT のまま、報告書の素材は audit-report の assets/）と、README の動作要件から決める。
import assert from 'node:assert/strict'
import { chmodSync, existsSync, readFileSync, readdirSync } from 'node:fs'
import { join, posix } from 'node:path'
import { describe, test } from 'node:test'
import { allTargets, filesUnder, has, launch, readJson, readText, repository, temporary, windows, write } from '../../support/repo.mjs'
import { bash, covers, groups, isolated, plugin, slashed } from './place.mjs'

const skills = ['audit-config', 'audit-deps', 'audit-report', 'audit-retest', 'audit-scope', 'audit-static', 'maintain-references', 'orchestrator-audit']

// 文書の綴り（head は scripts/ の前）が指す場所。<スキルのフォルダ> は SKILL.md のあるフォルダ、ほかの <…> と ${…} はプラグインのルート、
// ../ は文書から。頭の無い綴りは、ルートとスキルのどちらでもよい。スキルの外の文書では、どれかのスキルにあればよい。
function places(document, head, path) {
  if (head.startsWith('.')) return [posix.join(posix.dirname(document), head, path)]
  const [, base, skill] = /^(<[^>]*>\/|\$\{[^}]*\}\/|\/|)(skills\/[^/]+\/|)$/.exec(head) ?? []
  if (base === undefined) return []
  if (skill) return [skill + path]
  const own = /^skills\/[^/]+\//.exec(document)?.[0]
  const inSkill = (own ? [own] : skills.map(name => `skills/${name}/`)).map(folder => folder + path)
  if (base === '<スキルのフォルダ>/') return inSkill
  return base.length > 1 ? [path] : [path, ...inSkill]
}

describe('anaguma 配布物の構成', () => {
  test('配布先は Claude Code だけ', () => {
    assert.deepEqual(allTargets.filter(target => has(repository, `distributions/${target}/anaguma`)), ['claude-code'])
    assert.deepEqual(readdirSync(join(repository, 'client-adapters')).filter(target => has(repository, `client-adapters/${target}/anaguma`)), ['claude-code'])
    assert.deepEqual(Object.keys(readJson(repository, 'sources/anaguma/targets.json').targets), ['claude-code'])
  })

  test('スキル・コマンド・役割・フック・素材・ホストの補足がそろう', () => {
    assert.deepEqual(readdirSync(join(plugin, 'skills')).sort(), skills)
    assert.deepEqual(readdirSync(join(plugin, 'commands')).sort(), ['audit.md', 'check-refs.md', 'retest.md'])
    assert.deepEqual(readdirSync(join(plugin, 'agents')).sort(), ['config-auditor.md', 'dependency-analyst.md', 'finding-verifier.md', 'static-reviewer.md'])
    for (const path of ['hooks/hooks.json', 'hooks/run.mjs', 'scripts/_shared/launch/launch.sh', 'scripts/_shared/launch/entry.mjs', 'references/host.md', 'skills/audit-report/assets/css/report.css', 'skills/audit-report/assets/js/report.js']) assert.ok(has(plugin, path), path)
    const { license, hooks } = readJson(plugin, '.claude-plugin/plugin.json')
    assert.deepEqual({ license, hooks }, { license: 'MIT', hooks: undefined }) // 既定の置き場の hooks/hooks.json を、二重に指さない
    assert.match(readText(plugin, 'LICENSE'), /^MIT License/)
  })

  test('利用者が動かす自己試験の一式が入っている', () => {
    const files = filesUnder(join(plugin, 'scripts'))
    for (const path of ['entry/bb.sh', 'tests/run_all.py', 'hooks/tests/test_hooks.sh', 'checks/distribution.py']) assert.ok(files.includes(path), path)
    // 正本にある試験を、1 つも落とさない。
    for (const folder of ['tests', 'hooks/tests']) {
      const packed = files.filter(path => path.startsWith(`${folder}/`))
      assert.deepEqual(packed, filesUnder(join(repository, 'sources/anaguma/core/scripts', folder)).map(path => `${folder}/${path}`), folder)
      assert.ok(packed.length > 0, folder)
    }
  })

  test('評価例と、旧い置き場と、実行の跡が入っていない', () => {
    const wrong = filesUnder(plugin).filter(path => /(?:^|\/)(?:evals|adapters|__pycache__|\.codex-plugin)\/|^assets\/|^references\/(?:scripts|hosts)\/|^skills\/[^/]+\/references\/scripts\/|\.pyc$/.test(path))
    assert.deepEqual(wrong, [])
  })

  test('起動の綴りが、守りの許可の一覧と、入口のスキルで同じ場所を指す', () => {
    assert.equal(readJson(plugin, 'references/safety/window-allowlist.json').entry_relative, 'scripts/entry/bb.sh')
    const parts = ['orchestrator-audit', 'maintain-references'].map(name => {
      assert.match(readText(plugin, `skills/${name}/SKILL.md`), /^bash "<スキルのフォルダ>\/scripts\/start\/bb-start\.sh" session start --mode /m, name)
      return readFileSync(join(plugin, 'skills', name, 'scripts/start/bb-start.sh'), 'utf8')
    })
    assert.equal(parts[0], parts[1])
  })

  test('文書に書いた scripts/ の場所が、書いたとおりの所にある', () => {
    // 出典の記録が名前を挙げる、上流のリポジトリのファイル（配布物には入らない）。
    const upstream = ['scripts/scan_identifiers.py', 'scripts/lint_skills.py', 'skills/offensive-osint/scripts/secret_scan.py']
    const files = new Set(filesUnder(plugin)), wrong = []
    let count = 0
    for (const document of [...files].filter(path => path.endsWith('.md'))) {
      for (const [written, head, path] of readText(plugin, document).matchAll(/([^\s`"'「」（）()|、。・，=[\]]*)(scripts\/[\w./-]+\.(?:sh|py|mjs))\b/g)) {
        count += 1
        if (document === 'references/provenance/provenance.md' && upstream.includes(written)) continue
        if (!places(document, head, path).some(place => files.has(place))) wrong.push(`${document}: ${written}`)
      }
    }
    assert.ok(count > 50, `綴りが少なすぎる: ${count}`)
    assert.deepEqual(wrong, [])
  })

  test('旧い置き場 references/scripts/ の綴りが無い', () => {
    // scripts/tests/fixtures/ は、旧い版が残した記録の見本。
    const wrong = filesUnder(plugin).filter(path => !path.startsWith('scripts/tests/fixtures/') && /(?<![\w-])references\/scripts\//.test(readText(plugin, path)))
    assert.deepEqual(wrong, [])
  })

  test('リポジトリの試験の組が、検査・中核・入口の試験を 1 回ずつ動かす', () => {
    const patterns = Object.values(groups).flatMap(group => Object.values(group))
    const names = readdirSync(join(plugin, 'scripts/tests')).filter(name => /^test_(?:lint|core|entry|intel|inventory)_.*\.py$|run_all.*\.py$/.test(name) && name !== 'run_all.py')
    assert.ok(names.length > 50, `試験が少なすぎる: ${names.length}`)
    for (const name of names) assert.equal(patterns.filter(pattern => covers(pattern, name)).length, 1, name)
  })
})

describe('anaguma 入口が、何も作らずに止まる場面', { concurrency: true }, () => {
  // 作業ディレクトリ・ホーム・PATH を一時の場所にして、起動の部品か bb.sh を起こす。tools は、PATH に置く命令（中身はシェルの行）。
  async function start(t, args, { env = {}, tools = {}, script = 'skills/orchestrator-audit/scripts/start/bb-start.sh' } = {}) {
    const root = temporary(t, 'v100-anaguma-')
    for (const folder of ['home', 'work', 'bin']) write(root, `${folder}/.keep`, '')
    for (const [name, line] of Object.entries(tools)) {
      write(root, `bin/${name}`, `#!/bin/sh\n${line}\n`)
      chmodSync(join(root, 'bin', name), 0o755)
    }
    const result = await launch(bash, [slashed(join(plugin, script)), ...args], { cwd: join(root, 'work'), env: { ...isolated(join(root, 'home')), CLAUDE_CODE_ENTRYPOINT: 'cli', PATH: join(root, 'bin'), ...(windows && { Path: undefined }), ...env } })
    const lines = result.stdout.split('\n').filter(Boolean)
    assert.equal(lines.length, 1, `標準出力は 1 行の JSON だけ\n${result.stdout}\n${result.stderr}`)
    assert.ok(!existsSync(join(root, 'home/.claude')) && !existsSync(join(root, 'work/.claude')), '作業フォルダか記録を作った')
    return { code: result.code, ...JSON.parse(lines[0]) }
  }
  const audit = ['session', 'start', '--mode', 'audit']

  test('Claude Code でない所と、クラウドのセッションでは、対象の外として止まる', async t => {
    for (const [env, detail] of [[{ CODEX_THREAD_ID: 'thread', CODEX_TOOL_CALL_ID: 'call' }, 'host_codex'], [{ CLAUDE_CODE_REMOTE: 'true' }, 'remote'], [{ CLAUDE_CODE_ENTRYPOINT: undefined }, 'entrypoint'], [{ CLAUDE_CODE_ENTRYPOINT: 'claude-vscode' }, 'entrypoint']]) {
      const { code, stop, next, run_id: run } = await start(t, audit, { env })
      assert.deepEqual({ code, name: stop.code, detail: stop.detail, next, run }, { code: 10, name: 'SURFACE_UNSUPPORTED', detail, next: [], run: null })
    }
  })

  test('要る命令が無い端末では、環境の不備として止まる', async t => {
    const old = { sha256sum: 'exit 1', node: 'echo v22.21.0' }
    for (const mode of ['audit', 'retest']) {
      assert.match((await start(t, ['session', 'start', '--mode', mode])).display[0], /sha256sum か shasum が要ります/)
      for (const tools of [{ sha256sum: 'exit 1' }, old]) {
        const { code, ok, display } = await start(t, ['session', 'start', '--mode', mode], { tools })
        assert.deepEqual({ code, ok }, { code: 13, ok: false })
        assert.match(display[0], /Node\.js 24 以上が要ります/)
      }
    }
    assert.match((await start(t, ['selftest'], { tools: old, script: 'scripts/entry/bb.sh' })).display[0], /Node\.js 24 以上が要ります/)
  })

  test('決めた形でない命令は、使い方の誤りとして断る', async t => {
    for (const args of [[], ['session', 'start'], ['session', 'start', '--mode', 'other'], ['session', 'start', '--mode', 'audit', 'extra'], ['probe', 'run', '--run', 'x;y']]) {
      const { code, ok } = await start(t, args, { script: 'scripts/entry/bb.sh' })
      assert.deepEqual({ code, ok }, { code: 2, ok: false }, args.join(' '))
    }
  })
})
