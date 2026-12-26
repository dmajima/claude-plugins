// deep-test に同梱のスクリプトと資料。期待値は、手順書（references/ と各スキルの資料）と、旧構成の試験の期待から決める。
// ログイン状態の置き場と、除外の設定に入っていないときの扱いは、利用者の決定に合わせる。
// 命令とコードは、できるだけ手順書から取り出して、書いてあるとおりに動かす。
// Python を使う試験は、環境変数 V100_PLUGIN_PYTHON に、PyYAML と openpyxl の入った Python の絶対パスがあるときだけ動く。
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { cpSync, existsSync, lstatSync, mkdirSync, readFileSync, readdirSync, renameSync, writeFileSync } from 'node:fs'
import { basename, dirname, isAbsolute, join, resolve } from 'node:path'
import { after, before, describe, test } from 'node:test'
import { runInNewContext } from 'node:vm'
import { linkDirectory } from '../support/links.mjs'
import { packaged, project } from '../support/packaged.mjs'
import { allTargets, assertUnchanged, filesUnder, git, launch, snapshot, temporary, windows } from '../support/repo.mjs'
import { at, bash, digest, explain, home, isolated, plugin, py, python, read, refused, scripts, skip, slashed, succeeds } from './deep-test/helper.mjs'

// 手順書のコードのうち、words を全て含む塊を 1 つ取り出す。
function code(document, ...words) {
  const found = [...read(document).matchAll(/```(?:bash|sh|ts)\n([\s\S]*?)```/g)].map(([, text]) => text.trimEnd()).filter(text => words.every(word => text.includes(word)))
  assert.equal(found.length, 1, `${document} に、${words.join('・')} のコードが 1 つだけ要る`)
  return found[0]
}
// 取り出した命令を、変数に値を入れて Bash で動かす。
function shell(command, variables, { cwd = home } = {}) {
  const lines = Object.entries({ PACKAGE_DIR: plugin, ...variables }).map(([name, value]) => { assert.ok(!value.includes("'")); return `${name}='${slashed(value)}'` })
  return launch(bash, ['--noprofile', '--norc', '-c', ['set -eu', ...lines, command].join('\n')], { cwd, env: isolated })
}

after(() => assert.deepEqual(allTargets.flatMap(target => filesUnder(packaged('deep-test', target))).filter(path => /__pycache__|\.pyc$/.test(path)), [], '導入先にキャッシュを書いた'))

describe('deep-test 配布物の中身', () => {
  const runners = ['functional', 'integration', 'performance', 'scenario', 'security'].map(name => `test-run-${name}`)
  const skills = ['local-report', 'orchestrator-test', 'test-analyze', 'test-design', 'test-environment', 'test-fixture', 'test-report', 'test-review', ...runners, 'test-run-unit', 'test-setup'].sort()
  const roles = ['coverage-reviewer', 'defect-analyst', 'env-architect', 'evidence-auditor', 'feasibility-reviewer', 'fixture-architect', 'source-analyst', 'test-architect', 'user-perspective-reviewer']
  const parts = text => { const [, head, body] = /^---\n([\s\S]*?)\n---\n([\s\S]*)$/.exec(text); return { head, body } }

  test('15 のスキルが 4 つの配布先にそろい、手順はどこでも同じ。ホストの道具や変数を本文に書かない', () => {
    for (const target of allTargets) {
      assert.deepEqual(readdirSync(join(packaged('deep-test', target), 'skills')).sort(), skills, target)
      for (const skill of skills) {
        const { body } = parts(read(`skills/${skill}/SKILL.md`, target))
        assert.equal(body, parts(read(`skills/${skill}/SKILL.md`)).body, `${target} の ${skill}`)
        // 確定した実績の報告だけは、共通の手順（local-report.md）から先をたどる。
        for (const link of [...(skill === 'local-report' ? ['references/local-report.md'] : ['references/execution-context.md', 'references/host.md']), 'scripts/_shared/work/guide.md']) assert.ok(body.includes(`](../../${link})`), `${skill} が ${link} を指していない`)
        assert.doesNotMatch(body, /CLAUDE_(SKILL|PLUGIN)|CODEX_HOME|AskUserQuestion|ToolSearch|subagent_type|mcp__|[/$]deep-test:|両ホスト/, skill)
      }
    }
  })

  test('Playwright MCP の登録の命令は、そのホストの補足にだけある', () => {
    const wanted = { 'claude-code': /claude mcp add playwright -s local -- npx @playwright\/mcp@latest /, codex: /codex mcp add playwright -- npx @playwright\/mcp@latest / }
    for (const target of allTargets) {
      const found = filesUnder(packaged('deep-test', target)).filter(path => path.endsWith('.md') && /(claude|codex) mcp add/.test(read(path, target)))
      assert.deepEqual(found, wanted[target] ? ['references/host.md'] : [], target)
      const text = read('references/host.md', target)
      if (wanted[target]) assert.match(text, wanted[target])
      if (target === 'codex') assert.doesNotMatch(text, /-s local|claude mcp/)
      // 登録しても、同じセッションでは使えない。どのホストの補足にも、確かめ方と再開の仕方がある。
      assert.match(text, /resume/, target)
    }
  })

  test('Claude Code で実行スキルに許可する Playwright MCP の道具は、正本の一覧と同じ', () => {
    const section = read('references/playwright-mcp.md').split('## 5. 正本ツールリスト')[1].split('\n## ')[0]
    const tools = [...section.matchAll(/^\| `(browser_\w+)` \|/gm)].map(([, name]) => name).sort()
    assert.equal(tools.length, 18)
    for (const skill of skills) {
      const allowed = [...parts(read(`skills/${skill}/SKILL.md`)).head.matchAll(/^ +- mcp__playwright__(\w+)$/gm)].map(([, name]) => name).sort()
      assert.deepEqual(allowed, runners.includes(skill) ? tools : [], skill)
    }
  })

  test('担当 9 つの本文はどこでも同じ。モデル・道具・記憶の範囲は、Claude Code 版にだけ付く', () => {
    for (const target of allTargets) {
      assert.deepEqual(readdirSync(join(packaged('deep-test', target), 'agents')).sort(), roles.map(role => `${role}.md`), target)
      for (const role of roles) {
        const { head, body } = parts(read(`agents/${role}.md`, target))
        const keys = Object.fromEntries(head.split('\n').map(line => /^([\w-]+): (.+)$/.exec(line).slice(1)))
        const { name, description, ...rest } = keys
        assert.equal(name, role)
        assert.ok(description)
        assert.deepEqual(rest, target === 'claude-code' ? { model: 'sonnet', tools: 'Read, Grep, Glob', memory_scope: 'project' } : {}, `${target} の ${role}`)
        assert.equal(body, parts(read(`agents/${role}.md`)).body, `${target} の ${role}`)
      }
    }
  })

  test('Claude Code のコマンドは、全工程と再テストの 2 つ。引数をそのまま渡し、共通の引数の表を指す', () => {
    for (const target of allTargets) assert.deepEqual(existsSync(join(packaged('deep-test', target), 'commands')), target === 'claude-code', target)
    assert.deepEqual(readdirSync(at('commands')).sort(), ['test-retest.md', 'test.md'])
    for (const name of ['test', 'test-retest']) {
      const text = read(`commands/${name}.md`)
      assert.ok(text.includes('$ARGUMENTS') && text.includes('orchestrator-test'), name)
      assert.ok(text.includes(`](../references/${name}-arguments.md)`), name)
      assert.ok(read('references/host.md').includes(`/deep-test:${name}`), name)
    }
  })

  test('シェルスクリプトは、Bash の構文に合う', () => {
    const files = filesUnder(plugin).filter(path => path.endsWith('.sh'))
    assert.ok(files.includes('scripts/run/archive_evidence.sh') && files.includes('scripts/run/run_via_job.sh'))
    for (const path of files) assert.equal(spawnSync(bash, ['-n', at(path)], { encoding: 'utf8' }).stderr, '', path)
  })

  test('応答時間は、要求を出してから応答が終わるまで。取れない値は null にする', async () => {
    const measure = (navigation, paint = []) => runInNewContext(read('skills/test-run-performance/scripts/metrics/navigation.js'), { performance: { getEntriesByType: type => ({ navigation, paint })[type] ?? [] } })()
    const seen = async (...entries) => { const { response_time_ms, first_contentful_paint_ms, largest_contentful_paint_ms } = await measure(...entries); return [response_time_ms, first_contentful_paint_ms, largest_contentful_paint_ms] }
    assert.deepEqual(await seen([{ requestStart: 5, responseEnd: 20 }]), [15, null, null])
    assert.deepEqual(await seen([{ requestStart: 45, responseEnd: 1845 }], [{ name: 'first-contentful-paint', startTime: 130 }]), [1800, 130, null])
    assert.deepEqual(await seen([]), [null, null, null])
  })
})

