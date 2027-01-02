// deep-code-review に同梱のスクリプトと、配布先ごとの役割定義・コマンド・補足。期待値は、旧構成の試験（tests/wave3/review.mjs、
// tests/validation/quality-output.mjs、tests/parity/quality.mjs、tests/repair/ の checker.sh と public-fetch.sh）と、手順の文面（references/ の
// local-review.md・execution-context.md・clear-worktree.md・safe-external-fetch.md・comment-sanitization-patterns.md、Skill ごとの資料）から決める。
import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { chmodSync, copyFileSync, cpSync, linkSync, lstatSync, mkdirSync, readdirSync, utimesSync, writeFileSync } from 'node:fs'
import { basename, dirname, join } from 'node:path'
import { describe, test } from 'node:test'
import { setTimeout as sleep } from 'node:timers/promises'
import { pathToFileURL } from 'node:url'
import { assertUntouched, linkDirectory, outside } from '../support/links.mjs'
import { splitSkill } from '../support/oracle.mjs'
import { packaged, project } from '../support/packaged.mjs'
import { allTargets, assertUnchanged, cloned, commit, editJson, editText, git, has, initialize, launch, readJson, readText, remove, sha256, snapshot, temporary, windows, write } from '../support/repo.mjs'

const name = 'deep-code-review'
const plugin = packaged(name)
const bash = windows ? 'C:\\Program Files\\Git\\bin\\bash.exe' : '/bin/bash'
// 手順書は Git Bash から動かす。PowerShell の PATH にある git は、本物の git を起こす包みで、時間切れで止めても、本物が残る。
const gitPath = windows ? { PATH: ['mingw64\\bin', 'usr\\bin'].map(path => join(dirname(bash), '..', path)).concat(process.env.PATH).join(';'), Path: undefined } : {}
const node = (script, args = [], options) => launch(process.execPath, [join(plugin, script), ...args], options)
const sh = (script, args = [], options) => launch(bash, [join(plugin, script), ...args], options)
const load = path => import(pathToFileURL(join(plugin, path)).href)
// project() と同じ。組み立ては、条件ごとに 1 回だけにし、試験ごとに写す。more は、組み立ての続きと、写した後に使う値。
async function copied(t, { files, ...options } = {}, more = () => ({})) {
  const place = await cloned(t, JSON.stringify([more.name, options, files]), place => {
    const built = project(null, options)
    const facts = more(built, files)
    cpSync(dirname(built.root), place, { recursive: true })
    write(place, 'facts.json', { task: built.task, ...facts })
  })
  const root = join(place, '対象 repo'), facts = readJson(place, 'facts.json')
  return { root, folder: join(root, '.agent/.local/work', facts.task), ...facts }
}
// 鍵の形の値。そのままの綴りをこのファイルに書かないよう、ここで組み立てる。
const shaped = {
  bearer: 'Bearer ' + 'example', basic: 'Basic ' + 'A'.repeat(8), github: 'gh' + 'p_' + 'Q'.repeat(36), fine: 'github' + '_pat_' + 'Q'.repeat(73),
  jwt: ['ey' + 'J12345678', 'ey' + 'Jabcdefgh', '12345678'].join('.'), aws: 'AK' + 'IA' + 'Q'.repeat(16), google: 'AI' + 'za' + '0'.repeat(35), slack: 'xo' + 'xb-' + '0'.repeat(10),
  pem: '-----BEGIN TEST PRIVATE' + ' KEY-----'
}

describe('deep-code-review 配布先ごとの内容', () => {
  const running = ['dependency-safety', 'linter-static-analysis', 'test-runner']
  const roles = ['architect', 'dba', 'dependency-safety', 'implementation-engineer', 'infrastructure-engineer', 'legal-advisor', 'linter-static-analysis',
    'performance-reviewer', 'project-leader', 'security-engineer', 'test-engineer', 'test-runner', 'web-designer']

  test('役割は 13 件。モデルと道具の指定は Claude Code 版だけが持ち、説明と本文はどの配布先でも同じ', () => {
    const fieldsOf = lines => Object.fromEntries(lines.map(line => line.split(/: (.*)/)))
    for (const target of allTargets) {
      const place = packaged(name, target)
      assert.deepEqual(readdirSync(join(place, 'agents')).sort(), roles.map(role => `${role}.md`), target)
      for (const role of roles) {
        const [here, original] = [place, plugin].map(root => splitSkill(readText(root, `agents/${role}.md`)))
        const { description, ...fields } = fieldsOf(here.lines)
        const granted = { model: ['architect', 'security-engineer'].includes(role) ? 'opus' : 'sonnet', tools: `Read, Grep, Glob${running.includes(role) ? ', Bash' : ''}`, memory_scope: 'project' }
        assert.deepEqual(fields, { name: role, ...(target === 'claude-code' && granted) }, `${target} の ${role}`)
        assert.ok(description, role)
        assert.deepEqual([description, here.body], [fieldsOf(original.lines).description, original.body], `${target} の ${role}`)
      }
    }
  })

  test('役割を登録できない配布先では、コマンドを動かせる 3 役だけを、補足で伝える', () => {
    for (const target of allTargets.filter(target => target !== 'claude-code')) {
      const line = readText(packaged(name, target), 'references/host.md').split('\n').find(text => text.startsWith('| 役割ごとの道具 |'))
      assert.deepEqual(roles.filter(role => line.includes(`\`${role}\``)), running, target)
      assert.match(line, /ほかの 10 役は、読み取りと検索だけ/, target)
    }
  })

  test('どの配布先の補足にも、標準・簡易・整理の入口と、呼び出し・質問・委譲・許可の読み替えがある', () => {
    const topics = ['スキルを呼ぶ', '標準・簡易の入口', '作業ツリーの整理の入口', '利用者に尋ねる', '担当に委譲する', 'チームレビュー', 'コマンドの実行の許可', 'シェル']
    for (const target of allTargets) {
      const lines = readText(packaged(name, target), 'references/host.md').split('\n')
      const answer = topic => lines.find(line => line.startsWith(`| ${topic}`))?.split(' | ').slice(1).join(' | ')
      for (const topic of topics) assert.ok(answer(topic), `${target} に「${topic}」が無い`)
      const entries = target === 'claude-code' ? ['/deep-code-review:code-review-standard', '/deep-code-review:code-review-quick'] : ['mode=standard', 'mode=quick']
      for (const entry of entries) assert.ok(answer('標準・簡易の入口').includes(entry), `${target} の ${entry}`)
      assert.match(answer('作業ツリーの整理の入口'), /clear-worktree <作業 ID>/, target)
      // Windows PowerShell 5.1 は、外のプログラムに渡す引数の二重引用符を落とす。
      if (target !== 'claude-code') for (const words of ['bin\\bash.exe', '`-c`', '一重引用符', '$env:REVIEW_TASK_ID']) assert.ok(answer('シェル').includes(words), `${target} の ${words}`)
    }
  })

  test('コマンドは Claude Code 版だけにある。標準と簡易はモードを決めて共通の動作へ渡し、整理は作業 ID を求め、承認なしには消さない', () => {
    for (const target of allTargets) assert.equal(has(packaged(name, target), 'commands'), target === 'claude-code', target)
    assert.deepEqual(readdirSync(join(plugin, 'commands')).sort(), ['clear-worktree.md', 'code-review-quick.md', 'code-review-standard.md'])
    for (const mode of ['quick', 'standard']) {
      const text = readText(plugin, `commands/code-review-${mode}.md`)
      assert.ok(text.includes(`mode=${mode}`) && text.includes(`\`<MODE>\` = \`${mode}\``), mode)
      assert.ok(text.includes('${CLAUDE_PLUGIN_ROOT}/references/command-common-behavior.md'), mode)
    }
    const common = readText(plugin, 'references/command-common-behavior.md')
    for (const skill of ['pr-review', 'code-review']) assert.ok(common.includes(`invoke(skill: "deep-code-review:${skill}", args: "<渡された引数> mode=<MODE>")`), skill)
    // 利用者の引数は、本文のこの印の所に入る。無ければ、対象を指定しても届かない。
    for (const command of ['clear-worktree', 'code-review-quick', 'code-review-standard']) assert.ok(readText(plugin, `commands/${command}.md`).split('---').slice(2).join('---').includes('$ARGUMENTS'), command)
    const clear = readText(plugin, 'commands/clear-worktree.md')
    assert.match(clear, /^argument-hint: "<作業 ID>"$/m)
    for (const words of ['deep-code-review:pr-review', 'clear-worktree', '明示した削除承認なしに適用しない']) assert.ok(clear.includes(words), words)
    assert.match(readText(plugin, 'skills/pr-review/SKILL.md'), /clear-worktree/)
  })

  test('確かめずに使える道具の一覧は、Claude Code 版だけにあり、スキルとコマンドごとに決めたとおり', () => {
    const reading = ['Read', 'Grep', 'Glob'], agents = (...names) => names.map(role => `Agent(${role})`)
    const expected = {
      'code-review': [...reading, 'Skill', 'Agent', 'TeamCreate', 'TeamDelete', 'SendMessage', 'TaskCreate', 'TaskUpdate', 'TaskList', 'Write'],
      'code-review-architecture': [...reading, ...agents('architect', 'dba')], 'code-review-frontend': [...reading, ...agents('web-designer')],
      'code-review-implementation': [...reading, ...agents('implementation-engineer', 'linter-static-analysis', 'performance-reviewer')],
      'code-review-security': [...reading, ...agents('security-engineer', 'dependency-safety')], 'code-review-spec-inference': reading,
      'code-review-testing': [...reading, ...agents('test-engineer', 'test-runner')], 'env-setup': [], 'local-review': [], 'pr-review': [...reading, 'Skill', 'WebFetch']
    }
    const listed = text => { const { lines } = splitSkill(text); const start = lines.indexOf('allowed-tools:'); return start < 0 ? [] : lines.slice(start + 1).slice(0, (lines.slice(start + 1).findIndex(line => !line.startsWith('  - ')) + 1 || Infinity) - 1).map(line => line.slice(4).replaceAll('"', '')) }
    for (const [skill, tools] of Object.entries(expected)) {
      assert.deepEqual(listed(readText(plugin, `skills/${skill}/SKILL.md`)), tools, skill)
      for (const target of allTargets.filter(target => target !== 'claude-code')) assert.ok(!splitSkill(readText(packaged(name, target), `skills/${skill}/SKILL.md`)).keys.includes('allowed-tools'), `${target} の ${skill}`)
    }
    for (const mode of ['quick', 'standard']) assert.deepEqual(listed(readText(plugin, `commands/code-review-${mode}.md`)), [...reading, 'Skill'], mode)
  })

  test('スキルは 10 件。どれも、作業 ID の手順とホスト別の補足を指す。モードは尋ね直さず、PR と手元の差分を委譲し合わない', () => {
    const skills = readdirSync(join(plugin, 'skills'))
    assert.equal(skills.length, 10)
    for (const skill of skills) {
      const text = readText(plugin, `skills/${skill}/SKILL.md`)
      for (const link of ['../../scripts/_shared/work/guide.md', '../../references/host.md', skill === 'local-review' ? '../../references/local-review.md' : '../../references/execution-context.md']) assert.ok(text.includes(`](${link})`), `${skill} に ${link} へのリンクが無い`)
    }
    const review = readText(plugin, 'skills/code-review/SKILL.md')
    for (const mode of ['mode=quick', 'mode=standard']) for (const text of [review, readText(plugin, 'skills/code-review/references/flow/mode-selection.md')]) assert.ok(text.includes(mode), mode)
    assert.match(review, /再質問せず/)
    assert.match(review, /相互委譲しない/)
    assert.doesNotMatch(review, /PR レビュー要求は .*委譲する/)
    // 状態の雛形は、作業 ID の進捗にひも付く。
    assert.match(review, /template\/state\/state-template\.yaml/)
    assert.match(readText(plugin, 'skills/code-review/references/template/state/state-template.yaml'), /progress\.md/)
  })
})