describe('deep-test ログイン状態の置き場', { concurrency: 4 }, () => {
  const patterns = 'skills/test-fixture/references/fixture-patterns.md', procedures = 'skills/test-fixture/references/fixture-procedures.md'
  const place = '.agent/.local/plugins/deep-test/auth/sample-web-app'
  const settings = code(procedures, 'settings get', '--plugin deep-test')

  // 手順書のコードを、ES モジュールのプロジェクトに置く。手順書のとおり __dirname を import.meta.dirname に替え、
  // Node.js が読めるように、相対の import に拡張子を付ける。Playwright は、呼び出しを記録するだけの代わりを置く。
  function site(t) {
    const { root } = project(t)
    const put = (path, text) => { mkdirSync(dirname(join(root, path)), { recursive: true }); writeFileSync(join(root, path), text) }
    const adapt = text => text.replaceAll('__dirname', 'import.meta.dirname').replace(/from '(\.[^']+)'/g, "from '$1.ts'")
    for (const name of ['auth-state', 'auth.setup', 'auth.teardown']) put(`tests/${name}.ts`, adapt(code(patterns, `// tests/${name}.ts`)))
    put('playwright.config.ts', adapt(code('references/playwright-test.md', 'defineConfig')))
    put('package.json', '{ "type": "module" }')
    put('node_modules/@playwright/test/package.json', '{ "name": "@playwright/test", "type": "module", "exports": "./index.js" }')
    put('node_modules/@playwright/test/index.js', `export const registered = []
export const test = (title, body) => registered.push(body)
export const expect = () => ({ toHaveURL: async () => {} })
export const defineConfig = value => value
`)
    put('drive.js', `import { writeFileSync } from 'node:fs'
import { registered } from '@playwright/test'
import config from './playwright.config.ts'
import { authFile } from './tests/auth-state.ts'
const action = process.argv[2]
if (action === 'config') console.log(JSON.stringify({ projects: config.projects, roles: ['user', 'admin'].map(authFile) }))
else {
  await import(\`./tests/auth.\${action}.ts\`)
  const page = { goto: async () => {}, getByLabel: () => ({ fill: async () => {} }), getByRole: () => ({ click: async () => {} }),
    context: () => ({ storageState: async ({ path }) => { writeFileSync(path, '{"cookies":[]}'); console.log(path) } }) }
  for (const body of registered) await body({ page })
}
`)
    // 起動したフォルダに左右されないことも見るため、プロジェクトの外から動かす。
    const drive = (action, task, account = { E2E_USER: 'tester', E2E_PASS: 'dummy' }) => launch(process.execPath, [join(root, 'drive.js'), action], { cwd: dirname(root), env: { ...isolated, DEEP_TEST_TASK: task, ...account } })
    return { root, drive }
  }

  test('設定・保存・削除の全てが、対象と作業とロールで分けた同じ絶対パスを使う。使い終わったら、その作業の分だけを消す', async t => {
    const { root, drive } = site(t)
    const state = (task, role = 'user') => join(root, place, task, `${role}.json`)
    const one = '20261213_01_確認', other = '20261213_02_別の作業'
    const { projects, roles } = JSON.parse(await succeeds(drive('config', one)))
    assert.deepEqual(roles.map(path => resolve(path)), [state(one), state(one, 'admin')])
    const [setup, cleanup, authenticated] = ['setup', 'cleanup', 'authenticated'].map(name => projects.find(item => item.name === name))
    assert.ok(isAbsolute(authenticated.use.storageState))
    assert.equal(resolve(authenticated.use.storageState), state(one))
    assert.deepEqual([authenticated.dependencies, setup.teardown], [['setup'], cleanup.name])

    for (const task of [one, other]) assert.equal(resolve((await succeeds(drive('setup', task))).trim()), state(task))
    assert.equal(resolve((await succeeds(drive('setup'))).trim()), state('manual'))
    if (!windows) assert.equal(lstatSync(dirname(state(one))).mode & 0o777, 0o700)
    assert.equal(git(root, 'status', '--porcelain', '--', '.agent'), '', 'ログイン状態が、追加の対象に見えている')

    await succeeds(drive('teardown', one))
    assert.deepEqual(readdirSync(join(root, place)).sort(), [other, 'manual'].sort())
    // もう消えていても、終わりの処理は失敗しない。
    await succeeds(drive('teardown', one))
  })

  test('作業 ID に使えない名前は受けず、置き場の外へ書かない。アカウントが無ければ、ログインの前に止まる', async t => {
    const { root, drive } = site(t)
    for (const task of ['..', '.', '../x', 'a/b', '.hidden', ...(windows ? ['a\\b', 'C:x'] : [])]) await refused(drive('setup', task), /DEEP_TEST_TASK/)
    await refused(drive('setup', '20261213_01_確認', {}), /E2E_USER/)
    assert.ok(!existsSync(join(root, '.agent/.local/plugins')))
  })

  test('生成の前の確かめは、未除外なら知らせるだけで続け、何も書かない', async t => {
    for (const ignored of [true, false]) {
      const { root } = project(t, { ignored })
      const before = snapshot(root)
      const answer = JSON.parse(await succeeds(shell(settings, { WORK: at('scripts/_shared/work/work.mjs'), ROOT: root })))
      assert.deepEqual([answer.ok, answer.ignored], [true, ignored])
      assertUnchanged(before, snapshot(root))
    }
  })

  test('追跡済みのファイルか、リンクがあれば止まり、中身を出さない', async t => {
    const { root } = project(t)
    const ask = () => shell(settings, { WORK: at('scripts/_shared/work/work.mjs'), ROOT: root })
    const token = ['fixture', 'session', 'token'].join('-')
    const file = join(root, place, 'manual/user.json')
    mkdirSync(dirname(file), { recursive: true })
    writeFileSync(file, token)
    git(root, 'add', '--force', '--', file)
    const { stdout, stderr } = await refused(ask(), /TRACKED_FILES/)
    assert.ok(!(stdout + stderr).includes(token))
    git(root, 'rm', '--cached', '-q', '--', file)
    await succeeds(ask())
    const plugins = join(root, '.agent/.local/plugins'), moved = join(temporary(t), 'moved')
    renameSync(plugins, moved)
    linkDirectory(root, '.agent/.local/plugins', moved)
    await refused(ask(), /LINKED_PATH/)
  })
})

describe('deep-test 作業用の Python 環境', { concurrency: 4 }, () => {
  const make = code('skills/test-setup/references/setup-procedures.md', 'setup_venv.sh')
  const [look, clear] = (() => {
    const blocks = [...read('skills/test-report/references/setup.md').matchAll(/```bash\n([\s\S]*?)```/g)].map(([, text]) => text.trimEnd()).filter(text => text.includes('teardown_venv.sh'))
    assert.equal(blocks.length, 2)
    return [blocks.find(text => !text.includes('--apply')), blocks.find(text => text.includes('--apply'))]
  })()
  // 中身の無い環境。印があれば、準備のスクリプトは残す。
  function environment(workspace, owner, place = join(workspace, '.venv')) {
    const venv = join(workspace, '.venv')
    mkdirSync(venv, { recursive: true })
    writeFileSync(join(venv, 'pyvenv.cfg'), 'home = x\n')
    if (owner) writeFileSync(join(venv, '.agent-venv-owner'), JSON.stringify([owner, place]))
    return venv
  }
  const run = (command, WORKSPACE, root) => shell(command, { WORKSPACE }, { cwd: root })

  test('自分の印がある環境は残し、消すのは --apply を付けたときだけ', async t => {
    const { root, folder } = project(t)
    const workspace = join(folder, 'workspace')
    const venv = environment(workspace, 'deep-test')
    const before = snapshot(root)
    assert.match(await succeeds(run(make, workspace, root)), /既にある環境を残した/)
    assert.match(await succeeds(run(look, workspace, root)), /プレビュー/)
    await refused(run(`${make} --install-existing -RequirementsPath nonexistent`, workspace, root), /依存の一覧が無い/)
    assertUnchanged(before, snapshot(root))
    assert.match(await succeeds(run(clear, workspace, root)), /消した/)
    assert.ok(!existsSync(venv) && existsSync(join(folder, 'progress.md')))
    assert.match(await succeeds(run(look, workspace, root)), /環境は無い/)
  })

  test('印が無い・ほかの場所の印・ほかのプラグインの印の環境は、使わず、消さない', async t => {
    await Promise.all([[null], ['deep-test', 'other'], ['a-different-owner']].map(async ([owner, elsewhere]) => {
      const { root, folder } = project(t)
      const workspace = join(folder, 'workspace')
      environment(workspace, owner, elsewhere && join(workspace, elsewhere))
      const before = snapshot(root)
      for (const command of [make, `${make} --install-existing`]) await refused(run(command, workspace, root), /作った環境でない/)
      await refused(run(clear, workspace, root), /作った環境でない/)
      assertUnchanged(before, snapshot(root))
      // 手順書のとおり、同じ作業の中の、このプラグインの置き場は使える。
      const own = join(workspace, 'deep-test/workspace')
      const venv = environment(own, 'deep-test')
      await succeeds(run(make, own, root))
      await succeeds(run(clear, own, root))
      assert.ok(!existsSync(venv) && existsSync(join(workspace, '.venv/pyvenv.cfg')))
    }))
  })

  test('決めた置き場の外と、番号が 00 の作業は受けない', async t => {
    const { root, folder } = project(t)
    const zero = project(t, { task: '20261213_00_確認' })
    for (const [workspace, where] of [[join(folder, 'workspace/wrong/workspace'), root], [join(folder, 'other'), root], [join(root, 'workspace'), root], [join(zero.folder, 'workspace'), zero.root]]) {
      environment(workspace, 'deep-test')
      await refused(run(make, workspace, where))
      await refused(run(clear, workspace, where))
      assert.ok(existsSync(join(workspace, '.venv/pyvenv.cfg')), workspace)
    }
  })

  test('未除外なら知らせて続ける。追跡済みのファイルがあれば、何もせずに止まる', async t => {
    const { root, folder } = project(t, { ignored: false })
    const workspace = join(folder, 'workspace')
    environment(workspace, 'deep-test')
    const before = snapshot(root)
    assert.match(await succeeds(run(make, workspace, root)), /ignored: false/)
    assert.match(await succeeds(run(look, workspace, root)), /ignored: false/)
    git(root, 'add', '--force', '--', join(folder, 'progress.md'))
    await refused(run(make, workspace, root), /追跡している/)
    await refused(run(clear, workspace, root), /追跡している/)
    assertUnchanged(before, snapshot(root))
  })

  test('依存の一覧は、間接の依存まで、版と SHA-256 を決めている', () => {
    const lines = read('scripts/setup/requirements.txt').replaceAll('\\\n', ' ').split('\n').filter(line => /^[a-z]/i.test(line))
    assert.deepEqual(lines.map(line => /^([\w-]+)==\d[\w.]* .*--hash=sha256:[0-9a-f]{64}/.exec(line)?.[1].toLowerCase()).sort(), ['et-xmlfile', 'openpyxl', 'pyyaml'])
  })
})