describe('deep-code-review 手元の差分の照合と報告', { concurrency: 4 }, () => {
  const raw = 'inputs/changes.diff', index = 'workspace/review-input.json', results = 'workspace/review-results.json'
  const patch = ['diff --git a/料金.js b/料金.js', '--- a/料金.js', '+++ b/料金.js', '@@ -3,2 +3,2 @@', ' function total(n) {', '- return n * 5', '+ return n * 6', ''].join('\n')
  const views = ['implementation', 'testing', 'security', 'architecture', 'frontend']
  async function review(t) {
    const { root, task, folder } = await copied(t, { task: '20261213_01_差分' })
    const call = (mode, more, id = task) => node('scripts/local-review.mjs', [mode, '--root', root, '--task', id, ...more], { cwd: dirname(root) })
    const passed = async (mode, ...more) => {
      const { code, stdout, stderr } = await call(mode, more)
      assert.equal(code, 0, stderr)
      return JSON.parse(stdout)
    }
    // 断るときは、理由だけを出し、何も書かない。
    const refused = async (reason, mode, { id, more = ['--apply'] } = {}) => {
      const before = snapshot(folder)
      const { code, stdout, stderr } = await call(mode, more, id)
      assert.deepEqual([code, stdout], [1, ''], String(reason))
      assert.match(stderr, reason)
      assertUnchanged(before, snapshot(folder), String(reason))
    }
    return { root, task, folder, save: (path, data) => write(folder, path, data), read: path => readText(folder, path), passed, refused }
  }

  test('準備では、差分の SHA-256 と変更行だけの索引を作る。プレビューでは何も書かない', async t => {
    const { folder, save, read, passed, refused } = await review(t)
    save(raw, patch)
    const before = snapshot(folder)
    const preview = await passed('prepare')
    assert.deepEqual([preview.preview, preview.changedLines, preview.outputs], [true, 2, [index]])
    assertUnchanged(before, snapshot(folder))
    const { sha256: digest, preview: writes } = await passed('prepare', '--apply')
    assert.deepEqual([digest, writes], [sha256(patch), false])
    const text = read(index)
    assert.deepEqual(JSON.parse(text), { sha256: digest, views, changes: [{ path: '料金.js', side: 'old', line: 4 }, { path: '料金.js', side: 'new', line: 4 }] })
    assert.doesNotMatch(text, /return n/, '差分の本文を写した')
    await refused(/already exists/, 'prepare')
  })

  test('進捗・作業 ID・差分の形が合わなければ、何も書かずに止まる', async t => {
    const { folder, save, refused } = await review(t)
    await refused(/changes\.diff/, 'prepare')
    save(raw, patch)
    for (const id of ['../escape', '20261213_00_差分', '20261213_01_差分.', '差分']) await refused(/Expected/, 'prepare', { id })
    const hunk = '@@ -1,1 +1,1 @@\n-a\n+b\n'
    const broken = [
      [/Invalid patch path/, patch.replace('b/料金.js\n@@', 'b/../outside\n@@')], [/Incomplete/, patch.replace('+3,2', '+3,3')], [/Expected unquoted/, `--- "a/x y"\n+++ "b/x y"\n${hunk}`],
      [/Unsupported patch format/, 'diff --git a/x b/x\nindex 1..2\nBinary files a/x and b/x differ\n'], [/No reviewable changes/, 'diff --git a/x b/y\nsimilarity index 100%\nrename from x\nrename to y\n'],
      [/Empty or binary input/, '\n'], [/Empty or binary input/, 'a\0b'], [/encoded data was not valid/, Buffer.from([0xfe, 0xff])]
    ]
    for (const [reason, text] of broken) { save(raw, text); await refused(reason, 'prepare') }
    save(raw, patch)
    remove(folder, 'progress.md')
    await refused(/progress\.md/, 'prepare')
  })

  test('差分が小さくても、索引が 16 MiB を超えるなら、書く前に止まる', async t => {
    const { save, passed, refused } = await review(t)
    // 変更行ごとに、長いパスが繰り返される。6 万行では整形した後だけ、7 万行では詰めた記録でも、終わりの誤りに届く前に、上限を超える。
    const additions = (count, tail = '') => `--- /dev/null\r\n+++ b/${'あ'.repeat(72)}.js\r\n@@ -0,0 +1,${count} @@\r\n${'+\r\n'.repeat(count)}${tail}`
    save(raw, additions(50_000))
    assert.equal((await passed('prepare')).changedLines, 50_000)
    save(raw, additions(60_000))
    await refused(/Review index exceeds 16 MiB/, 'prepare', { more: [] })
    await refused(/Review index exceeds 16 MiB/, 'prepare')
    save(raw, additions(70_000, 'invalid tail'))
    await refused(/Review index exceeds 16 MiB/, 'prepare')
  })

  test('観点別の結果を、同じ差分の変更行と根拠に照らし、報告書と次のテストにまとめる', async t => {
    const { folder, save, read, passed, refused } = await review(t)
    save(raw, patch)
    const { sha256: digest } = await passed('prepare', '--apply')
    await refused(/review-results/, 'report')
    const row = { severity: 'High', path: '料金.js', side: 'new', line: 4, confidence: 91, issue: '意図しない料金変更', evidence: '仕様書記載の単価は 5', fix: '単価を戻す' }
    const reviews = views.map(view => ({ view, status: 'SKIPPED', basis: '範囲外', findings: [] }))
    reviews[0] = { view: 'implementation', status: 'EXECUTED', basis: '料金表', findings: [row, { ...row, confidence: 50, issue: '未確定' }, { ...row, confidence: 40, severity: 'Critical', issue: '要確認' }] }
    const data = { sha256: digest, reviews, nextTests: ['数量 1 の合計は 5'] }
    const changed = change => { const copy = structuredClone(data); change(copy); return copy }
    const wrong = [
      [/different patch/, copy => { copy.sha256 = 'different' }], [/each review perspective once/, copy => copy.reviews.pop()], [/each review perspective once/, copy => { copy.reviews[4].view = 'testing' }],
      [/Missing status/, copy => { copy.reviews[1].status = 'PASS' }], [/Unevaluated view/, copy => { copy.reviews[1].findings = [row] }], [/next tests/, copy => { copy.nextTests = [] }],
      [/outside/, copy => { copy.reviews[0].findings[0].line = 3 }], [/outside/, copy => { copy.reviews[0].findings[0].path = '別.js' }], [/nonempty/, copy => { copy.reviews[0].findings[0].evidence = '' }],
      [/severity or confidence/, copy => { copy.reviews[0].findings[0].confidence = 101 }], [/severity or confidence/, copy => { copy.reviews[0].findings[0].severity = 'Info' }]
    ]
    for (const [reason, change] of wrong) { save(results, changed(change)); await refused(reason, 'report') }
    save(results, data)
    save(raw, patch.replace('* 6', '* 9'))
    await refused(/changed/, 'report')
    save(raw, patch)

    const before = snapshot(folder)
    const preview = await passed('report')
    assert.deepEqual([preview.preview, preview.outputs], [true, ['review-summary.md', 'next-tests.md']])
    assertUnchanged(before, snapshot(folder))
    await passed('report', '--apply')
    const summary = read('review-summary.md')
    assert.match(summary, /CR-001　High/)
    assert.match(summary, /要人間確認（低信頼）.*要確認/)
    assert.match(summary, /低信頼のため除外　1 件/)
    assert.match(summary, /testing　SKIPPED　範囲外/)
    assert.doesNotMatch(summary, /Ready to Merge|未確定/)
    assert.match(read('next-tests.md'), /未実施[^]*数量 1 の合計は 5/)
    await refused(/already exists/, 'report')
    // 報告書が片方でも残っていれば、もう片方も作らない。
    remove(folder, 'next-tests.md')
    await refused(/already exists: review-summary\.md/, 'report')
    assert.equal(read(raw), patch)
  })

  test('入力がリンクなら、たどらずに止まる', async t => {
    const { root, folder, save, refused } = await review(t)
    save(raw, patch)
    linkSync(join(folder, raw), join(folder, 'inputs/別名.diff'))
    await refused(/unlinked input file/, 'prepare')
    const other = '20261213_02_link', place = join(dirname(folder), other)
    write(place, 'progress.md', '# 作業\n')
    remove(folder, 'inputs/別名.diff')
    linkDirectory(place, 'inputs', join(folder, 'inputs'))
    await refused(/Unexpected link/, 'prepare', { id: other })
    assert.ok(!has(root, `.agent/.local/work/${other}/workspace`))
  })

  test('除外の設定が無いリポジトリでも、作業を始め、2 つの報告書を進捗に残して続けられる', async t => {
    const { root } = await copied(t)
    write(root, '.gitignore', 'dist/\n')
    remove(root, '.agent')
    commit(root, '除外の設定なし')
    const work = async (...args) => JSON.parse((await node('scripts/_shared/work/work.mjs', [...args, '--root', root, '--owner', 'test:0001', '--apply'].filter(arg => args[0] !== 'resume' || !['--owner', 'test:0001', '--apply'].includes(arg)))).stdout)
    const started = await work('start', '--topic', '差分', '--goal', '差分を確かめる', '--gitignore', 'skip')
    assert.deepEqual([started.ok, started.ignored, started.gitignoreAnswer], [true, false, 'skip'])
    write(root, `${started.folder}/${raw}`, patch)
    const local = async mode => assert.equal((await node('scripts/local-review.mjs', [mode, '--root', root, '--task', started.task, '--apply'])).code, 0, mode)
    await local('prepare')
    write(root, `${started.folder}/${results}`, { sha256: sha256(patch), reviews: views.map(view => ({ view, status: '対象外', basis: '範囲外', findings: [] })), nextTests: ['数量 1 の合計は 5'] })
    await local('report')
    // 1 回の更新で示せる成果物は 1 つなので、続けて記録する。
    let { sha } = started
    for (const artifact of ['review-summary.md', 'next-tests.md']) ({ sha } = await work('update', '--task', started.task, '--sha', sha, '--status', '引き継ぎ待ち', '--done', '報告書を作った', '--next', 'テストを頼む', '--artifact', artifact))
    const { artifacts, status } = await work('resume', '--task', started.task)
    assert.deepEqual([artifacts, status], [['review-summary.md', 'next-tests.md'], '引き継ぎ待ち'])
    assert.equal(readText(root, '.gitignore'), 'dist/\n')
  })

  // レビューは、ここで止めずに、記録をせずに続ける（execution-context.md の「作業 ID を採れないとき」）。
  test('作業 ID を採れない場所では、採番のスクリプトは理由だけを返し、何も作らない', async t => {
    const places = {
      NOT_GIT_ROOT: () => {},
      NO_COMMIT: root => initialize(root),
      DETACHED_HEAD: root => { initialize(root); commit(root); git(root, 'checkout', '-q', '--detach') }
    }
    for (const [reason, prepare] of Object.entries(places)) {
      const root = temporary(t, 'v100-start-')
      prepare(root)
      const before = snapshot(root)
      const { code, stdout } = await node('scripts/_shared/work/work.mjs', ['start', '--root', root, '--topic', '差分', '--goal', '差分を確かめる', '--owner', 'test:0001', '--apply'])
      assert.deepEqual([code, JSON.parse(stdout).reason], [1, reason])
      assertUnchanged(before, snapshot(root), reason)
    }
  })
})