describe('deep-test 証跡のアーカイブ', { concurrency: 4 }, () => {
  const old = 'R20260601-090000'
  const command = code('references/data-locations.md', 'archive_evidence.sh').replaceAll('{target-slug}', 'my-target')
  // 手順書のとおり、作業用の環境（workspace/.venv）の Python を渡す。標準ライブラリしか使わないので、依存は入れない。
  const venv = join(temporary(null, 'v100-venv-'), 'workspace/.venv'), own = join(venv, windows ? 'Scripts/python.exe' : 'bin/python')
  if (python) before(() => succeeds(launch(python, ['-m', 'venv', '--without-pip', venv], { cwd: home, env: isolated })))

  function evidence(t, name) {
    const { root, folder } = project(t)
    const base = join(folder, 'workspace/deep-test/my-target')
    const input = join(base, 'evidence', old, name), report = join(folder, 'report.md')
    mkdirSync(dirname(input), { recursive: true })
    mkdirSync(join(base, 'evidence/R20260602-090000'))
    writeFileSync(input, '証跡\n')
    writeFileSync(join(base, 'evidence/R20260602-090000/next.txt'), '別の日')
    writeFileSync(report, 'report\n')
    const originals = () => [readFileSync(input, 'utf8'), readFileSync(report, 'utf8')]
    // 入口の .sh は、手順書の命令の試験で通す。ここでは、同じ引数で処理の本体を起こす。
    const call = (...args) => launch(process.execPath, [at('scripts/run/archive-evidence.mjs'), ...args], { cwd: root, env: isolated })
    const leftovers = () => filesUnder(root).filter(path => path.includes('.evidence-'))
    return { root, folder, base, report, originals, call, leftovers }
  }

  async function exercise(t, ext, name, options) {
    const { folder, base, report, originals, call, leftovers } = evidence(t, name)
    const out = file => join(folder, file)
    const archive = out(`archive.${ext}`)
    assert.match(await succeeds(call(...options, '--run', old, base, archive, report)), /照合済み 2 ファイル/)
    const bytes = readFileSync(archive)
    assert.equal(bytes.subarray(0, 2).toString('hex'), ext === 'zip' ? '504b' : '1f8b')
    await refused(call(...options, base, archive), /上書きできません/)
    assert.deepEqual(readFileSync(archive), bytes)
    assert.match(await succeeds(call(...options, base, out(`all.${ext}`))), /照合済み 2 ファイル/)
    const failed = out(`failed.${ext}`)
    for (const args of [[base, failed, report, report], ['--run', '../', base, failed], ['--run', 'missing', base, failed], [base, failed, out('missing.md')]]) {
      await refused(call(...options, ...args))
    }
    await refused(call('--python', 'untrusted', base, failed), /絶対パスで指定/)
    const nested = join(base, 'evidence', `nested.${ext}`)
    await refused(call(...options, base, nested), /証跡の外/)
    linkDirectory(base, 'evidence/linked', folder)
    await refused(call(...options, base, failed), /リンク/)
    assert.ok(!existsSync(failed) && !existsSync(nested))
    assert.deepEqual(originals(), ['証跡\n', 'report\n'], '原本が変わった')
    assert.deepEqual(leftovers(), [])
  }

  for (const ext of ['tar.gz', 'zip']) {
    const tools = ext === 'zip' && !windows ? ['zip', 'unzip'] : []
    const missing = tools.filter(tool => spawnSync(tool, ['-v']).error)
    // Windows の標準の tar.exe は、日本語の名前を扱えないことがある。手順書は、そのときに作業用の Python を使わせる。
    test(`${ext} は、展開した内容を原本と比べてから置く。上書き・範囲外・リンク・欠落は断り、原本を残す`, { skip: missing.length ? `${missing.join('・')} が無い` : false }, t => exercise(t, ext, windows ? 'log 1.txt' : 'ログ 1.txt', []))
    test(`${ext} は、作業用の Python を渡すと、日本語と絵文字の名前も扱える`, { skip }, t => exercise(t, ext, `資料 ${String.fromCodePoint(0x1f5c2)}/ログ ${String.fromCodePoint(0x1f30f)} 1.txt`, ['--python', own]))
  }

  test('手順書の命令で、古い実行の証跡を archive/ に退避できる', { skip }, async t => {
    const { folder, base, originals } = evidence(t, 'ログ.txt')
    assert.match(await succeeds(shell(command, { SESSION_DIR: folder, PYTHON_EXE: own })), /照合済み 1 ファイル/)
    assert.deepEqual(readdirSync(join(base, 'archive')), [`evidence-${old}.tar.gz`])
    assert.deepEqual(originals(), ['証跡\n', 'report\n'])
  })

  test('作業用の環境でない Python と、.. を含む指定は受けない', { skip }, async t => {
    const { folder, base, call } = evidence(t, 'log.txt')
    const bin = dirname(own), loose = join(dirname(dirname(dirname(venv))), 'loose', basename(bin), basename(own))
    for (const given of [`${bin}/../${basename(bin)}/${basename(own)}`, loose]) await refused(call('--python', given, base, join(folder, 'failed.zip')), /絶対パスで指定/)
    assert.ok(!existsSync(join(folder, 'failed.zip')))
  })
})

describe('deep-test 時間切れを付けた Python の実行', { concurrency: 4, skip }, () => {
  const wrapper = slashed(at('scripts/run/run_via_job.sh'))
  const job = (args, env) => launch(bash, [wrapper, ...args.map(slashed)], { cwd: home, env: { ...isolated, ...env } })

  test('終了コードと出力をそのまま返し、時間を過ぎたら止める', async t => {
    const folder = temporary(t)
    const script = join(folder, '確認.py')
    writeFileSync(script, 'import sys, time\nsys.stdout.reconfigure(encoding="utf-8")\nprint("結果", sys.argv[1], sys.flags.utf8_mode, sys.dont_write_bytecode)\ntime.sleep(float(sys.argv[2]))\nsys.exit(7)\n')
    const done = await job([python, script, '日本語', '0'])
    assert.deepEqual([done.code, done.stdout.trim()], [7, '結果 日本語 1 True'], done.stderr)
    const began = performance.now()
    const late = await refused(job([python, script, '日本語', '60'], { RUN_VIA_JOB_TIMEOUT: '3' }), /結果/)
    assert.notEqual(late.code, 7, '最後まで動いた')
    assert.ok(performance.now() - began < 40000, '時間切れで止まらない')
  })

  test('引数・Python・スクリプトが足りなければ、動かさずに止まる', async t => {
    const folder = temporary(t)
    await refused(job([python]), /usage/)
    await refused(job([join(folder, 'python'), 'x.py']), /python executable not found/)
    await refused(job([python, join(folder, 'missing.py')]), /script not found/)
  })
})