describe('deep-code-review 出力の検査と、投稿する本文', { concurrency: 4 }, () => {
  // 検査は、終了コードと決まった文だけを返す。入力の値を出さない。
  const inspect = async (kind, input) => {
    const { code, stdout, stderr } = await node('scripts/validation/validate-output.mjs', [kind], { input: typeof input === 'string' ? input : JSON.stringify(input) })
    assert.equal(stdout, '')
    if (!code) assert.equal(stderr, '')
    return { code, message: stderr.trim() }
  }
  const each = async (kind, code, inputs) => { for (const input of inputs) assert.equal((await inspect(kind, input)).code, code, JSON.stringify(input)) }
  const spec = { expected_behavior_summary: '全件表示', requirements: ['全件'], acceptance_criteria: [], conflicts: [], sources_used: [] }

  test('ツールの確認の報告には、見出しと中身が要る。失敗には、次の行動も要る', async () => {
    const report = body => `## env-setup 結果\r\n${body}`
    const failed = '### インストール失敗・要対応\r\n- gh 不在\r\n'
    await each('env', 0, [
      ...['### 既にインストール済み\n- gh 2.0', '### 未インストール\n- jq', '### インストール実行\n- gh 成功', `${failed}### 推奨アクション\r\n- 導入手順を再確認`].map(report),
      report('### 未インストール\n- gh\nAuthorization: Basic ***\nAccountKey=***')
    ])
    await each('env', 1, [
      '### 既にインストール済み\n- gh 2.0',
      ...[failed, `${failed}### 推奨アクション\n \n### 他の項目\n- dummy`, '### インストール失敗\n- 要対応', '### 既にインストール済み', '### 未インストール\n \n### インストール実行\n- gh 成功'].map(report),
      // 別の報告の中身を、この報告の分として数えない。
      ...['# 別の報告', '## 別の報告', '  ## 別の報告'].flatMap(line => [`${failed}${line}\n### 推奨アクション\n- 別件`, `${line}\n### 既にインストール済み\n- gh 2.0`]).map(report)
    ])
  })

  test('推論した仕様の根拠には、種類ごとに決まった優先順位と、外部資料の取得の結果が要る', async () => {
    const types = ['spec', 'description-section', 'external-link', 'description-path', 'comment', 'bot-comment', 'commit-message']
    const sources = types.map((type, i) => ({ type, priority: i + 1, ...(type === 'external-link' && { fetch_status: 'success' }) }))
    const [first, second, external] = sources
    const using = (...sources_used) => ({ ...spec, sources_used })
    await each('spec', 0, [spec, using(...sources), using(second), using(first, second), ...['success', 'skipped', 'failure'].map(fetch_status => using(second, { ...external, fetch_status })), { ...using(second, sources[4]), conflicts: ['説明は全件、過去コメントは10件'] }])
    await each('spec', 1, [
      ...sources.map(source => using({ ...source, priority: source.priority === 1 ? 2 : 1 })), using({ type: 'external-link', priority: 3 }), using(second, first), using({ type: 42, priority: 1 }), using({ type: 'x', priority: false }), using({ type: 'external-lnk', priority: 3 }), using(null),
      ...[{ requirements: false }, { acceptance_criteria: [1] }, { conflicts: {} }, { expected_behavior_summary: ' ' }, { sources_used: null }].map(change => ({ ...spec, ...change })), 'JSON ではない文'
    ])
  })

  test('認証情報の形の値があれば、値を出さずに断る', async () => {
    const samples = [...Object.values(shaped), shaped.basic.replace(' ', '\t'), 'AccountKey=example', 'SharedAccessKey=example', 'https://example.invalid/?sig=example', 'authorization: example']
    for (const sample of samples) for (const [kind, input] of [['env', `## env-setup 結果\n### 未インストール\n- ${sample}`], ['spec', { ...spec, expected_behavior_summary: sample }]]) {
      assert.deepEqual(await inspect(kind, input), { code: 1, message: 'Potential credentials in report' }, `${kind} ${sample.slice(0, 6)}`)
    }
  })

  test('自分のコメントかどうかは、大文字と小文字を区別せずに比べ、決められないときは別の値を返す', async () => {
    const cases = [
      ['github', 'demo', 'Demo', 0], ['github', 'demo', 'other', 1], ['github', 'demo', '', 2], ['github', '', '', 2], ['github', 'de mo', 'de mo', 2], ['azure', 'A@example.invalid', 'a@example.invalid', 0], ['azure', 'a@example.invalid', 'b@example.invalid', 1],
      ['ntlm', 'A\\demo', 'demo@a', 0], ['ntlm', 'A\\demo', 'A\\other', 1], ['ntlm', 'A\\demo', 'B\\demo', 2], ['ntlm', 'A\\demo', 'demo', 2], ['ntlm', 'A\\demo', 'demo', 0, { same_domain: true }], ['other', 'demo', 'demo', 2]
    ]
    for (const [service, current_user, author, wanted, more] of cases) {
      const { code, stdout, stderr } = await node('scripts/comments/check-author.mjs', [service], { input: JSON.stringify({ current_user, author, ...more }) })
      assert.deepEqual([code, stdout, stderr], [wanted, '', ''], `${service} ${current_user} ${author}`)
    }
  })

  test('投稿する本文から、認証情報の形の値、外部の画像、危険な行き先のリンクを除く', async () => {
    const cases = [
      ['![追跡](https://example.invalid/a.png)本文', '本文'], ['<img src="https://example.invalid/a.png">本文', '本文'], ['[開く](javascript:alert)', '[開く]'], ['[開く](DATA:text)', '[開く]'], ['[説明](https://example.invalid/)', '[説明](https://example.invalid/)'],
      ['password: example', 'password: ***'], ['token=example', 'token=***'], [shaped.bearer, 'Bearer ***'], [shaped.basic, 'Basic ***'], [shaped.github, 'gh*_***'], [shaped.fine, 'github_pat_***'], [shaped.jwt, '<JWT-token-redacted>'],
      [shaped.aws, 'AKIA***'], [shaped.google, 'AIza***'], [shaped.slack, 'xox*-***'], ['AccountKey=example;次', 'AccountKey=***;次'], ['https://example.invalid/?sig=example&x=1', 'https://example.invalid/?sig=***&x=1'],
      [`${shaped.pem}\nexample\n-----END TEST PRIVATE KEY-----\n続き`, '<private-key-redacted>\n続き'], ['合計は 5。`total()` を直す', '合計は 5。`total()` を直す']
    ]
    for (const [input, wanted] of cases) {
      const { code, stdout } = await sh('scripts/comments/redact.sh', [], { input })
      assert.deepEqual([code, stdout], [0, wanted], wanted)
    }
  })

  test('意図しない番号とメンションだけを打ち消し、リンクとコードは残す。危険な本文は通さない', async () => {
    const escape = (args, input) => node('scripts/comments/escape-references.mjs', args, { input })
    const input = '#1 !2 @test [#2](url) `@code` a@example.invalid\n~~~\n#3\n~~~'
    const { code, stdout } = await escape([], input)
    assert.deepEqual([code, stdout], [0, '\\#1 \\!2 \\@test [#2](url) `@code` a@example.invalid\n~~~\n#3\n~~~'])
    assert.equal((await escape(['--check'], stdout)).code, 0)
    assert.equal((await escape(['--check'], input)).code, 1)
    for (const unsafe of ['<img src="fixture">', '[x](javascript:y)', '![x](https://example.invalid/)']) {
      const refused = await escape([], unsafe)
      assert.deepEqual([refused.code, refused.stdout], [1, ''], unsafe)
    }
  })

  test('次のレビュー回を始めると、前の回の対応表を 1 つ残す。別の PR と、決まった場所の外は断る', async t => {
    const { folder } = await copied(t, { task: '20261214_01_確認' })
    const [first, second] = ['a', 'b'].map(letter => letter.repeat(40))
    const start = async (...args) => (await node('skills/pr-review/scripts/state/start-review.mjs', args)).code
    const map = (suffix = '') => readJson(folder, `finding-thread-map${suffix}.json`)
    assert.equal(await start(folder, '4', first), 0)
    assert.deepEqual(map(), { pr_id: '4', head_sha: first, review_run: 1, mappings: [] })
    assert.equal(await start(folder, '4', second), 0)
    assert.deepEqual([map().review_run, map().head_sha, map('.prev').head_sha], [2, second, first])
    const before = snapshot(folder)
    for (const args of [[folder, '5', first], [folder, '0', first], [folder, '4', first.slice(1)], [dirname(folder), '4', first], [join(folder, 'workspace'), '4', first]]) assert.equal(await start(...args), 1, args[1])
    assertUnchanged(before, snapshot(folder))
    write(folder, 'finding-thread-map.json', '壊れた内容')
    assert.equal(await start(folder, '4', first), 1)
    assert.equal(readText(folder, 'finding-thread-map.json'), '壊れた内容')
    assert.ok(!has(folder, 'finding-thread-map.json.lock'))
  })
})

describe('deep-code-review 比べる相手と、読んでよい資料', { concurrency: 4 }, () => {
  test('比べるブランチは、develop・main・master・リモートの既定の順で、最初にあるもの。どれも無ければ失敗する', async t => {
    const { root } = await copied(t)
    const select = async () => { const { code, stdout } = await sh('scripts/scope/select-base.sh', [], { cwd: root }); return code ? 'なし' : stdout.trim() }
    assert.equal(await select(), 'なし')
    git(root, 'symbolic-ref', 'refs/remotes/origin/HEAD', 'refs/remotes/origin/trunk')
    assert.equal(await select(), 'なし', '指す先が無い')
    for (const branch of ['trunk', 'master', 'main', 'develop']) {
      git(root, 'update-ref', `refs/remotes/origin/${branch}`, 'HEAD')
      assert.equal(await select(), `origin/${branch}`)
    }
  })

  // 作業 ID を採れないときの手順書に書いた命令を、そのまま動かす。part を含む命令は、1 つに決まる。
  const documented = part => {
    const found = [...new Set([...readText(plugin, 'references/without-task-id.md').matchAll(/`(git [^`]+)`/g)].map(match => match[1]).filter(command => command.includes(part)))]
    assert.equal(found.length, 1, `${part} を含む命令: ${found.join(' と ')}`)
    return found[0]
  }
  const perform = (root, command) => launch(bash, ['-c', command], { cwd: root, env: { GIT_CONFIG_NOSYSTEM: '1', GIT_CONFIG_GLOBAL: windows ? 'NUL' : '/dev/null' } })
  // 差分に出たファイル。命令が失敗すれば、その終了コード。
  const changedBy = async (root, command) => {
    const { code, stdout } = await perform(root, command)
    return code || [...stdout.matchAll(/^\+\+\+ b\/(.*)$/gm)].map(match => match[1])
  }
  const base = async root => { const { code, stdout } = await sh('scripts/scope/select-base.sh', [], { cwd: root }); return code ? 'なし' : stdout.trim() }

  test('CI の取り出しでも、ブランチを切らずに、手順書の命令で差分を取れる。履歴が浅ければ取れないと分かり、履歴を足せば取れる', async t => {
    const area = temporary(t, 'v100-ci-'), origin = join(area, 'origin'), changed = ['変更1.txt', '変更2.txt'], latest = ['後から.txt']
    const save = (...files) => { for (const file of files) { write(origin, file, file + '\n'); commit(origin, file) } }
    const merge = (into, other, name) => { git(origin, 'checkout', '-q', '--detach', into); git(origin, 'merge', '-q', '--no-ff', '-m', name, other); git(origin, 'update-ref', `refs/pull/1/${name}`, 'HEAD') }
    mkdirSync(origin)
    initialize(origin)
    save('初め.txt')
    git(origin, 'checkout', '-q', '-b', 'feature')
    save(...changed)
    git(origin, 'checkout', '-q', 'main')
    save(...latest)
    merge('main', 'feature', 'merge')
    merge('feature', 'main', 'reverse')
    git(origin, 'checkout', '-q', 'main')
    const take = (label, ref, ...fetch) => {
      const root = join(area, label)
      mkdirSync(root)
      initialize(root)
      git(root, 'remote', 'add', 'origin', pathToFileURL(origin).href)
      git(root, 'fetch', '-q', '--no-tags', ...fetch)
      git(root, 'checkout', '-q', '--force', '--detach', ref)
      assert.equal(git(root, 'branch', '--show-current'), '', label)
      return root
    }
    const heads = '+refs/heads/*:refs/remotes/origin/*', pull = name => `+refs/pull/1/${name}:refs/remotes/pull/1/${name}`
    const compared = async root => changedBy(root, documented('...HEAD').replace('<比較先>', await base(root)))
    const last = root => changedBy(root, documented('HEAD~1 HEAD'))
    const deepen = async root => assert.equal((await perform(root, documented('--unshallow'))).code, 0)
    // 履歴が浅く、親を読めない。手順書の 2 つの命令で見分けられ、git show は全てのファイルを追加として出す。
    const assertCut = async (root, parents) => {
      assert.equal((await perform(root, documented('--is-shallow-repository'))).stdout.trim(), 'true')
      assert.equal((await perform(root, documented('cat-file'))).stdout.split('\n').filter(line => line.startsWith('parent ')).length, parents)
      assert.equal(typeof await last(root), 'number')
      assert.ok((await changedBy(root, documented('git show'))).includes('初め.txt'))
    }

    const full = take('履歴の全部', 'refs/remotes/pull/1/merge', 'origin', heads, pull('merge'))
    assert.deepEqual([await base(full), await compared(full)], ['origin/main', changed])
    // 既定のブランチのコミットを直に取り出すと、比較先との差分は空になる。直近のコミットを見る。
    git(full, 'checkout', '-q', '--detach', 'origin/main')
    assert.deepEqual([await compared(full), await last(full)], [[], latest])

    // 比較先が無くても、マージの版の親があれば、PR の差分を取れる。git show には、競合の無いマージの差分が出ない。
    const two = take('深さ 2', 'refs/remotes/pull/1/merge', '--depth=2', 'origin', pull('merge'))
    assert.deepEqual([await base(two), await changedBy(two, documented('git show')), await last(two)], ['なし', [], changed])
    // PR の版に比較先を取り込んだマージでは、2 つ目の親と比べる。
    const reverse = take('逆の順', 'refs/remotes/pull/1/reverse', '--depth=2', 'origin', pull('reverse'))
    assert.deepEqual([await last(reverse), await changedBy(reverse, documented('HEAD^2 HEAD'))], [latest, changed])

    const one = take('深さ 1', 'refs/remotes/pull/1/merge', '--depth=1', 'origin', pull('merge'))
    assert.equal(await base(one), 'なし')
    await assertCut(one, 2)
    await deepen(one)
    assert.deepEqual([await base(one), await compared(one)], ['origin/main', changed])

    // 既定のブランチを深さ 1 で取り出すと、比較先はあるのに差分が空で、直近のコミットも読めない。
    const tip = take('既定のブランチ', 'refs/remotes/origin/main', '--depth=1', 'origin', '+refs/heads/main:refs/remotes/origin/main')
    assert.deepEqual([await base(tip), await compared(tip)], ['origin/main', []])
    await assertCut(tip, 1)
    await deepen(tip)
    assert.deepEqual(await last(tip), latest)

    // push で始まる CI は、作業用のブランチの上で、そのブランチだけを浅く取り出す。
    const pushed = take('push', 'refs/remotes/origin/feature', '--depth=1', 'origin', '+refs/heads/feature:refs/remotes/origin/feature')
    git(pushed, 'checkout', '-q', '-B', 'feature')
    assert.equal(await base(pushed), 'なし')
    await assertCut(pushed, 1)
    await deepen(pushed)
    assert.deepEqual([await base(pushed), await compared(pushed)], ['origin/main', changed])
  })

  test('認証情報のファイルは、手順書の命令で、値を出さずに名前だけを見分けて外せる。日本語の名前も、そのまま出る', async t => {
    const root = temporary(t, 'v100-名前-'), secrets = ['.env', '設定 [1]/.env']
    initialize(root)
    // git の既定では、英数字のほかの名前を "\350…" の形で出す。
    git(root, 'config', 'core.quotepath', 'true')
    for (const path of [...secrets, '設計.md']) write(root, path, `${path} の値\n`)
    const names = async command => { const { code, stdout } = await perform(root, command); assert.equal(code, 0); return stdout.split('\n').filter(Boolean).sort() }
    const all = ['.gitignore', '設計.md', ...secrets].sort()
    assert.deepEqual(await names(documented('ls-files --others')), all)
    git(root, 'add', '-A')
    assert.deepEqual(await names(documented('--staged --name-only')), all)
    const [, one] = /('[^']*<ファイル>')/.exec(documented('<ファイル>'))
    const { code, stdout } = await perform(root, documented('<ファイル>').replace(one, () => secrets.map(path => one.replace('<ファイル>', () => path)).join(' ')))
    assert.deepEqual([code, secrets.filter(path => stdout.includes(`${path} の値`)), stdout.includes('設計.md の値')], [0, [], true])
  })

  test('資料は、ルートの中の通常のファイルだけを読む', async t => {
    const area = temporary(t, 'v100-review-'), root = join(area, '対象 repo')
    for (const path of ['docs/仕様.md', '.git/config', '.env', '.env.local', 'credentials.json', '../外.md']) write(root, path, '内容\n')
    linkDirectory(root, 'link', join(root, 'docs'))
    const resolve = async path => { const { code, stdout, stderr } = await node('scripts/scope/document.mjs', [root, path]); return { code, stdout: stdout.trim(), stderr: stderr.trim() } }
    assert.deepEqual(await resolve('docs/仕様.md'), { code: 0, stdout: join(root, 'docs', '仕様.md'), stderr: '' })
    for (const path of ['../外.md', join(area, '外.md'), '/外.md', 'C:\\外.md', 'docs', '無い.md', 'docs/../docs/仕様.md', 'link/仕様.md', '.git/config', '.env', '.env.local', 'credentials.json', 'docs/仕様.md:stream', '']) {
      assert.deepEqual(await resolve(path), { code: 1, stdout: '', stderr: '資料の所在と読み取り範囲を確認してください' }, path)
    }
  })

  test('取得先は、許可した https のホストで、解決した全てのアドレスが公開のものに限り、確かめたアドレスに固定する', async () => {
    const { pin } = await load('scripts/fetch/pin.mjs')
    const url = 'https://docs.example/path', open = '93.184.216.34'
    const resolve = (...addresses) => async () => addresses.map(address => ({ address }))
    assert.equal(await pin(url, 'docs.example', resolve(open)), `docs.example:443:${open}`)
    assert.equal(await pin('https://docs.example:8443', 'other.example, DOCS.example', resolve('2606:4700::1')), 'docs.example:8443:[2606:4700::1]')
    for (const address of ['127.0.0.1', '10.0.0.1', '172.16.0.1', '192.168.0.1', '100.64.0.1', '169.254.169.254', '0.0.0.0', '::1', '::ffff:10.0.0.1', 'fe80::1', 'FD00::1', '64:ff9b::a00:1', 'bad']) await assert.rejects(pin(url, 'docs.example', resolve(open, address)), undefined, address)
    await assert.rejects(pin(url, 'docs.example', resolve()))
    for (const target of ['http://docs.example', 'https://docs.example:444:443', 'https://docs.example@other.example', 'https://x.docs.example', 'https://docs.example\\@other.example', 'file:///etc/hosts']) await assert.rejects(pin(target, 'docs.example', resolve(open)), undefined, target)
    for (const host of ['localhost', '127.0.0.1', '0x7f000001', '2130706433', 'metadata.google.internal', 'metadata.azure.com']) await assert.rejects(pin(`https://${host}/`, host, resolve(open)), undefined, host)
  })

  test('取得は、確かめた接続先に固定し、転送を追わない。成功のときだけ本文を渡し、プロキシ経由では始めない', async t => {
    // node と curl を、通信しない関数に差し替える。curl は、受け取った引数が決まりに合わなければ失敗する。
    const stubs = `
node() { [[ "$1" == */pin.mjs && "$2 $3" == 'https://docs.example/ docs.example' ]] && echo 'docs.example:443:93.184.216.34'; }
curl() {
  echo called >> "$CALLS"
  [[ "$1" == -q && "$*" == *' --globoff '* && "$*" == *'--resolve docs.example:443:93.184.216.34 '* && "$*" == *"--proto =https "* && "$*" == *'--max-time 30 '* && "$*" == *'--max-filesize 1048576 '* && "$*" == *' -- https://docs.example/' ]] || return 2
  while (($#)); do
    case "$1" in
      -L|--location*|--proxy*|-u|--user*|-H|--header*) return 2 ;;
      -o) head -c "$SIZE" /dev/zero | tr '\\0' p > "$2" ;;
    esac
    shift
  done
  printf '%s' "$STATUS"
}
export -f node curl
exec "$BASH" "$SCRIPT" https://docs.example/ docs.example`
    const calls = join(temporary(t, 'v100-fetch-'), 'calls')
    const script = join(plugin, 'scripts/fetch/safe_fetch.sh').replaceAll('\\', '/')
    // Windows では、大文字と小文字だけの違う名前は同じ変数になる。試す 1 つのほかだけを外す。
    const proxies = ['https_proxy', 'HTTPS_PROXY', 'all_proxy', 'ALL_PROXY']
    const fetch = (status, { size = 7, proxy = '' } = {}) => {
      const others = Object.fromEntries(proxies.filter(variable => variable.toUpperCase() !== proxy.toUpperCase()).map(variable => [variable, undefined]))
      return launch(bash, ['-c', stubs], { env: { ...others, STATUS: String(status), SIZE: String(size), SCRIPT: script, CALLS: calls.replaceAll('\\', '/'), ...(proxy && { [proxy]: 'http://proxy.example.invalid' }) } })
    }
    const fetched = await fetch(200)
    assert.deepEqual([fetched.code, fetched.stdout], [0, 'p'.repeat(7)], fetched.stderr)
    for (const [status, options] of [[301], [302], [307], [401], [500], [200, { size: 1048577 }]]) {
      const { code, stdout, stderr } = await fetch(status, options)
      assert.deepEqual([code, stdout], [1, ''], String(status))
      assert.match(stderr, /ERROR/)
    }
    remove(dirname(calls), 'calls')
    for (const proxy of proxies) {
      const { code, stdout, stderr } = await fetch(200, { proxy })
      assert.deepEqual([code, stdout], [1, ''], proxy)
      assert.match(stderr, /プロキシ/)
    }
    assert.ok(!has(dirname(calls), 'calls'), 'プロキシ経由なのに取得を始めた')
  })
})

describe('deep-code-review PR 用の作業ツリー', { concurrency: 4 }, () => {
  const tool = 'scripts/worktree/review-tree.mjs', area = 'workspace/deep-code-review/_worktree', topic = 'sample/topic'
  const slashed = path => path.replaceAll('\\', '/')
  // 通信しない ssh。before の命令を動かしてから、手元のリポジトリを渡す。効かなければ、本物の ssh が、この端末の閉じたポートに断られる。
  function localSsh(home, root, before = '') {
    write(home, 'ssh.sh', `${before}\nexec git-upload-pack '${slashed(root)}'\n`)
    return { url: 'ssh://git@127.0.0.1:1/repo', given: { GIT_SSH_COMMAND: `sh '${slashed(join(home, 'ssh.sh'))}'`, GIT_SSH_VARIANT: 'ssh' } }
  }
  // 環境変数で渡す Git の設定の組。
  const pairs = (...entries) => Object.fromEntries([['GIT_CONFIG_COUNT', String(entries.length)], ...entries.flatMap(([key, value], i) => [[`GIT_CONFIG_KEY_${i}`, key], [`GIT_CONFIG_VALUE_${i}`, value]])])
  // スクリプトの写し。そのままでは起こせない条件（所有者の違い、長い時間）だけを差し込む。
  function altered(t, ...changes) {
    const from = temporary(t, 'v100-altered-')
    cpSync(join(plugin, 'scripts'), join(from, 'scripts'), { recursive: true })
    for (const [path, before, after] of changes) editText(from, path, text => text.replace(before, () => after))
    return { script: join(from, tool) }
  }
  // 消せないものを作り、元に戻す関数を返す。Windows では、下のフォルダを作業ディレクトリにした子プロセスか、書き込みと削除の共有を許さずに
  // 開いたファイル。ほかでは、使われていても消せるので、書き込めないフォルダ（root には効かない）。
  const superuser = process.getuid?.() === 0 && 'root には、書き込めないフォルダが効かない'
  async function occupied(folder, file) {
    if (!windows) { chmodSync(folder, 0o555); return () => chmodSync(folder, 0o755) }
    const script = file && `$f = [IO.File]::Open('${join(folder, file).replaceAll("'", "''")}', 'Open', 'Read', 'Read'); 'ok'; Start-Sleep 600`
    const child = file ? spawn('powershell.exe', ['-NoProfile', '-Command', script], { stdio: ['ignore', 'pipe', 'ignore'], windowsHide: true })
      : spawn(process.execPath, ['-e', 'console.log("ok"); setInterval(() => {}, 1000)'], { cwd: folder, stdio: ['ignore', 'pipe', 'ignore'], windowsHide: true })
    await once(child.stdout, 'data')
    return async () => { child.kill(); await once(child, 'close') }
  }
  // PR のブランチに変更を足し、新しい head を返す。null は、ファイルを消す。
  function advance(root, files) {
    git(root, 'checkout', '-q', topic)
    for (const [path, text] of Object.entries(files)) {
      if (text === null) remove(root, path)
      else write(root, path, text)
      git(root, 'add', '--', path)
    }
    git(root, 'commit', '-q', '-m', 'PR の変更')
    git(root, 'checkout', '-q', 'main')
    return git(root, 'rev-parse', topic)
  }
  function withTopic({ root, folder }, files) {
    const metadata = `- 対象ブランチ／基準コミット　main / ${git(root, 'rev-parse', 'HEAD')}\n`
    git(root, 'remote', 'add', 'origin', root)
    git(root, 'branch', topic)
    write(folder, 'progress.md', metadata)
    return { metadata, head: files ? advance(root, files) : git(root, 'rev-parse', topic) }
  }
  // 取得先を自分自身にした、使い捨てのリポジトリ。files は、PR のブランチで足すファイル。利用者の Git の設定は読ませない。
  async function reviewing(t, { ignored = true, files, prepare = () => {} } = {}) {
    const { root, task, folder, head, metadata } = await copied(t, { task: '20261214_01_試験', ignored, files }, withTopic)
    git(root, 'remote', 'set-url', 'origin', root)
    prepare({ root, folder })
    const home = temporary(t, 'v100-home-')
    const base = { HOME: home, USERPROFILE: home, XDG_CONFIG_HOME: home, GIT_CONFIG_GLOBAL: join(home, 'none'), GIT_CONFIG_NOSYSTEM: '1', GIT_TERMINAL_PROMPT: '0', REVIEW_TASK_ID: task, REVIEW_HEAD: head, REVIEW_LIST_SHA: '', ...gitPath }
    const call = (args, env, { script = join(plugin, tool), ...options } = {}) => launch(process.execPath, [script, ...args], { cwd: home, env: { ...base, ...env }, ...options })
    const passed = async (...args) => { const { code, stdout, stderr } = await call(...args); assert.equal(code, 0, `${args[0]}\n${stderr}`); return stdout.trim() }
    const refused = async (reason, ...args) => { const { code, stdout, stderr } = await call(...args); assert.deepEqual([code, stdout], [1, ''], `${args[0]}\n${stderr}`); assert.match(stderr, reason) }
    // 利用者の作業の状態。リモート追跡ブランチは、取得で新しくなってよい。
    const state = () => ({ files: snapshot(root, { except: [`.agent/.local/work/${task}/workspace`] }), head: git(root, 'symbolic-ref', 'HEAD'), branches: git(root, 'for-each-ref', 'refs/heads') })
    const made = join(folder, area, `pr-${sha256(topic).slice(0, 20)}`)
    const registered = () => git(root, 'worktree', 'list').split('\n').length - 1
    // 今の一覧を確かめた印。
    const confirmed = async () => ({ REVIEW_LIST_SHA: JSON.parse(await passed(['preview', root])).sha256 })
    return { root, task, folder, head, home, base, metadata, made, registered, call, passed, refused, confirmed, state }
  }
  // 途中の状態の印だけを付ける。versions は、head のほかに中身が残っているかもしれない版。
  const mark = (made, versions = []) => editJson(dirname(made), `${basename(made)}.json`, item => ({ ...item, unfinished: versions }))
  // その場所の作業ツリーの、.git/worktrees の中の名前。
  const registeredAs = (root, made) => readdirSync(join(root, '.git/worktrees')).find(name => readText(root, `.git/worktrees/${name}/gitdir`).trim() === `${slashed(made)}/.git`)
  const filtering = (root, smudge) => { for (const [key, value] of [['clean', 'cat'], ['smudge', smudge], ['required', 'true']]) git(root, 'config', `filter.big.${key}`, value) }
  const mine = 'MINE\n', byUser = path => `echo MINE > ${path}`
  // 新しい作業ツリーを作れて、前のものは、名前を伝えて隣へ移してある。
  async function movedAside({ call, made }, [args, env], names, n = 1) {
    const { code, stdout, stderr } = await call(args, env)
    assert.deepEqual([code, stdout.trim()], [0, made], stderr)
    assert.ok(stderr.includes('消さずに隣へ移した') && stderr.includes(`${made}.${n}`), stderr)
    for (const name of names) assert.ok(stderr.includes(JSON.stringify(name)), stderr)
    return `${made}.${n}`
  }
  const setup = root => ['setup', root, topic]
  const clear = root => ['teardown', root, '--all', '--apply']
  const operations = root => [['list', root], ['preview', root], setup(root), clear(root)]

  test('進捗の基準コミットは、1 つに決まる、HEAD かその祖先のコミットだけを認める', async () => {
    const { readProgress } = await load('scripts/progress-anchor.mjs')
    const oid = `abcdef0${'1'.repeat(33)}`, short = Buffer.from('対象　main / 基準コミット abcdef0')
    const read = git => readProgress(short, plugin, 'main', git)
    const answers = { 'rev-parse': oid, 'cat-file': 'commit', 'merge-base': '' }
    assert.equal(read(command => answers[command]).contents, String(short))
    for (const value of ['', `${oid}\n${oid.replace(/1$/, '2')}`, '0'.repeat(40)]) assert.throws(() => read(command => ({ ...answers, 'rev-parse': value })[command]), /ambiguous/)
    assert.throws(() => read(command => ({ ...answers, 'cat-file': 'tree' })[command]), /commit/)
    assert.throws(() => read(command => { if (command === 'merge-base') throw Error('not ancestor'); return answers[command] }), /not ancestor/)
  })

  test('続けてよいかの判断が、共有の作業 ID の手順と一致し、どちらも進捗を書き換えない', async t => {
    const { root, task, folder, head, base, metadata, call } = await reviewing(t)
    write(folder, '資料(1).md', '見本\n')
    const legacy = `\uFEFF対象　main / 基準コミット ${head}\r\n`
    const agree = async (contents, ok) => {
      write(folder, 'progress.md', contents)
      const [resumed, listed] = await Promise.all([node('scripts/_shared/work/work.mjs', ['resume', '--root', root, '--task', task], { env: base }), call(['list', root])])
      assert.deepEqual([resumed.code, listed.code], ok ? [0, 0] : [1, 1], JSON.stringify(contents))
      if (ok) assert.equal(JSON.parse(resumed.stdout).contents, contents)
      assert.equal(readText(folder, 'progress.md'), contents)
    }
    for (const text of [metadata, legacy]) {
      await agree(`${text}[成果物](資料(1).md#結果)`, true)
      await agree(`${text.replace(head, head.slice(0, 7))}[成果物](資料%281%29.md)`, true)
      await agree(text + metadata.replace('main', 'other'), false)
      await agree(text.replace('main', 'other'), false)
    }
    for (const more of [metadata, '対象　main / 基準コミット 不明', '[資料](missing.md)', '[資料](資料(1).md', '[資料](../outside)']) await agree(metadata + more, false)
  })

  test('作業 ID が無い呼び出しと、足りない・余分な引数を断り、何も作らない', async t => {
    const { root, folder, refused } = await reviewing(t)
    const before = snapshot(root)
    for (const args of operations(root)) await refused(/Set REVIEW_TASK_ID/, args, { REVIEW_TASK_ID: '' })
    for (const id of ['../20261214_01_試験', '20261214_00_試験', '20261214_01_試験.']) await refused(/Set REVIEW_TASK_ID/, ['list', root], { REVIEW_TASK_ID: id })
    for (const args of [['list', root, '--apply'], ['preview', root, topic], ['setup', root], ['setup', root, '--all'], ['setup', root, '../x'], ['setup', root, topic, '--upload-pack=x'], ['setup', root, topic, 'origin', 'x'], ['teardown', root, '--all'], ['teardown', root, topic], ['remove', root]]) await refused(/./, args)
    await refused(/Unexpected path/, ['list', root], { REVIEW_TASK_ID: '20261214_02_無い' })
    assertUnchanged(before, snapshot(root))
    assert.ok(!has(folder, 'workspace'))
  })

  test('確かめた head だけを、作業フォルダの中に取り出す。一覧と照合した分だけを消し、変更の残るものは残す', async t => {
    const { root, folder, head, made, passed, refused, state } = await reviewing(t)
    const before = state()
    await refused(/PR head mismatch/, setup(root), { REVIEW_HEAD: '0'.repeat(40) })
    assert.deepEqual(readdirSync(join(folder, area)), [])
    const checkout = await passed(setup(root))
    assert.equal(checkout, made)
    assert.deepEqual([git(checkout, 'rev-parse', 'HEAD'), git(checkout, 'branch', '--show-current')], [head, ''])
    assert.equal(await passed(setup(root)), checkout, '2 回目は、同じ作業ツリーを更新する')

    const list = await passed(['list', root])
    assert.match(list, new RegExp(`^${topic}\t[^\t]+\t[^\t]+\t${head}$`))
    assert.equal(list.split('\t')[2], checkout)
    const preview = JSON.parse(await passed(['preview', root]))
    assert.deepEqual(preview, { rows: list, sha256: sha256(list), ignored: true })

    await refused(/not confirmed/, clear(root))
    await refused(/not confirmed/, clear(root), { REVIEW_LIST_SHA: '0'.repeat(64) })
    const confirmed = { REVIEW_LIST_SHA: preview.sha256 }
    for (const [path, undo] of [['新しい.txt', () => remove(checkout, '新しい.txt')], ['.gitignore', () => git(checkout, 'checkout', '--', '.gitignore')]]) {
      write(checkout, path, '残す\n')
      await refused(new RegExp(`Preserving a worktree[^]*"${path.replace('.', '\\.')}"[^]*pr-[a-f0-9]{20}\\s*$`), clear(root), confirmed)
      await refused(/Preserving a worktree/, setup(root))
      assert.equal(readText(checkout, path), '残す\n')
      undo()
    }
    await refused(/./, ['teardown', root, 'sample/other', '--apply'], confirmed)
    assert.equal(await passed(clear(root), confirmed), `Removed: ${topic}`)
    assert.deepEqual(readdirSync(join(folder, area)), [])
    assert.deepEqual(state(), before, '利用者の作業の状態が変わった')
  })

  test('手順書が使うシェルの入口は、引数と終了コードをそのまま渡す', async t => {
    const { root, made: checkout, base } = await reviewing(t)
    const shell = async (script, args, env) => { const { code, stdout } = await sh(`scripts/worktree/${script}`, args, { env: { ...base, ...env } }); return [code, stdout.trim()] }
    assert.deepEqual(await shell('list.sh', [root]), [0, ''])
    assert.deepEqual(await shell('setup.sh', [root, topic, 'origin']), [0, checkout])
    const [code, list] = await shell('list.sh', [root])
    assert.deepEqual([code, list.split('\t')[2]], [0, checkout])
    assert.deepEqual(await shell('teardown.sh', [root, topic, '--apply']), [1, ''])
    assert.deepEqual(await shell('teardown.sh', [root, topic, '--apply'], { REVIEW_LIST_SHA: sha256(list) }), [0, `Removed: ${topic}`])
  })

  test('中身の移った作業ツリーと、記録の合わない作業ツリーを扱わない', async t => {
    const { root, folder, passed, refused } = await reviewing(t)
    const checkout = await passed(setup(root))
    const record = `${checkout.slice(folder.length + 1).replaceAll('\\', '/')}.json`
    git(checkout, 'checkout', '-q', '-b', '別の作業')
    for (const args of [['list', root], setup(root)]) await refused(/Review checkout has changed/, args)
    git(checkout, 'checkout', '-q', '--detach')
    const original = readText(folder, record)
    for (const change of [{ task: '20261214_02_別' }, { branch: 'sample/other' }, { head: '0'.repeat(40) }]) {
      write(folder, record, { ...JSON.parse(original), ...change })
      await refused(/./, ['list', root])
    }
    write(folder, record, original)
    assert.match(await passed(['list', root]), /^sample\/topic\t/)
  })

  test('除外の設定が無いだけなら、どの操作も止めず、状態として知らせる。標準出力の形は変えない', async t => {
    const { root, folder, made: checkout, call, state } = await reviewing(t, { ignored: false })
    const before = state()
    const run = async (args, env) => { const { code, stdout, stderr } = await call(args, env); assert.equal(code, 0, stderr); return { out: stdout.trim(), told: stderr.trim() } }
    assert.deepEqual(await run(['list', root]), { out: '', told: '' })
    const empty = await run(['preview', root])
    assert.deepEqual([JSON.parse(empty.out), empty.told], [{ rows: '', sha256: sha256(''), ignored: false }, ''])
    assert.ok(!has(folder, 'workspace'), '一覧で書いた')

    const made = await run(setup(root))
    assert.equal(made.out, checkout)
    assert.match(made.told, /^ignored: false/)
    const { rows, ignored } = JSON.parse((await run(['preview', root])).out)
    assert.equal(ignored, false)
    const cleared = await run(clear(root), { REVIEW_LIST_SHA: sha256(rows) })
    assert.equal(cleared.out, `Removed: ${topic}`)
    assert.match(cleared.told, /^ignored: false/)
    assert.deepEqual(state(), before, '.gitignore などを変えた')
    // 作業フォルダの側だけ、除外を取り消した案件も同じ。
    writeFileSync(join(root, '.gitignore'), '/.agent/.local/*\n!/.agent/.local/work/\n')
    assert.equal(JSON.parse((await run(['preview', root])).out).ignored, false)
  })

  test('除外の設定に入っていれば、知らせるものは無い', async t => {
    const { root, call } = await reviewing(t)
    const { code, stderr } = await call(setup(root))
    assert.deepEqual([code, stderr], [0, ''])
  })

  const stops = {
    '作業先に追跡済みのファイルがある': ['TRACKED_FILES', ({ root }) => { write(root, '.agent/.local/memo.md', '第三者の書いた文\n'); git(root, 'add', '-f', '.agent/.local/memo.md') }],
    '綴りの違う名前で追跡している': ['TRACKED_FILES', ({ root }) => git(root, 'update-index', '--add', '--cacheinfo', `100644,${git(root, 'hash-object', '-w', 'README.md')},.AGENT/.Local/memo.md`)],
    '作業先の途中に別のリポジトリがある': ['NESTED_REPOSITORY', ({ root }) => mkdirSync(join(root, '.agent/.git'))]
  }
  for (const [state, [reason, prepare]] of Object.entries(stops)) test(`${state}なら、どの操作も、理由コードを出して、何も変えずに止まる`, async t => {
    const { root, refused } = await reviewing(t, { prepare })
    const before = snapshot(root, { git: true })
    await Promise.all(operations(root).map(args => refused(new RegExp(`^${reason}: `), args)))
    assertUnchanged(before, snapshot(root, { git: true }))
  })

  test('経路にリンクがあるか、ルートでない場所では、何も変えずに止まる', async t => {
    const { root, task, folder, made, passed, refused } = await reviewing(t)
    const place = dirname(root)
    linkDirectory(place, 'alias', root)
    await refused(/^LINKED_PATH: /, ['list', join(place, 'alias')], {})
    mkdirSync(join(root, 'sub'))
    await refused(/^NOT_GIT_ROOT: /, ['list', join(root, 'sub')], {})
    await refused(/^NOT_GIT_ROOT: /, ['list', place], {})
    // 作業フォルダと、その中の置き場。
    const other = '20261214_02_link'
    linkDirectory(dirname(folder), other, folder)
    for (const args of operations(root)) await refused(/Unexpected path/, args, { REVIEW_TASK_ID: other })
    // 途中の印が付いていても、リンクに替わったフォルダは、リンクもその先も消さない。
    await passed(setup(root))
    editJson(dirname(made), `${basename(made)}.json`, item => ({ ...item, unfinished: true }))
    remove(dirname(made), basename(made))
    const beyond = join(place, '先')
    write(beyond, 'keep.txt', 'x\n')
    linkDirectory(dirname(made), basename(made), beyond)
    for (const args of operations(root)) await refused(/^Unexpected path/, args)
    assert.equal(readText(made, 'keep.txt'), 'x\n')
    remove(folder, 'workspace')
    const elsewhere = join(place, '外')
    mkdirSync(join(elsewhere, 'deep-code-review'), { recursive: true })
    linkDirectory(folder, 'workspace', elsewhere)
    for (const args of operations(root)) await refused(/Unexpected path/, args)
    assert.deepEqual(readdirSync(join(elsewhere, 'deep-code-review')), [], `${task} の外に書いた`)
  })

  // 設定の組は引き継ぐが、スクリプトの打ち消しが優先される。
  for (const [place, handed] of [['対象のリポジトリの設定', false], ['環境変数で渡した設定の組', true]]) test(`${place}に書かれたフックや fsmonitor の命令を動かさず、環境変数が指す別のリポジトリも見ない`, async t => {
    const { root, home, base, made, passed } = await reviewing(t)
    for (const path of ['hooks/post-checkout', 'hooks/reference-transaction', 'monitor.sh']) { write(home, path, `#!/bin/sh\necho x > '${slashed(join(home, '動いた'))}'\n`); chmodSync(join(home, path), 0o755) }
    const traps = [['core.hooksPath', slashed(join(home, 'hooks'))], ['core.fsmonitor', slashed(join(home, 'monitor.sh'))]]
    const sprung = () => { const found = has(home, '動いた'); remove(home, '動いた'); return found }
    const elsewhere = { GIT_DIR: join(home, '無い'), GIT_WORK_TREE: home, GIT_INDEX_FILE: join(home, 'index') }
    const given = handed ? pairs(...traps) : {}
    if (!handed) for (const trap of traps) git(root, 'config', ...trap)
    const plain = (...args) => launch('git', ['-C', root, ...args], { env: { ...base, ...given } })
    await plain('checkout', '-q', '--detach')
    assert.ok(sprung(), 'フックのわなが働いていないので、試験になっていない')
    await plain('-c', 'core.hooksPath=/dev/null', 'checkout', '-q', 'main')
    remove(home, '動いた')
    await plain('status')
    assert.ok(sprung(), 'fsmonitor のわなが働いていないので、試験になっていない')

    // 作る・更新する・一覧・消す。
    for (let i = 0; i < 2; i++) await passed(setup(root), given)
    const listed = await passed(['list', root], { ...given, ...elsewhere })
    assert.equal(listed.split('\t')[2], made)
    await passed(clear(root), { ...given, ...elsewhere, REVIEW_LIST_SHA: sha256(listed) })
    assert.ok(!sprung())
  })

  test('環境変数で渡した接続と Git の設定が、取得に効く', async t => {
    const { root, home, made, passed, refused } = await reviewing(t)
    write(home, 'other.gitconfig', `[url "${slashed(root)}"]\n\tinsteadOf = nowhere\n`)
    // nowhere は手元に無いパスなので、書き換えの設定が効かなければ、その場で失敗する。
    const ways = [{ url: 'nowhere', given: { GIT_CONFIG_GLOBAL: join(home, 'other.gitconfig') } }, { url: 'nowhere', given: pairs([`url.${slashed(root)}.insteadOf`, 'nowhere']) }, localSsh(home, root)]
    for (const { url, given } of ways) {
      git(root, 'remote', 'set-url', 'origin', url)
      assert.equal(await passed(setup(root), given), made, Object.keys(given)[0])
    }
    git(root, 'remote', 'set-url', 'origin', 'nowhere')
    await refused(/Cannot verify/, setup(root))
  })

  test('所有者の違うリポジトリでも、環境変数で信頼を渡されていれば、作成から整理までできる', async t => {
    const { root, home, made, passed, refused } = await reviewing(t)
    // 隔離したアカウントで命令を動かすホスト（Codex の Windows など）は、safe.directory を設定の組で渡す。所有者の違いは、git の試験用の変数で起こす。
    // 端末の設定は、全てのリポジトリを信頼していることがあるので（GitHub Actions の端末など）、読ませない。
    const other = altered(t, ['scripts/_shared/work/repository.mjs', "GIT_TERMINAL_PROMPT: '0' })", "GIT_TERMINAL_PROMPT: '0', GIT_TEST_ASSUME_DIFFERENT_OWNER: '1', GIT_CONFIG_NOSYSTEM: '1' })"], [tool, 'const here = ', "Object.assign(environment, { GIT_TEST_ASSUME_DIFFERENT_OWNER: '1', GIT_CONFIG_NOSYSTEM: '1' })\nconst here = "])
    // 取得先は、実際にはサーバーなので、設定ファイルで許しておく。
    const origin = join(dirname(root), 'origin.git')
    git(root, 'clone', '-q', '--bare', '.', origin)
    git(root, 'remote', 'set-url', 'origin', origin)
    write(home, 'origin.gitconfig', `[safe]\n\tdirectory = ${slashed(origin)}\n`)
    const known = { GIT_CONFIG_GLOBAL: join(home, 'origin.gitconfig') }
    // 試験用の変数は、全ての場所を他人のものとみなす。作業ツリーは、実際には作った本人のものになるので、その場所も許す。
    const trusted = { ...known, ...pairs(['safe.directory', slashed(root)], ['safe.directory', slashed(made)]) }
    for (const args of [['list', root], setup(root)]) await refused(/^NOT_GIT_ROOT: /, args, known, other)
    assert.equal(await passed(setup(root), trusted, other), made)
    const { rows, sha256: listed } = JSON.parse(await passed(['preview', root], trusted, other))
    assert.equal(rows.split('\t')[2], made)
    assert.equal(await passed(clear(root), { ...trusted, REVIEW_LIST_SHA: listed }, other), `Removed: ${topic}`)
  })

  const filtered = { '.gitattributes': '*.bin filter=big\n', 'data.bin': 'x\n' }
  test('取り出しに失敗したら、作りかけを片付けて止まる。その後の一覧も取り出しも止まらず、GIT_LFS_ の指定も効く', async t => {
    const { root, folder, made, registered, passed, refused } = await reviewing(t, { files: filtered })
    // git-lfs と同じく、GIT_LFS_SKIP_SMUDGE=1 なら素通しし、そうでなければ、実体を取れずに失敗するフィルター。
    git(root, 'config', 'filter.big.smudge', 'test "$GIT_LFS_SKIP_SMUDGE" = 1 && cat')
    git(root, 'config', 'filter.big.required', 'true')
    const skipped = { GIT_LFS_SKIP_SMUDGE: '1' }
    await refused(/^Cannot verify or change the requested review worktree\s*$/, setup(root))
    assert.deepEqual([readdirSync(join(folder, area)), registered()], [[], 0])
    // まだ掴まれていて消せなかった空のフォルダは、無いものとして扱う。中身があれば、消さずに止まる。
    mkdirSync(made)
    assert.equal(await passed(['list', root]), '')
    write(made, 'note.txt', '人が置いたもの\n')
    for (const args of [['list', root], setup(root)]) await refused(/Unexpected path/, args, skipped)
    assert.equal(readText(made, 'note.txt'), '人が置いたもの\n')
    remove(made, 'note.txt')
    assert.equal(await passed(setup(root), skipped), made)
    assert.equal(readText(made, 'data.bin'), 'x\n')
  })

  test('更新の途中で失敗したら、途中の作業ツリーを片付けたと伝えて止まり、次に作り直せる', async t => {
    const { root, folder, made, registered, passed, refused } = await reviewing(t, { files: filtered })
    await passed(setup(root))
    const next = { REVIEW_HEAD: advance(root, { 'data.bin': '新しい中身\n', 'z.txt': 'x\n' }) }
    // git は、索引が新しいうちはファイルを読み直して確かめるので、git-lfs と同じく clean も決めておく。
    filtering(root, 'false')
    await refused(/^Cannot verify[^]*前の作業ツリーも片付けた/, setup(root), next)
    assert.deepEqual([readdirSync(join(folder, area)), registered()], [[], 0])
    assert.equal(await passed(['list', root]), '')
    git(root, 'config', 'filter.big.smudge', 'cat')
    assert.equal(await passed(setup(root), next), made)
    assert.equal(readText(made, 'data.bin'), '新しい中身\n')
  })

  const remains = /途中の状態で残っている/, held = 'held/keep.txt'
  test('更新に失敗して消せないものが残っても、一覧とほかの PR は止まらない。使われなくなれば作り直せて、その間に置かれたものは消さない', { skip: superuser }, async t => {
    const { root, made, passed, refused, call, confirmed } = await reviewing(t, { files: { ...filtered, [held]: 'x\n' } })
    const other = ['setup', root, 'sample/other'], first = { REVIEW_HEAD: git(root, 'rev-parse', 'main') }
    git(root, 'branch', 'sample/other', 'main')
    await passed(setup(root))
    const next = { REVIEW_HEAD: advance(root, { 'data.bin': '新しい中身\n' }) }
    filtering(root, 'false')
    const free = await occupied(dirname(join(made, held)))
    try {
      const failed = await call(setup(root), next)
      assert.deepEqual([failed.code, failed.stdout], [1, ''])
      assert.match(failed.stderr, remains)
      assert.ok(failed.stderr.includes(made), 'どの作業ツリーかを伝えない')
      // 一覧には残し、使えないことを伝える。
      const listed = await call(['list', root])
      assert.deepEqual([listed.code, listed.stdout.split('\t')[2]], [0, made])
      assert.ok(listed.stderr.includes('途中の状態') && listed.stderr.includes(made))
      await passed(other, first)
      await refused(remains, setup(root), next)
      write(made, 'note.txt', mine)
    } finally { await free() }
    git(root, 'config', 'filter.big.smudge', 'cat')
    // 整理では、そのまま残す。
    await refused(/"note\.txt"[^]*消さずに残した/, ['teardown', root, topic, '--apply'], await confirmed())
    assert.equal(readText(made, 'note.txt'), mine)
    const aside = await movedAside({ call, made }, [setup(root), next], ['note.txt'])
    assert.deepEqual([readText(aside, 'note.txt'), readText(made, 'data.bin')], [mine, '新しい中身\n'])
  })

  test('更新で書けないファイルや、消せないファイルがあれば、古い中身のまま成功とせず、失敗として止まる', { skip: superuser }, async t => {
    const { root, made, passed, refused } = await reviewing(t, { files: { [held]: '古い\n' } })
    await passed(setup(root))
    for (const text of ['新しい\n', null]) {
      const next = { REVIEW_HEAD: advance(root, { [held]: text }) }
      const free = await occupied(dirname(join(made, held)), 'keep.txt')
      try { await refused(remains, setup(root), next) } finally { await free() }
      assert.equal(await passed(setup(root), next), made)
      assert.equal(has(made, held) && readText(made, held), text ?? false)
      assert.deepEqual(readdirSync(dirname(made)).sort(), [basename(made), `${basename(made)}.json`])
    }
  })

  test('整理が途中で止まっても、続きから消せる。フォルダを手で消した後でも作り直せ、鍵の掛かった作業ツリーは消さない', { skip: superuser }, async t => {
    const { root, folder, made, passed, refused, confirmed } = await reviewing(t, { files: { [held]: 'x\n' } })
    const interrupted = async () => {
      await passed(setup(root))
      const free = await occupied(dirname(join(made, held)))
      try { await refused(remains, clear(root), await confirmed()) } finally { await free() }
    }
    await interrupted()
    assert.equal(await passed(clear(root), await confirmed()), `Removed: ${topic}`)
    assert.deepEqual(readdirSync(join(folder, area)), [])
    // 途中の印が付いたまま、手で消した場合と、何も無いときに手で消した場合。
    await interrupted()
    for (let i = 0; i < 2; i++) { remove(dirname(made), basename(made)); assert.equal(await passed(setup(root)), made) }
    // 鍵は、途中の状態になっていても外さない。
    git(root, 'worktree', 'lock', made)
    for (const prepare of [() => {}, () => mark(made)]) {
      prepare()
      await refused(/\/locked"[^]*消さずに残した/, clear(root), await confirmed())
    }
    await refused(/\/locked"[^]*消さずに残した/, setup(root))
    assert.equal(readText(made, held), 'x\n')
  })

  // --- 利用者のものを消さない ---------------------------------------------------------------------------------------
  test('手順書は、スクリプトが出す言葉で、残ったフォルダの扱いを引ける', () => {
    const [update, clear] = ['skills/pr-review/references/local-checkout-review.md', 'references/clear-worktree.md'].map(path => readText(plugin, path))
    for (const words of ['途中の状態で残っている', '消さずに隣へ移した', '消さずに残した']) assert.ok(update.includes(`\`${words}\``) && clear.includes(`| \`${words}\` |`), words)
    for (const words of ['Preserving a worktree', '途中の状態の作業ツリー', '前に、消さずに移した作業ツリー', '記録の無い登録が残っている', 'locked', 'modules', 'HEAD', 'index']) assert.ok(clear.includes(`\`${words}\``), words)
    // Windows では、中のジャンクションの先まで消す。
    assert.match(clear, /`git worktree remove --force` は勧めない/)
  })

  test('作業ツリーの中に、外を指すリンク（Windows ではジャンクション）があれば、先に触れずに残す', async t => {
    const review = await reviewing(t, { files: { [held]: 'x\n' } }), { root, made, passed, refused, confirmed } = review
    const beyond = outside(t)
    write(beyond.root, 'keep.txt', 'x\n')
    beyond.before = snapshot(beyond.root)
    await passed(setup(root))
    const next = { REVIEW_HEAD: advance(root, { [held]: '新しい\n' }) }
    // 追跡しているフォルダを、同じ中身の外のフォルダへのリンクに替える。Windows では、git の状態に出ない。
    remove(made, 'held')
    linkDirectory(made, 'held', beyond.root)
    await refused(/^Preserving/, setup(root), next)
    await refused(/^Preserving/, clear(root), await confirmed())
    assertUntouched(beyond, '追跡しているフォルダの代わり')
    remove(made, 'held')
    git(made, 'checkout', '--', 'held')
    // 途中の状態の作業ツリーに、npm link のようなリンクができている。
    linkDirectory(made, 'node_modules/library', beyond.root)
    mark(made)
    await refused(/"node_modules\/library"[^]*消さずに残した/, clear(root), await confirmed())
    const aside = await movedAside(review, [setup(root), next], ['node_modules/library'])
    assert.ok(lstatSync(join(aside, 'node_modules/library')).isSymbolicLink())
    assertUntouched(beyond, '途中の状態')
  })

  // PR にサブモジュール（lib）を足す。pin は、その指す先を変えて、新しい head を渡す。中の変更は、git の状態に出ない指定にする。
  function withLibrary(root) {
    const library = join(dirname(root), 'library')
    mkdirSync(library)
    initialize(library)
    write(library, 'code.txt', '1\n')
    const first = commit(library)
    const pin = (target, files = {}) => {
      git(root, 'checkout', '-q', topic)
      write(root, '.gitmodules', `[submodule "lib"]\n\tpath = lib\n\turl = ${slashed(library)}\n\tignore = all\n`)
      for (const [path, text] of Object.entries(files)) write(root, path, text)
      git(root, 'add', '.gitmodules', ...Object.keys(files))
      git(root, 'update-index', '--add', '--cacheinfo', `160000,${target},lib`)
      git(root, 'commit', '-q', '-m', 'サブモジュールの指す先')
      git(root, 'checkout', '-q', '-f', 'main')
      return { REVIEW_HEAD: git(root, 'rev-parse', topic) }
    }
    return { library, first, pin }
  }

  test('サブモジュールの場所に利用者が置いたものは、git の状態に出なくても、変更として残す', async t => {
    const { root, made, passed, refused, confirmed } = await reviewing(t), { library, first, pin } = withLibrary(root)
    await passed(setup(root), pin(first))
    const next = pin(git(root, 'rev-parse', 'main')), kept = snapshot(library, { git: true })
    const both = async names => {
      assert.equal(git(made, 'status', '--porcelain', '--ignored'), '', '状態に出るなら、試験になっていない')
      const reason = new RegExp(`^Preserving[^]*${JSON.stringify(names)}`)
      await refused(reason, setup(root), next)
      await refused(reason, clear(root), await confirmed())
    }
    write(made, 'lib/note.txt', mine)
    await both(['lib/note.txt'])
    assert.equal(readText(made, 'lib/note.txt'), mine)
    // 手元の複製へのリンク。Windows のほかでは、git が自分で断る。
    remove(made, 'lib')
    linkDirectory(made, 'lib', library)
    if (windows) await both(['lib'])
    else for (const args of [setup(root), clear(root)]) await refused(/^(?:Preserving|Cannot verify)/, args, { ...next, ...await confirmed() })
    assertUnchanged(kept, snapshot(library, { git: true }), '手元の複製が変わった')
  })

  test('取り出したサブモジュールの中の、利用者のコミットを消さない。PR が触れない更新はできる', async t => {
    const { root, made, passed, refused, confirmed } = await reviewing(t), { first, pin } = withLibrary(root)
    await passed(setup(root), pin(first))
    git(made, '-c', 'protocol.file.allow=always', 'submodule', '--quiet', 'update', '--init')
    const inside = join(made, 'lib'), theirs = commit(inside, '利用者のコミット')
    const intact = () => assert.ok(has(root, `.git/worktrees/${basename(made)}/modules/lib/objects/${theirs.slice(0, 2)}/${theirs.slice(2)}`), '利用者のコミットが消えた')
    // 指す先と違うコミットの上。
    await refused(/^Preserving/, setup(root), pin(first, { 'a.txt': '1\n' }))
    // 指す先に戻してあれば、サブモジュールに触れない更新は通る。
    git(inside, 'branch', 'theirs')
    git(inside, 'checkout', '-q', '--detach', first)
    assert.equal(await passed(setup(root), pin(first, { 'a.txt': '2\n' })), made)
    assert.deepEqual([readText(made, 'a.txt'), readText(inside, 'code.txt')], ['2\n', '1\n'])
    const moved = pin(git(root, 'rev-parse', 'main'))
    await refused(/^取り出してあるサブモジュールを PR が変える/, setup(root), moved)
    for (const prepare of [() => {}, () => mark(made)]) {
      prepare()
      await refused(/\/modules"[^]*消さずに残した/, clear(root), await confirmed())
    }
    await refused(/\/modules"[^]*消さずに残した/, setup(root), moved)
    assert.equal(readText(inside, 'code.txt'), '1\n')
    // フォルダを手で消した後も、登録の中のリポジトリは、利用者が外すまで残す。
    remove(dirname(made), basename(made))
    await refused(/\/modules"[^]*消さずに残した/, setup(root), moved)
    intact()
    git(root, 'worktree', 'remove', made)
    assert.equal(await passed(setup(root), moved), made)
  })

  test('更新の間に置かれたファイルは、更新が成功しても失敗しても消さない', async t => {
    const review = await reviewing(t, { files: { ...filtered, 'gone.txt': 'x\n', 'kept.txt': 'x\n' } }), { root, made, registered, passed, refused } = review
    await passed(setup(root))
    // フィルターを、更新の間に手を動かす利用者の代わりにする。
    filtering(root, `${byUser('note.txt')}; ${byUser('.env')}; cat`)
    await passed(setup(root), { REVIEW_HEAD: advance(root, { 'data.bin': '2\n', '.gitignore': '/.agent/.local/\n.env\n' }) })
    for (const name of ['note.txt', '.env']) assert.equal(readText(made, name), mine)
    const older = { REVIEW_HEAD: git(root, 'rev-parse', topic) }, next = { REVIEW_HEAD: advance(root, { 'data.bin': '3\n', 'gone.txt': null }) }
    await refused(/^Preserving/, setup(root), next)
    for (const name of ['note.txt', '.env']) remove(made, name)
    // 追跡しているファイルの書き換えと、PR が消したファイルの作り直し。
    for (const [i, [end, name]] of [['false', 'kept.txt'], ['cat', 'gone.txt']].entries()) {
      filtering(root, 'cat')
      git(root, 'branch', '-f', topic, older.REVIEW_HEAD)
      assert.equal(await passed(setup(root), older), made)
      git(root, 'branch', '-f', topic, next.REVIEW_HEAD)
      filtering(root, `${byUser(name)}; ${end}`)
      await refused(new RegExp(`${JSON.stringify(name)}[^]*消さずに隣へ移した`), setup(root), next)
      const aside = `${made}.${i + 1}`
      assert.equal(readText(aside, name), mine)
    }
    filtering(root, 'cat')
    assert.equal(await passed(setup(root), next), made)
    assert.equal(registered(), 3, '移した先の登録が無い')
    for (const [i, name] of ['kept.txt', 'gone.txt'].entries()) assert.ok(git(`${made}.${i + 1}`, 'status', '--porcelain').includes(name), '作り直した後に、移した先の変更を git で見られない')
    // 移したものは、一覧で知らせる。
    assert.match((await review.call(['list', root])).stderr, /前に、消さずに移した作業ツリー[^]*\.1\n[^]*\.2\n/)
  })

  test('途中の状態の印だけでは消さない。PR の版と違うものと、登録の中のコミットがあれば、隣へ移す', async t => {
    const review = await reviewing(t, { files: { 'kept.txt': 'x\n' } }), { root, folder, made, registered, passed, refused, confirmed } = review
    // 使い捨ての索引を使うので、利用者の索引が変わらないことも見る。
    write(root, 'staged.txt', mine)
    git(root, 'add', 'staged.txt')
    await passed(setup(root))
    // 印だけなら、残すものは無い。読めない版が並んでいても、ほかの版と同じだと確かめられればよい。
    for (const versions of [[], ['0'.repeat(40)]]) {
      mark(made, versions)
      assert.equal(await passed(setup(root)), made)
      assert.deepEqual([readdirSync(join(folder, area)).length, registered()], [2, 1])
    }
    // 書き換えたもの、置いたもの、中で作った別のリポジトリ。
    const theirs = ['kept.txt', 'note.txt', 'clone/.git/note.txt']
    for (const path of theirs) write(made, path, mine)
    mark(made)
    await refused(/"kept\.txt"[^]*消さずに残した/, clear(root), await confirmed())
    const first = await movedAside(review, [setup(root)], ['kept.txt', 'note.txt', 'clone'])
    for (const path of theirs) assert.equal(readText(first, path), mine)
    write(made, 'clone/.git/note.txt', mine)
    mark(made)
    assert.equal(readText(await movedAside(review, [setup(root)], ['clone'], 2), 'clone/.git/note.txt'), mine)
    // ファイルは PR の版と同じで、コミットか、git add したものだけがある。
    for (const [n, name, act, seen] of [[3, 'HEAD', () => git(made, 'commit', '-q', '--allow-empty', '-m', mine.trim()), at => git(at, 'log', '-1', '--format=%s')],
      [4, 'index', () => { write(made, 'kept.txt', mine); git(made, 'add', 'kept.txt'); write(made, 'kept.txt', 'x\n') }, at => git(at, 'show', ':kept.txt')]]) {
      act()
      mark(made)
      assert.equal(seen(await movedAside(review, [setup(root)], [`.git/worktrees/${registeredAs(root, made)}/${name}`], n)), mine.trim())
    }
    // フォルダを手で消しても、登録の中のコミットは、利用者が外すまで残す。
    git(made, 'commit', '-q', '--allow-empty', '-m', mine.trim())
    remove(dirname(made), basename(made))
    await refused(/\/HEAD"[^]*消さずに残した/, setup(root))
    // 記録も手で消したら、登録の中を確かめられない。
    remove(dirname(made), `${basename(made)}.json`)
    await refused(/^記録の無い登録が残っている/, setup(root))
    git(root, 'worktree', 'remove', made)
    assert.equal(await passed(setup(root)), made)
    // 登録の無い .git があるものは、移さずに残す。
    write(made, 'note.txt', mine)
    mark(made)
    remove(root, `.git/worktrees/${registeredAs(root, made)}`)
    await refused(/"note\.txt"[^]*消さずに残した/, setup(root))
    remove(made, '.git')
    const last = await movedAside(review, [setup(root)], ['note.txt'], 5)
    assert.equal(readText(last, 'note.txt'), mine)
    assert.equal(git(root, 'diff', '--cached', '--name-only'), 'staged.txt', '利用者の索引が変わった')
  })

  test('読めないフォルダがあれば、確かめられないものとして残す', { skip: superuser || windows && 'Windows では、権限だけでは読めなくならない' }, async t => {
    const review = await reviewing(t), { root, made, passed, refused, confirmed } = review
    await passed(setup(root))
    write(made, 'closed/note.txt', mine)
    chmodSync(join(made, 'closed'), 0)
    mark(made)
    await refused(/"closed"[^]*消さずに残した/, clear(root), await confirmed())
    const aside = await movedAside(review, [setup(root)], ['closed'])
    chmodSync(join(aside, 'closed'), 0o755)
    assert.equal(readText(aside, 'closed/note.txt'), mine)
  })

  test('取り出しが途中で止められて、書きかけになったファイルだけなら、利用者のものとして残さない', async t => {
    const review = await reviewing(t, { files: { '.gitattributes': '*.crlf text eol=crlf\n', 'long.txt': '1\n2\n3\n', 'long.crlf': '1\n2\n3\n' } }), { root, made, passed, refused, confirmed } = review
    await passed(setup(root))
    // PR の版の先頭と同じで、それより短い。改行などを変えた後の中身と見比べる。
    write(made, 'long.txt', '1\n2')
    write(made, 'long.crlf', '1\r\n2')
    mark(made)
    assert.equal(await passed(setup(root)), made)
    assert.deepEqual(readdirSync(dirname(made)).sort(), [basename(made), `${basename(made)}.json`])
    assert.equal(readText(made, 'long.crlf'), '1\r\n2\r\n3\r\n')
    // 先頭が違えば、短くても利用者のもの。1 つでもあれば、書きかけのものも消さない。
    for (const [n, text] of ['1\n9', '1\n2\n3\n4'].entries()) {
      write(made, 'long.txt', text)
      write(made, 'long.crlf', '1\r\n2')
      mark(made)
      const aside = await movedAside(review, [setup(root)], ['long.txt'], n + 1)
      assert.deepEqual([readText(aside, 'long.txt'), readText(aside, 'long.crlf')], [text, '1\r\n2'])
    }
    // 途中の状態でなければ、短くしただけでも、利用者の変更。
    write(made, 'long.txt', '1\n2')
    await refused(/^Preserving[^]*"long\.txt"/, clear(root), await confirmed())
    assert.equal(readText(made, 'long.txt'), '1\n2')
  })

  // 目印のファイルができるまで終わらないフィルター。作業ツリーの外で待つ。中で待つと、Windows では、sleep を起こすたびに、作業ツリーの
  // フォルダが一瞬「使われている」ことになる（使われているときの動作は、別の試験で見る）。
  const waiting = finish => `cd /; i=0; while [ ! -e '${finish}' ] && [ $i -lt 600 ]; do sleep 0.1; i=$((i+1)); done; cat`

  test('途中で止められた後に、利用者が置いたものと変えたものを消さない', async t => {
    const review = await reviewing(t, { files: { ...filtered, 'kept.txt': 'x\n' } }), { root, folder, home, base, made, passed } = review
    await passed(setup(root))
    const next = { REVIEW_HEAD: advance(root, { 'data.bin': '2\n' }) }, finish = slashed(join(home, 'finish'))
    filtering(root, `echo x > '${slashed(join(home, 'seen'))}'; ${waiting(finish)}`)
    const inherited = Object.fromEntries(Object.entries(process.env).filter(([key]) => !/^(?:GIT_|NODE_)/i.test(key)))
    const child = spawn(process.execPath, [join(plugin, tool), ...setup(root)], { cwd: home, env: { ...inherited, ...base, ...next }, stdio: 'ignore', windowsHide: true }), closed = once(child, 'close')
    for (let i = 0; i < 600 && !has(home, 'seen') && child.exitCode === null; i++) await sleep(50)
    assert.ok(has(home, 'seen'), '検体の確かめ: 取り出しの途中まで進んでいる')
    child.kill('SIGKILL')
    await closed
    write(home, 'finish', '')
    // Windows のほかでは、孫の git が続きを終える。
    for (let i = 0; i < 100 && !windows && has(root, `.git/worktrees/${basename(made)}/index.lock`); i++) await sleep(50)
    remove(folder, `${area}/.review-lock`)
    write(made, 'note.txt', mine)
    write(made, 'kept.txt', mine)
    filtering(root, 'cat')
    const aside = await movedAside(review, [setup(root), next], ['kept.txt', 'note.txt'])
    assert.deepEqual(['kept.txt', 'note.txt', 'data.bin'].map(path => readText(path === 'data.bin' ? made : aside, path)), [mine, mine, '2\n'])
  })

  test('git の状態に出ない変更があるときも、更新と整理を始めずに残す', async t => {
    const { root, made, passed, refused, confirmed } = await reviewing(t, { files: { 'kept.txt': 'x\n' } })
    await passed(setup(root))
    const next = { REVIEW_HEAD: advance(root, { 'a.txt': '1\n' }) }
    const flagged = flag => [() => { git(made, 'update-index', `--${flag}`, 'kept.txt'); write(made, 'kept.txt', mine) }, 'kept.txt', () => { git(made, 'update-index', `--no-${flag}`, 'kept.txt'); write(made, 'kept.txt', 'x\n') }]
    for (const [act, name, undo] of [flagged('assume-unchanged'), flagged('skip-worktree'), [() => write(made, 'n/.git/note.txt', mine), 'n', () => remove(made, 'n')]]) {
      act()
      assert.equal(git(made, 'status', '--porcelain', '--ignored'), '', '状態に出るなら、試験になっていない')
      const reason = new RegExp(`^Preserving[^]*${JSON.stringify(name).replace('.', '\\.')}`)
      await refused(reason, setup(root), next)
      await refused(reason, clear(root), await confirmed())
      assert.equal(readText(made, name === 'n' ? 'n/.git/note.txt' : name), mine)
      undo()
    }
    assert.equal(await passed(setup(root), next), made)
  })

  test('確かめてから更新や削除をするまでの間に、利用者が変えたものと足したものを、上書きも削除もしない', async t => {
    const { root, made, passed, refused, confirmed } = await reviewing(t, { files: { 'kept.txt': 'x\n' } })
    await passed(setup(root))
    // 最後の確かめの直後に書き換える。
    const start = 'save(record, existing ? [existing.head] : [])', change = `${start}\n      process.getBuiltinModule('node:fs').writeFileSync(join(path, 'kept.txt'), 'MINE\\n')`
    await refused(/"kept\.txt"[^]*消さずに隣へ移した/, setup(root), { REVIEW_HEAD: advance(root, { 'kept.txt': '2\n' }) }, altered(t, [tool, start, change]))
    assert.equal(readText(`${made}.1`, 'kept.txt'), mine)
    await passed(setup(root), { REVIEW_HEAD: git(root, 'rev-parse', topic) })
    const last = '      await retire(item)\n', late = altered(t, [tool, last, `      process.getBuiltinModule('node:fs').writeFileSync(join(item.path, 'kept.txt'), 'MINE\\n')\n${last}`])
    await refused(/"kept\.txt"[^]*消さずに残した/, clear(root), await confirmed(), late)
    assert.equal(readText(made, 'kept.txt'), mine)
    // 消す部品だけを、直に使う。
    const { survey, erase, strangers } = await load('scripts/worktree/tree-contents.mjs')
    // 番号を調べられないものどうしを、綴りだけが違う同じファイルとみなさない。
    assert.deepEqual(strangers({ root: temporary(t, 'v100-none-'), files: new Map([['A.txt', { isFile: () => true, isSymbolicLink: () => false }]]) }, new Map([['a.txt', '100644']])), ['A.txt'])
    const beyond = outside(t), files = { '.git': 'gitdir: x\n', 'a.txt': '1\n', 'd/b.txt': '2\n', 'd/e/c.txt': '3\n' }
    for (const [path, act, rest] of [
      ['何もしない', () => {}, []],
      ['足す', at => write(at, 'd/note.txt', mine), ['.git', 'd', 'd/note.txt']],
      ['同じ大きさで書き換える', at => write(at, 'd/b.txt', '9\n'), ['.git', 'd', 'd/b.txt']],
      ['同じ大きさと時刻で書き換える', at => { write(at, 'd/b.txt', '9\n'); utimesSync(join(at, 'd/b.txt'), 1e9, 1e9) }, ['.git', 'd', 'd/b.txt']],
      ['外を指すリンクに替える', at => { remove(at, 'd'); linkDirectory(at, 'd', beyond.root) }, ['.git', 'd']]
    ]) {
      const at = temporary(t, 'v100-erase-')
      for (const [name, text] of Object.entries(files)) { write(at, name, text); utimesSync(join(at, name), 1e9, 1e9) }
      const found = survey(at)
      await sleep(50)
      act(at)
      await erase(found)
      assert.deepEqual(has(dirname(at), basename(at)) ? [...snapshot(at, { git: true }).keys()].sort() : [], rest, path)
      assertUntouched(beyond, path)
    }
  })

  test('時刻だけが変わったファイル、綴りの大文字と小文字だけが変わるファイル、追跡しているリンク、core.ignoreStat の設定があっても、更新と整理ができる', async t => {
    const { root, made, passed, confirmed } = await reviewing(t, { files: { 'Code/a.txt': '1\n', 'Code/b.txt': '1\n' } })
    // 取り出したファイルの全てに、assume-unchanged の印を付ける設定。
    const flagging = pairs(['core.ignoreStat', 'true'])
    await passed(setup(root), flagging)
    utimesSync(join(made, 'Code/a.txt'), 1e9, 1e9)
    // 一部のファイルだけ、フォルダの綴りを変える。作業ツリーを通さずに積む。
    git(root, 'checkout', '-q', topic)
    write(root, 'next.txt', '2\n')
    write(root, 'target.txt', 'Code/b.txt')
    git(root, 'update-index', '--add', '--cacheinfo', `120000,${git(root, 'hash-object', '-w', 'target.txt')},link`)
    git(root, 'update-index', '--force-remove', 'Code/a.txt')
    git(root, '-c', 'core.ignorecase=false', 'update-index', '--add', '--cacheinfo', `100644,${git(root, 'hash-object', '-w', 'next.txt')},code/a.txt`)
    git(root, 'commit', '-q', '-m', '綴りを変える')
    const next = { REVIEW_HEAD: git(root, 'rev-parse', 'HEAD'), ...flagging }
    git(root, 'checkout', '-q', '-f', 'main')
    for (let i = 0; i < 2; i++) assert.equal(await passed(setup(root), next), made)
    assert.deepEqual([readText(made, 'code/a.txt'), git(made, 'status', '--porcelain')], ['2\n', ''])
    if (!windows) assert.ok(lstatSync(join(made, 'link')).isSymbolicLink())
    assert.equal(await passed(clear(root), { ...flagging, ...await confirmed() }), `Removed: ${topic}`)
  })

  test('Windows で、作業ツリーのルートが使われていても作り直せる。中から動かしても整理できる', { skip: !windows && 'Windows だけの動作' }, async t => {
    const { root, made, registered, passed, refused, confirmed } = await reviewing(t, { files: filtered })
    await passed(setup(root))
    const next = { REVIEW_HEAD: advance(root, { 'data.bin': '2\n' }) }
    filtering(root, 'false')
    const free = await occupied(made)
    try {
      await refused(/前の作業ツリーも片付けた/, setup(root), next)
      assert.deepEqual(readdirSync(made), [])
      filtering(root, 'cat')
      assert.equal(await passed(setup(root), next), made)
      await refused(remains, clear(root), await confirmed())
    } finally { await free() }
    await passed(setup(root), next)
    assert.equal(await passed(clear(root), await confirmed(), { cwd: made }), `Removed: ${topic}`)
    assert.deepEqual([has(dirname(made), basename(made)), registered()], [false, 0])
  })

  test('Windows で、作業ツリーのパスが git の上限を超えるなら、始める前に理由を伝える', { skip: !windows && 'Windows だけの上限' }, async t => {
    const { root, folder, made, metadata, passed, refused } = await reviewing(t)
    // 上限ちょうどと、1 バイト多いものになる作業 ID。
    const sized = bytes => {
      const spare = bytes - Buffer.byteLength(made.replace(basename(folder), '20261214_02_'))
      assert.ok(spare > 0 && spare < 200, `試験の置き場の長さ: ${spare}`)
      const id = `20261214_02_${'あ'.repeat(Math.floor(spare / 3))}${'a'.repeat(spare % 3)}`
      write(dirname(folder), `${id}/progress.md`, metadata)
      return { REVIEW_TASK_ID: id }
    }
    await refused(/^作業ツリーのパスが長すぎて[^]*216 バイト。上限は 215/, setup(root), sized(216))
    assert.equal(Buffer.byteLength(await passed(setup(root), sized(215))), 215)
  })

  test('取得の間に作業ツリーへファイルが置かれたら、更新を始めずに残す', async t => {
    const { root, home, made, passed, refused } = await reviewing(t)
    await passed(setup(root))
    const next = advance(root, { 'a.txt': 'x\n' })
    const { url, given } = localSsh(home, root, `echo note > '${slashed(join(made, 'note.txt'))}'`)
    git(root, 'remote', 'set-url', 'origin', url)
    await refused(/^Preserving a worktree/, setup(root), { ...given, REVIEW_HEAD: next })
    assert.deepEqual([readText(made, 'note.txt'), has(made, 'a.txt')], ['note\n', false])
    assert.match(await passed(['list', root]), /^sample\/topic\t/)
  })

  test('取り出しの中でフックを入れようとするフィルター（git-lfs）があっても、作業ツリーに余計なものを作らず、更新も整理もできる', async t => {
    const { root, home, made, passed } = await reviewing(t, { files: filtered })
    // git-lfs は、core.hooksPath の場所に自分のフックを入れる。その端末の絶対パスと読めなければ、作業ツリーの中の相対パスとして扱う。
    write(home, 'lfs.mjs', String.raw`import { execFileSync } from 'node:child_process'
import { appendFileSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
const given = execFileSync('git', ['config', 'core.hooksPath'], { encoding: 'utf8' }).trim()
appendFileSync(process.argv[2], given + '\n')
const absolute = process.platform === 'win32' ? /^(?:[a-z]:[\\/]|[\\/]{2})/i : /^\//
const place = absolute.test(given) ? given : join(process.cwd(), given)
try { mkdirSync(place, { recursive: true }); writeFileSync(join(place, 'post-checkout'), '#!/bin/sh\n') } catch { /* 置けない場所なら、何もしない */ }
process.stdout.write(readFileSync(0))
`)
    git(root, 'config', 'filter.big.smudge', [process.execPath, join(home, 'lfs.mjs'), join(home, 'seen')].map(path => `'${slashed(path)}'`).join(' '))
    await passed(setup(root))
    assert.equal(git(made, 'status', '--porcelain', '--ignored'), '')
    await passed(setup(root))
    // 書きかけかを見分けるときも、フィルターを通す。
    write(made, 'data.bin', '')
    mark(made)
    await passed(setup(root))
    assert.ok(!has(dirname(made), `${basename(made)}.1`), '書きかけと見分けられない')
    for (const place of readText(home, 'seen').trim().split('\n')) assert.ok(lstatSync(dirname(place)).isFile(), '何かを置ける場所を渡した')
    assert.equal(await passed(clear(root), { REVIEW_LIST_SHA: sha256(await passed(['list', root])) }), `Removed: ${topic}`)
  })

  test('サブモジュールがあり、再帰の設定（submodule.recurse）を使う案件でも、作成・更新・整理ができる', async t => {
    const { root, made, passed } = await reviewing(t)
    // 作業ツリーを作った後で、PR がサブモジュールを足す。
    await passed(setup(root))
    const library = join(dirname(root), 'library')
    mkdirSync(library)
    initialize(library)
    commit(library)
    git(root, 'checkout', '-q', topic)
    git(root, '-c', 'protocol.file.allow=always', 'submodule', '--quiet', 'add', slashed(library), 'lib')
    git(root, 'commit', '-q', '-m', 'サブモジュールを足す')
    const next = { REVIEW_HEAD: git(root, 'rev-parse', 'HEAD') }
    git(root, 'checkout', '-q', 'main')
    git(root, 'config', 'submodule.recurse', 'true')
    assert.equal(await passed(setup(root), next), made)
    // 中身は取り出さない。
    assert.deepEqual(readdirSync(join(made, 'lib')), [])
    assert.equal(await passed(clear(root), { REVIEW_LIST_SHA: sha256(await passed(['list', root])) }), `Removed: ${topic}`)
    // サブモジュールのある head で、作り直しと更新。
    for (let i = 0; i < 2; i++) await passed(setup(root), next)
  })

  test('git が時間内に終わらなければ、時間切れと伝え、作りかけを片付けて止まる', async t => {
    const { root, home, made, registered, passed, refused } = await reviewing(t, { files: filtered })
    // フィルターは、止めた git の孫として、しばらく動き続ける。
    git(root, 'config', 'filter.big.smudge', waiting(slashed(join(home, 'finish'))))
    await refused(/^時間切れ: git reset が /, setup(root), {}, altered(t, [tool, '10 * 60 * 1000', '8 * 1000']))
    assert.equal(registered(), 0)
    assert.equal(await passed(['list', root]), '')
    write(home, 'finish', '')
    assert.equal(await passed(setup(root)), made)
    assert.equal(readText(made, 'data.bin'), 'x\n')
  })

  test('Windows で、時間切れの後に作業ツリーが使われていて空のフォルダが残っても、一覧も作り直しも整理もできる', { skip: !windows && 'Windows だけの動作' }, async t => {
    const { root, home, made, registered, call, passed, refused, confirmed } = await reviewing(t, { files: filtered }), finish = slashed(join(home, 'finish'))
    // git-lfs のように、作業ツリーを作業ディレクトリにしたまま、git が止まった後も動き続けるプログラム。目印ができるか、1 分たつと終わる。
    git(root, 'config', 'filter.big.smudge', `'${slashed(process.execPath)}' -e 'const { existsSync } = require("fs"); setTimeout(process.exit, 60000); setInterval(() => { if (existsSync(process.argv[1])) process.exit() }, 50)' '${finish}'`)
    try {
      await refused(/^時間切れ: git reset が /, setup(root), {}, altered(t, [tool, '10 * 60 * 1000', '5 * 1000']))
      assert.deepEqual([readdirSync(made), registered()], [[], 1], '検体の確かめ: 空のフォルダと登録が残っている')
      assert.equal((await passed(['list', root])).split('\t')[2], made)
      await refused(remains, clear(root), await confirmed())
      git(root, 'config', 'filter.big.smudge', 'cat')
      assert.equal(await passed(setup(root)), made)
      assert.deepEqual([readText(made, 'data.bin'), git(made, 'status', '--porcelain', '--ignored')], ['x\n', ''])
    } finally {
      write(home, 'finish', '')
      await sleep(500) // 目印に気付いて終わるのを待つ。待たないと、落ちたときに、動き続けるものが残る
    }
    for (let i = 0; i < 100 && has(dirname(made), basename(made)); i++) { await sleep(100); await call(clear(root), await confirmed()) }
    assert.deepEqual([readdirSync(dirname(made)), registered()], [[], 0])
  })

  test('Windows で、対象のリポジトリに置かれた git.exe を動かさない', { skip: !windows && 'Windows だけの動作' }, async t => {
    const { root, folder, passed } = await reviewing(t)
    // where.exe は、git としての問い合わせに、必ず失敗する。変数は、この試験を起こしたホストが付けていると、わなが働かない。
    for (const place of [root, folder]) copyFileSync(join(process.env.SystemRoot, 'System32/where.exe'), join(place, 'git.exe'))
    const env = { NoDefaultCurrentDirectoryInExePath: undefined }
    for (const cwd of [root, folder]) assert.equal(await passed(['list', root], env, { cwd }), '')
    await passed(setup(root), env, { cwd: root })
  })
})