describe('deep-test 実績の管理と報告書', { concurrency: 4, skip }, () => {
  const { results, manual } = scripts
  const scope = ['TC-UNIT-001', 'TC-FUNC-001'], run_id = 'R20261214-101100'
  const meta = { schema_version: 1, target: 'demo' }

  // 2 つのレベルの、合格した実績。YAML は JSON を含むので、そのまま書く。
  function records(t) {
    const { root, folder } = project(t)
    const base = join(folder, 'workspace/deep-test'), target = join(base, 'demo')
    mkdirSync(join(target, 'evidence'), { recursive: true })
    const files = { cases: join(target, 'test-cases.yaml'), results: join(target, 'test-results.yaml') }
    const rows = scope.map((id, i) => ({ id, title: `検証${i}`, level: i ? 'functional' : 'unit', revision: 1, review_status: 'approved', priority: 'medium', expected: '一致', steps: ['比較'], automation: i ? 'manual-assist' : 'test-framework' }))
    const entries = scope.map((case_id, i) => ({ case_id, run_id, case_revision: 1, actual: '一致', status: 'pass', executed_by: i ? 'human-assisted' : 'test-framework' }))
    const passed = () => structuredClone({
      meta, runs: [{ run_id, scope, mode: 'full', status: 'completed', environment: 'sample', executed_at: '2026-12-14T10:11:00+09:00', finished_at: '2026-12-14T10:12:00+09:00' }],
      results: entries, latest: Object.fromEntries(scope.map(id => [id, { status: 'pass', run_id, case_revision: 1 }]))
    })
    const save = (name, value) => writeFileSync(files[name], JSON.stringify(value))
    const load = name => readFileSync(files[name], 'utf8')
    save('cases', { meta, cases: rows })
    save('results', passed())
    const manage = (action, args = [], input) => py(results, [action, '--base', base, '--target', 'demo', ...args], { cwd: root, input })
    const render = (kind, name) => py(scripts[kind], ['--cases', files.cases, '--results', files.results, '--output', join(folder, name)], { cwd: root })
    return { root, folder, base, target, files, rows, entries, passed, save, load, manage, render }
  }

  test('全て合格した実績から、Markdown と Excel を作る。実績は変えない', async t => {
    const { folder, passed, load, manage, render } = records(t)
    await succeeds(manage('validate'))
    const markdown = await succeeds(render('markdown', 'draft.md'))
    assert.match(markdown, /総合判定: PASS/)
    assert.match(markdown, /対象 2 \/ pass 2/)
    assert.match(readFileSync(join(folder, 'draft.md'), 'utf8'), /manual-assist 1 件/)
    const excel = await succeeds(render('excel', 'draft.xlsx'))
    assert.match(excel, /シート: サマリ, 推移, ユニット, 単体/)
    assert.match(excel, /総合判定: PASS/)
    assert.equal(readFileSync(join(folder, 'draft.xlsx')).subarray(0, 2).toString(), 'PK')
    assert.equal(load('results'), JSON.stringify(passed()))
  })

  test('不合格に必須の 3 点と、証跡のファイルが欠けていれば、検証で見つける', async t => {
    const { passed, save, manage } = records(t)
    const bad = passed()
    bad.results[0].status = bad.latest[scope[0]].status = 'fail'
    save('results', bad)
    await refused(manage('validate'), /fail_defect_missing/, 2)
    bad.results[0].evidence = ['evidence/missing.txt']
    bad.results[0].defect = { severity: 'medium', reproduction_steps: ['比較'], test_data: '試験', evidence: ['evidence/missing.txt'] }
    save('results', bad)
    await refused(manage('validate'), /evidence_file_missing/, 2)
  })

  test('実行の記録が無ければ報告書を作らない。書けない場所なら誤りにする', async t => {
    const { folder, passed, save, render } = records(t)
    save('results', { meta, runs: [], results: [], latest: {} })
    await refused(render('markdown', 'absent.md'), /run がありません/)
    assert.ok(!existsSync(join(folder, 'absent.md')))
    save('results', passed())
    await succeeds(render('markdown', 'draft.md'))
    const written = readFileSync(join(folder, 'draft.md'))
    await refused(render('markdown', 'draft.md/invalid.md'), /Error/)
    assert.deepEqual(readFileSync(join(folder, 'draft.md')), written)
  })

  test('手動の手順書は、同じ名前のファイルを残し、番号を付けて作る', async t => {
    const { target, files, rows, save, root } = records(t)
    const sheet = join(target, 'manual/manual-sheet_20261214-111213.md')
    const make = async () => (await succeeds(py(manual, ['--cases', files.cases, '--out', sheet], { cwd: root }))).split(/\r?\n/)
    assert.ok((await make()).includes(slashed(sheet)))
    const first = readFileSync(sheet, 'utf8')
    rows[1].title = '別の手動試料'
    save('cases', { meta, cases: rows })
    const next = sheet.replace(/\.md$/, '-2.md')
    assert.ok((await make()).includes(slashed(next)))
    assert.equal(readFileSync(sheet, 'utf8'), first)
    assert.match(readFileSync(next, 'utf8'), /別の手動試料/)
    save('cases', { meta, cases: [rows[0]] })
    await refused(py(manual, ['--cases', files.cases, '--out', join(target, 'manual/none.md')], { cwd: root }), /対象ケースなし/, 2)
    assert.ok(!existsSync(join(target, 'manual/none.md')))
  })

  test('破壊的な操作の印は、真偽値だけを受ける', async t => {
    const { rows, save, manage } = records(t)
    const select = () => manage('select', ['--mode', 'full'])
    assert.equal(JSON.parse(await succeeds(select())).details[scope[1]].destructive, false)
    rows[1].destructive = true
    save('cases', { meta, cases: rows })
    assert.equal(JSON.parse(await succeeds(select())).details[scope[1]].destructive, true)
    for (const value of ['true', 'false', 1, 0, null, [], {}]) {
      rows[1].destructive = value
      save('cases', { meta, cases: rows })
      await refused(select(), /destructive.*真偽値/, 1)
    }
  })

  test('確定した実行には足さない。中断した実行は、開始時の設計と合うときだけ再開の対象にする', async t => {
    const { folder, rows, entries, passed, save, load, manage } = records(t)
    const missing = passed()
    missing.results.pop()
    delete missing.latest[scope[1]]
    save('results', missing)
    await refused(manage('validate'), /scope_results_mismatch/, 2)
    const payload = join(folder, 'result.json')
    writeFileSync(payload, JSON.stringify(entries[1]))
    const record = () => manage('record', ['--run-id', run_id, '--result-json', payload])
    await refused(record(), /確定済み/, 1)
    await refused(manage('finish-run', ['--run-id', run_id]), /確定済み/, 1)
    assert.equal(load('results'), JSON.stringify(missing))

    const [run] = missing.runs
    run.status = 'interrupted'
    save('results', missing)
    await refused(manage('validate'), /scope_snapshot_mismatch/, 2)
    await refused(record(), /scope_snapshot_mismatch/, 2)
    run.scope_snapshot = Object.fromEntries(rows.map(({ id, revision, review_status }) => [id, { revision, review_status }]))
    save('results', missing)
    await refused(manage('validate'), /sha256/, 2)
    for (const row of rows) run.scope_snapshot[row.id].sha256 = digest(row)
    save('results', missing)
    const resumable = await succeeds(manage('validate'))
    assert.match(resumable, /resumable_runs/)
    assert.match(resumable, /TC-FUNC-001/)
    missing.results[0].case_revision = missing.latest[scope[0]].case_revision = 2
    save('results', missing)
    await refused(manage('validate'), /scope_snapshot_mismatch/, 2)
    await refused(record(), /scope_snapshot_mismatch/, 2)
    assert.equal(load('results'), JSON.stringify(missing))
  })

  test('初期化から、開始・記録・中断・再開・完了・再テストの選択まで、記録を足すだけで進む', async t => {
    const { target, files, rows, manage } = records(t)
    const { cases } = files
    const base = join(dirname(target), 'fresh')
    mkdirSync(base)
    writeFileSync(join(base, 'test-cases.yaml'), readFileSync(cases))
    const saved = join(base, 'test-results.yaml')
    const call = (action, args = [], input) => manage(action, ['--target', 'fresh', ...args], input)
    const json = async promise => JSON.parse(await succeeds(promise))
    assert.equal((await json(call('init'))).created, true)
    assert.equal((await json(call('init'))).created, false)
    const start = () => call('start-run', ['--mode', 'full', '--scope', scope.join(','), '--environment', 'sample'])
    const { run_id: id, scope_size } = await json(start())
    assert.match(id, /^R\d{8}-\d{6}$/)
    assert.equal(scope_size, 2)

    // 終わっていない実行がある間は、新しく始めない。
    const active = await refused(start(), /未完了の run/, 2)
    assert.deepEqual(JSON.parse(active.stdout).active_runs_warning, [id])
    const record = value => call('record', ['--run-id', id, '--result-json', '-'], JSON.stringify({ case_revision: 1, executed_by: 'test-framework', actual: '相違', ...value }))
    let before = readFileSync(saved, 'utf8')
    await refused(record({ case_id: scope[0], status: 'fail' }), /reproduction_steps|3 点セット/, 2)
    assert.equal(readFileSync(saved, 'utf8'), before, '断った記録が残った')
    mkdirSync(join(base, 'evidence', id, scope[0]), { recursive: true })
    const proof = `evidence/${id}/${scope[0]}/log.txt`
    writeFileSync(join(base, proof), '相違の記録')
    assert.deepEqual((await json(record({ case_id: scope[0], status: 'fail', evidence: [proof], defect: { severity: 'medium', reproduction_steps: ['比較する'], test_data: '試料', evidence: [proof] } }))).remaining, [scope[1]])
    await refused(call('finish-run', ['--run-id', id, '--status', 'completed']), /未記録/, 2)
    assert.equal((await json(call('finish-run', ['--run-id', id]))).status, 'interrupted')

    // 中断した実行は、同じ ID のまま、残りだけを足して終える。
    const { resumable_runs: [resumable] } = await json(call('validate'))
    assert.equal(resumable.run_id, id)
    await succeeds(record({ case_id: scope[1], status: 'pass', executed_by: 'human-assisted', actual: '一致' }))
    assert.equal((await json(call('finish-run', ['--run-id', id]))).status, 'completed')
    assert.deepEqual((await json(call('select', ['--mode', 'ng-only']))).cases, [scope[0]])
    assert.deepEqual((await json(call('select', ['--mode', 'full']))).cases.sort(), [...scope].sort())
    // 所見を足しても、集計は変わらない（作った時刻だけは、そのつど変わる）。
    const summary = async () => { const { generated_at, ...rest } = await json(call('summary')); assert.ok(generated_at); return rest }
    before = await summary()
    await succeeds(call('annotate', ['--source', 'test-review/results', '--text', '所見']))
    assert.deepEqual(await summary(), before)
    assert.match(readFileSync(saved, 'utf8'), /所見/)

    // ロックが残っていれば、待たずに止まる。引数の誤りは、検証の誤りと区別する。
    writeFileSync(`${saved}.lock`, '')
    await refused(call('annotate', ['--source', 'x', '--text', 'y']), /./, 3)
    await refused(call('unknown'), /./, 64)
    assert.equal(rows.length, 2)
  })

  test('派生環境の定義は、読めるかだけを答え、内容を出さない', async t => {
    const folder = temporary(t)
    const check = async (text, exit) => {
      const file = join(folder, 'environment.yaml')
      if (text !== null) writeFileSync(file, text)
      const result = await py('skills/orchestrator-test/scripts/environment/check_manifest.py', [text === null ? join(folder, 'missing.yaml') : file])
      assert.equal(result.code, exit, explain(result))
      assert.doesNotMatch(explain(result), /PRIVATE/)
    }
    await check('meta:\n  target: PRIVATE\n', 0)
    await check('meta: [PRIVATE\n', 2)
    await check(null, 1)
  })

  test('-B を付け忘れても、導入先にキャッシュを書かない', async t => {
    const { base, files, folder } = records(t)
    const copy = join(temporary(t), '導入先')
    cpSync(plugin, copy, { recursive: true })
    const plain = (script, args) => launch(python, [join(copy, script), ...args], { cwd: home, env: isolated })
    await succeeds(plain(results, ['validate', '--base', base, '--target', 'demo']))
    await succeeds(plain(manual, ['--cases', files.cases, '--out', join(folder, 'sheet.md')]))
    for (const kind of ['markdown', 'excel']) await succeeds(plain(scripts[kind], ['--cases', files.cases, '--results', files.results, '--output', join(folder, `x.${kind === 'excel' ? 'xlsx' : 'md'}`)]))
    await plain(scripts.local, ['--root', folder, '--task', 'x'])
    assert.deepEqual(filesUnder(copy).filter(path => /__pycache__|\.pyc$/.test(path)), [])
  })
})

describe('deep-test 確定した実績からのローカル報告', { concurrency: 4, skip }, () => {
  const secret = 'fixture-secret', task = '20261213_01_報告'
  const meta = { schema_version: 1, target: 'demo' }
  const timestamps = { created_at: '2026-12-13T09:00:00+09:00', updated_at: '2026-12-13T09:00:00+09:00' }
  const cases = [1, 2, 3, 4, 5].map(n => ({ id: `TC-UNIT-00${n}`, level: 'unit', title: `確認 ${n}`, ...timestamps, expected: '一致', requirement: 'REQ-1', steps: ['比較する'], revision: 1, priority: 'medium', automation: 'test-framework', review_status: n === 4 ? 'draft' : 'approved', destructive: n === 5 }))
  const run = { run_id: 'R20261213-101100', status: 'completed', mode: 'ids', environment: 'fixture', executed_at: '2026-12-13T10:11:00+09:00', finished_at: '2026-12-13T10:12:00+09:00', scope: cases.slice(0, 3).map(item => item.id) }
  const evidence = ['evidence/trial.log']
  const results = ['pass', 'fail', 'blocked'].map((status, i) => ({ run_id: run.run_id, case_id: run.scope[i], case_revision: 1, executed_by: 'test-framework', status, actual: i ? '要確認' : '一致' }))
  Object.assign(results[1], { evidence, defect: { severity: 'medium', reproduction_steps: ['画面を開く'], test_data: 'サンプル', evidence } })
  results[2].reason = '先行ケースの失敗'
  const latest = Object.fromEntries(results.map(({ case_id, status, run_id, case_revision }) => [case_id, { status, run_id, case_revision }]))
  const original = JSON.stringify({ meta, runs: [run], results, latest })

  function reviewed(t, options) {
    const { root, folder } = project(t, { task, ...options })
    const source = join(folder, 'inputs/demo')
    mkdirSync(join(source, 'evidence'), { recursive: true })
    const files = { cases: join(source, 'test-cases.yaml'), results: join(source, 'test-results.yaml'), log: join(source, 'evidence/trial.log'), progress: join(folder, 'progress.md') }
    const save = (name, text) => writeFileSync(files[name], text)
    const saveCases = rows => save('cases', `meta: ${JSON.stringify({ ...meta, ...timestamps })}\ncases:\n${rows.map(row => `  - ${JSON.stringify(row)}\n`).join('')}`)
    saveCases(cases)
    save('results', original)
    save('log', '表示内容の確認')
    const call = async (args, id = task) => {
      const result = await py(scripts.local, ['--root', root, '--task', id, ...args], { cwd: root })
      assert.ok(!explain(result).includes(secret), '入力の内容を出した')
      return result
    }
    const passes = async args => JSON.parse(await succeeds(call(args)))
    // 断ったときは、何も書かず、何も変えない。
    const stops = async (args = ['--apply'], id) => { const before = snapshot(root); await refused(call(args, id)); assertUnchanged(before, snapshot(root)) }
    return { root, folder, source, files, save, saveCases, passes, stops }
  }

  test('候補を分けて示し、頼まれたときだけ報告書を 1 つ作る。上書きしない', async t => {
    const { root, folder, files, saveCases, passes, stops } = reviewed(t)
    const before = snapshot(root)
    const preview = await passes([])
    assert.equal(preview.preview, true)
    assert.match(preview.report, /^test-report_demo_\d{8}\.md$/)
    assert.deepEqual([preview.retest, preview.review], [['TC-UNIT-002', 'TC-UNIT-003'], ['TC-UNIT-004', 'TC-UNIT-005']])
    assertUnchanged(before, snapshot(root))

    // 合格の後に改訂したケースは、事前の確認が要る。
    saveCases([{ ...cases[0], revision: 2 }, ...cases.slice(1)])
    const output = await passes(['--target', 'demo', '--apply'])
    assert.deepEqual([output.verdict, output.retest, output.review], ['FAIL', ['TC-UNIT-002', 'TC-UNIT-003'], ['TC-UNIT-004', 'TC-UNIT-001', 'TC-UNIT-005']])
    const report = readFileSync(join(folder, output.report), 'utf8')
    assert.match(report, /事前確認が必要なケース[^\n]*TC-UNIT-001/)
    for (const expected of ['サマリ', '要確認', 'evidence/trial.log', '次のテスト候補', 'TC-UNIT-005']) assert.ok(report.includes(expected), expected)
    assert.ok(!report.includes('\u00a7'))
    await stops()
    assert.equal(readFileSync(files.results, 'utf8'), original)
  })

  test('証跡が無い・伏せていない・範囲の外・テキストでないときは止まり、内容を出さない', async t => {
    const { source, save, stops, files } = reviewed(t)
    save('log', `password=${secret}`)
    await stops()
    save('log', '')
    await stops()
    save('log', '表示内容の確認')
    for (const [from, to] of [['evidence/trial.log', '../outside'], ['evidence/trial.log', 'evidence/trial.png'], ['evidence/trial.log', 'evidence/missing.log']]) {
      writeFileSync(join(source, 'evidence/trial.png'), 'x')
      save('results', original.replaceAll(from, to))
      await stops()
    }
    save('results', original)
    renameSync(files.log, join(source, 'moved.log'))
    await stops()
  })

  test('実行中・合わない判定・欠けた項目・真偽値でない印の実績では止まる', async t => {
    const { save, saveCases, stops } = reviewed(t)
    for (const bad of [original.replace('completed', 'interrupted'), original.replace('"fail"', '"pass"'), original.replace('reproduction_steps', 'absent'), original.replace('TC-UNIT-003', 'TC-UNIT-004'), original.replace('"demo"', '"other"')]) {
      assert.notEqual(bad, original)
      save('results', bad)
      await stops()
    }
    save('results', original)
    for (const destructive of ['true', 1, null]) {
      saveCases(cases.map((item, i) => i === 4 ? { ...item, destructive } : item))
      await stops()
    }
  })

  test('作業 ID・対象の名前・進捗・リンクが決まりに合わなければ止まる', async t => {
    const { folder, source, save, stops } = reviewed(t)
    await stops(['--apply'], '../outside')
    await stops(['--apply'], '20261213_00_報告')
    await stops(['--apply', '--target', '../demo'])
    mkdirSync(join(folder, 'inputs/second'))
    await stops()
    save('progress', '')
    await stops(['--apply', '--target', 'demo'])
    save('progress', '# 進捗\n')
    renameSync(source, join(folder, 'moved'))
    linkDirectory(folder, 'inputs/demo', join(folder, 'moved'))
    await stops(['--apply', '--target', 'demo'])
  })

  test('除外の設定に入っていない作業フォルダでも、同じ報告書を作る', async t => {
    const { root, passes } = reviewed(t, { ignored: false })
    const { report, verdict } = await passes(['--apply'])
    assert.equal(verdict, 'FAIL')
    assert.ok(git(root, '-c', 'core.quotepath=false', 'status', '--porcelain', '-uall').includes(report))
  })
})
