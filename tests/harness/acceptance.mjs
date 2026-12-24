// Acceptance tests 01 to 07 of docs/project-harness-design-bridge-integration.md, chapter 6, and the part of 08 that
// needs no Python. 04, 05, 06 and 08 go on in acceptance-capture.mjs, and 09 is tests/extra/switch-hosts.mjs.
// Run: node tests/harness/acceptance.mjs <absolute path of bash> [ID ...]
// What is expected here comes from the instruction, never from the output of the plugin. The quoted Japanese texts
// are its operations and passing conditions. Only the entries that the skills and both hosts name are called.
import assert from 'node:assert/strict'
import { existsSync, linkSync, mkdirSync, readFileSync, readdirSync, renameSync, rmSync, symlinkSync, unlinkSync, writeFileSync } from 'node:fs'
import { isAbsolute, join } from 'node:path'
import { repo } from '../wave0/sandbox.mjs'
import { digest, workspace } from './fixtures.mjs'
import { S1, S2, S3, accountHome, changed, disk, doc, entrances, forward, hosts, html, paths, plugin, png, reasons, refs, report, says, snapshot, words } from './acceptance-tools.mjs'

const [bash, ...wanted] = process.argv.slice(2)
assert.ok(bash && isAbsolute(bash), 'Give the absolute path of bash')
const win = process.platform === 'win32'
let space, open
const both = ['--host', 'both'], writes = { writes: true }
const main = 'specs/login-screen.md'
const screens = (...ids) => ids.flatMap(id => ['--screen', id + '=' + main])
const css = 'mocks/css/site.css'

// --- Documents that a skill would write --------------------------------------------------------------------------
const specification = (title, { status, sources = [] } = {}) => ['---', 'title: ' + title,
  ...(sources.length ? ['sources:', ...sources.map(path => '  - ' + path)] : ['sources: []']), ...(status ? ['status: ' + status] : []),
  'updated: 2026-12-25', '---', '', '# ' + title, '', '## 概要', '', '会員がログインし、忘れたパスワードを再設定する。', ''].join('\n')
// The document of a screen, from the template of the plugin.
const drafted = (id, spec = 'login-screen.md') => readFileSync(join(plugin, 'references/templates/screen.md'), 'utf8')
  .replaceAll('{主仕様のファイル名}', spec).replace(/\{[^{}]*\}/g, id)
const page = (id, text = '') => `<!doctype html><html lang="ja"><meta charset="utf-8"><title>${id}</title><h1>${id}</h1>${text}\n`
const picture = text => Buffer.concat([Buffer.from([0x89, 0x50, 0x4e, 0x47, 13, 10, 26, 10]), Buffer.from(text)])
// A skill writes a new document, and never over one that is there.
const draft = (project, path, body) => { if (!project.exists(path)) project.write(path, body) }
const append = (project, path, text = '\n追記\n') => ({ [path]: Buffer.concat([project.read(path), Buffer.from(text)]) })

// --- Projects ------------------------------------------------------------------------------------------------------
// Does the work, commits it and does it once more. 「再実行は差分ゼロ」
function twice(project, work) {
  work()
  project.commit('first time')
  const before = project.snapshot()
  work()
  assert.deepEqual(changed(before, project.snapshot()), [], 'the second time changed something')
  assert.equal(project.git('status', '--porcelain'), '')
}
// The line that capture.py leaves for a screen (mock-capture, procedures.md, chapters 4 and 8), and its record. The
// real one takes part in acceptance-capture.mjs.
function captured(project, id, resources = [], ...more) {
  const line = JSON.stringify({ time: '2026-12-25T00:00:00Z', screen: id, result: 'written', mockSha256: project.sha(html(id)),
    pngSha256: project.sha(png(id)), existingSha256: null, replaced: false, inputs: 'current',
    resources: resources.map(path => ({ path, sha256: project.sha(path) })) })
  project.write(`.agent/.local/work/${project.task}/capture-log.jsonl`, line + '\n')
  return project.apply('record', '--screen', id, '--capture', '--task', project.task, '--entry', digest(line), ...more)
}
// The sample with everything: three screens of one specification, recorded and committed, and the baseline at HEAD.
// S001_login has an image that was made with a stylesheet, S002_reset has none, and S003_menu has no mock yet.
function settled(folder) {
  const project = open(space.project('both', { folder }))
  project.write(css, 'p { color: #1f2937 }\n')
  project.write(html(S1), project.text(html(S1)).replace('</head>', '<link rel="stylesheet" href="css/site.css">\n</head>'))
  project.write(doc(S3), drafted(S3))
  project.apply('register', ...screens(S1, S2, S3))
  for (const id of [S1, S2]) project.record(id, '--link')
  captured(project, S1, [css])
  const head = project.commit('screens')
  project.write(paths.state, project.text(paths.state).replace(project.state().last_synced_commit, head))
  project.commit('synchronised')
  assert.equal(project.harness(['check', ...both]).drift, 0)
  return project
}
const version = (project, action, id, revision, args = [], options) =>
  project.design([action, '--task', project.task, '--screen', id, '--revision', String(revision), ...args], options)
// Shows a revision, saves what was shown, and returns the answer.
function save(project, id, revision, options) {
  const { sha256, progressSha256 } = version(project, 'snapshot', id, revision, [], options)
  return version(project, 'snapshot', id, revision, ['--apply', '--expect', sha256, '--expect-progress', progressSha256], { ...options, ...writes })
}
const compared = (project, id, revision) => {
  const { spec, mock } = version(project, 'status', id, revision).files
  return [spec.state, mock.state]
}
// Puts a link in the place of a folder, whose files lie outside the project now. Nothing there may change.
function linked(project, folder, use) {
  const away = join(space.home, 'outside')
  renameSync(project.full(folder), away)
  symlinkSync(away, project.full(folder), win ? 'junction' : 'dir')
  const before = snapshot(away)
  try {
    use()
    assert.deepEqual(changed(before, snapshot(away)), [], 'something was written through the link at ' + folder)
  } finally {
    unlinkSync(project.full(folder))
    renameSync(away, project.full(folder))
  }
}

const scenarios = [
  ['01', 'a harness of version 2.0 without screens stays as it was', condition => {
    const project = open(space.project('harness-only', { folder: '検証 01' }))
    const first = project.state()
    const kept = answer => assert.deepEqual([answer.baseline, answer.threshold], [first.last_synced_commit, first.threshold_commits])
    condition('「検査」: reads the harness, for each host, and has nothing to say about screens', () => {
      assert.equal(first.harness_spec_version, '2.0')
      for (const host of ['both', ...hosts]) {
        const answer = project.harness(['check', '--host', host])
        kept(answer)
        assert.deepEqual([answer.drift, answer.files, answer.screens], [0, [], undefined])
      }
      for (const args of [[], ['--full']]) {
        const { ok, errors, screens, notes } = project.check(...args)
        assert.deepEqual({ ok, errors, screens, notes }, { ok: true, errors: [], screens: [], notes: [] })
      }
      assert.deepEqual(project.screens(['candidates']).screens, [])
      assert.match(project.validate(), /全項目合格/)
      for (const host of hosts) assert.equal(project.notice(host), '')
    })
    condition('「更新」: a change of the product moves the baseline and its date, and nothing else of the state', () => {
      project.write('src/summary.js', project.text('src/summary.js') + '// 合計\n')
      const head = project.commit('product')
      const { product, design } = project.harness(['changes'])
      assert.deepEqual([product.map(item => item.path), design, project.harness(['check', ...both]).drift], [['src/summary.js'], [], 1])
      // What harness-update writes: a document, then the baseline that was reflected.
      project.write(refs + 'glossary.md', project.text(refs + 'glossary.md') + '\n合計　倉庫ごとの在庫の和\n')
      project.write(paths.state, JSON.stringify({ ...first, last_synced_commit: head, last_synced_at: '2026-12-26T00:00:00.000Z' }, null, 2) + '\n')
      const after = project.harness(['check', ...both])
      assert.deepEqual([after.baseline, after.drift, after.threshold], [head, 0, first.threshold_commits])
      assert.match(project.validate(), /全項目合格/)
      project.write(paths.state, JSON.stringify(first, null, 2) + '\n')
    })
    condition('「初期化の再実行」: nothing changes, 「基準・閾値を保持」', () => {
      for (const args of [[], ['--apply']]) {
        const answer = project.harness(['init', ...both, ...args])
        kept(answer)
        assert.deepEqual(answer.files, [])
      }
      project.harness(['init', ...both, '--apply', '--threshold', '99'], { status: 1, says: /threshold|閾値/ })
      assert.deepEqual(project.state(), first)
    })
    condition('「台帳・雛形・撮影環境を作らず」', () => {
      for (const path of ['.agent/references/design', 'mocks', 'specs', '.agent/.local']) assert.ok(!project.exists(path), path + ' was made')
      assert.ok(!existsSync(join(space.home, '.agent')), 'something was made in the home folder')
    })
    condition('「未知の版は停止」: no command goes on, and the reason names the version and where the recovery is described', () => {
      const drawn = open(space.project('both', { folder: '検証 01 画面' }))
      const { plan } = drawn.screens(['register', ...screens(S1)])
      for (const found of ['1.2', '2.2', '3.0']) {
        const stops = { status: 1, says: [new RegExp(found.replace('.', '\\.')), /sync-spec\.md/] }
        const other = project => ({ [paths.state]: project.text(paths.state).replace('"2.0"', JSON.stringify(found)) })
        project.altered(other(project), () => { for (const args of [['check', ...both], ['changes']]) project.harness(args, stops) })
        // Without the link in this file, init has something to write.
        project.altered({ ...other(project), 'AGENTS.md': '# 入口のない文書\n' }, () => project.harness(['init', ...both, '--apply'], stops))
        drawn.altered(other(drawn), () => {
          for (const more of [[], ['--apply', '--expect', plan]]) drawn.screens(['register', ...screens(S1), ...more], stops)
        })
      }
    })
  }],

  ['02', 'new screens, screens of existing code and existing documents, each done twice', condition => {
    // New definition: no code of the screens yet. The first commit is the product, as harness.mjs asks for one.
    const fresh = open(space.project('none', { folder: '検証 02 定義' }))
    const spec = specification('ログイン画面の仕様', { status: 'draft' })
    function define() {
      fresh.harness(['init', ...both, '--threshold', '30', '--apply'], writes)
      draft(fresh, paths.spec, spec)
      if (!fresh.text(refs + 'specs/README.md').includes('login-screen.md')) {
        fresh.write(refs + 'specs/README.md', '# 仕様\n\n- [ログイン](login-screen.md)\n')
      }
      for (const id of [S1, S2]) draft(fresh, doc(id), drafted(id))
      fresh.apply('register', ...screens(S1, S2), '--link')
    }
    const sound = project => {
      for (const host of hosts) assert.equal(project.harness(['check', '--host', host]).screens.ok, true)
    }
    condition('「新規定義」 twice: the design goes on without a mock, 「1仕様に複数画面を紐付けられ」', () => {
      twice(fresh, define)
      sound(fresh)
      // The example of chapter 3: nothing is recorded yet, and one specification has both screens.
      assert.deepEqual(fresh.registry(), { version: 1, screens: [S1, S2].map(id => ({ id, spec: main, mock: null, capture: null })) })
      assert.deepEqual([fresh.state().harness_spec_version, fresh.state().threshold_commits, fresh.state().last_synced_commit], ['2.1', 30, fresh.commits[0]])
      for (const id of [S1, S2]) {
        assert.ok(says(fresh.screen(id), words.noMock, html(id)), reasons(fresh.screen(id)))
        // 「未作成のパスにリンクを張らない」
        for (const path of [paths.index, doc(id)]) assert.ok(!fresh.text(path).includes(id + '.html)'), path)
      }
      assert.ok(fresh.text(paths.index).includes(words.noMock) && fresh.text(paths.index).includes(words.noImage))
    })
    condition('the mocks and an image, twice: recorded with the documents as they are after the links', () => {
      fresh.write(paths.spec, fresh.text(paths.spec).replace('status: draft', 'status: agreed'))
      twice(fresh, () => {
        for (const id of [S1, S2]) {
          const { inputs } = fresh.screen(id)
          draft(fresh, html(id), page(id))
          fresh.apply('record', '--screen', id, '--mock', '--inputs', inputs, '--link')
        }
        draft(fresh, png(S1), picture(S1))
        fresh.apply('record', '--screen', S1, '--capture', '--reviewed', '--link')
      })
      sound(fresh)
      for (const { id, mock } of fresh.registry().screens) {
        // The five digests that chapter 3 names. Whatever else a record holds is the plugin's own affair.
        const { specSha256, screenSha256, tokensSha256, layoutSha256, htmlSha256 } = mock
        assert.deepEqual({ specSha256, screenSha256, tokensSha256, layoutSha256, htmlSha256 }, { specSha256: fresh.sha(paths.spec), screenSha256: fresh.sha(doc(id)), tokensSha256: null, layoutSha256: null, htmlSha256: fresh.sha(html(id)) })
      }
      const { htmlSha256, pngSha256, resources } = fresh.registry().screens[0].capture
      assert.deepEqual([htmlSha256, pngSha256], [fresh.sha(html(S1)), fresh.sha(png(S1))])
      // 「入力を確定できなければ未確認と表示する」: nobody knows which files an image used that a person compared.
      assert.equal(resources, null)
      assert.ok(says(fresh.screen(S1), words.unknown, png(S1)), reasons(fresh.screen(S1)))
      assert.equal(fresh.screen(S2).state, words.unchanged)
    })
    condition('「仕様・一覧から各実体に到達」, with the links of chapter 3', () => {
      const everything = [...[S1, S2].flatMap(id => [doc(id), html(id)]), png(S1)]
      for (const from of ['.agent/project.md', paths.index, paths.spec]) {
        const found = fresh.reached(from)
        assert.deepEqual(everything.filter(path => !found.has(path)), [], 'out of reach from ' + from)
      }
      assert.ok(fresh.reached('.agent/project.md').has(paths.index) && fresh.reached(paths.index).has(paths.spec))
      for (const [from, to] of [[paths.index, '../../../' + doc(S1)], [doc(S1), '../../' + html(S1)], [doc(S1), `../assets/${S1}.png`]]) {
        assert.ok(fresh.text(from).includes('](' + to + ')'), from + ' has no link to ' + to)
      }
    })
    condition('「モックだけで implemented に昇格しない」', () => {
      const text = fresh.text(paths.spec)
      assert.ok(text.startsWith(spec.replace('status: draft', 'status: agreed')), 'the text of the specification changed')
      // Whoever writes it with nothing but the mock as evidence is told so.
      const sources = 'sources:\n  - ' + html(S1) + '\n  - ' + doc(S1)
      fresh.altered({ [paths.spec]: text.replace('status: agreed', 'status: implemented').replace('sources: []', sources) }, () => {
        const { errors } = fresh.check()
        assert.ok(errors.some(item => item.paths.includes(paths.spec) && /implemented/.test(item.message)), JSON.stringify(errors))
        assert.equal(fresh.harness(['check', ...both], { status: 1 }).screens.ok, false)
      })
    })
    condition('「既存コードの解析」 twice: only the chosen screen is registered, also for a specification of a package', () => {
      const project = open(space.project('none', { folder: '検証 02 解析' }))
      twice(project, () => {
        project.harness(['init', ...both, '--apply'], writes)
        draft(project, refs + 'specs/web/top.md', specification('会員ページ', { sources: ['src/**'] }))
        draft(project, refs + 'specs/web/README.md', '# web\n\n- [会員ページ](top.md)\n')
        for (const id of ['S010_top', 'S011_news']) draft(project, doc(id), drafted(id, 'web/top.md'))
        project.screens(['candidates'])
        project.apply('register', '--screen', 'S010_top=specs/web/top.md')
      })
      sound(project)
      assert.deepEqual(project.registry().screens.map(item => item.id), ['S010_top'])
      assert.deepEqual(project.screens(['candidates']).screens.map(item => [item.id, item.registered]), [['S010_top', true], ['S011_news', false]])
      assert.ok(project.reached(refs + 'specs/web/top.md').has(doc('S010_top')))
      assert.match(project.validate(), /全項目合格/)
    })
    condition('「既存資料の登録」 twice: 「未照合」, the documents stay, and version 2.0 becomes 2.1 and nothing else', () => {
      const project = open(space.project('both', { folder: '検証 02 登録' }))
      const [state, before] = [project.text(paths.state), project.snapshot()]
      assert.deepEqual(project.screens(['candidates']).screens.map(({ id, registered, screen, html, png }) => ({ id, registered, screen, html, png })),
        [{ id: S1, registered: false, screen: doc(S1), html: html(S1), png: png(S1) }, { id: S2, registered: false, screen: doc(S2), html: html(S2), png: null }])
      twice(project, () => project.apply('register', ...screens(S1, S2)))
      sound(project)
      assert.equal(project.text(paths.state), state.replace('"2.0"', '"2.1"'))
      assert.deepEqual(changed(before, project.snapshot()).filter(path => /^(specs|mocks|src)\//.test(path)), [])
      assert.deepEqual(project.registry().screens.map(({ mock, capture }) => [mock, capture]), [[null, null], [null, null]])
      for (const [id, path] of [[S1, html(S1)], [S1, png(S1)], [S2, html(S2)]]) assert.ok(says(project.screen(id), words.unverified, path), reasons(project.screen(id)))
      assert.ok(says(project.screen(S2), words.noImage, png(S2)))
      assert.match(project.validate(), /全項目合格/)
    })
    condition('documents without a harness: they wait for one, and nothing is made up', () => {
      const project = open(space.project('design-only', { folder: '検証 02 設計だけ' }))
      project.screens(['register', ...screens(S1)], { status: 1, says: /ハーネス/ })
      project.harness(['init', ...both, '--apply'], writes)
      project.write(paths.spec, specification('ログイン画面の仕様', { status: 'agreed' }))
      project.write(refs + 'specs/README.md', '# 仕様\n\n- [ログイン](login-screen.md)\n')
      twice(project, () => project.apply('register', ...screens(S1)))
      sound(project)
      assert.ok(says(project.screen(S1), words.unverified, html(S1)))
    })
  }],

  ['03', 'the product and the screens are counted apart, by the check and by the notices of both hosts', condition => {
    const project = open(space.project('design-only', { folder: '検証 03' }))
    project.harness(['init', ...both, '--threshold', '1', '--apply'], writes)
    project.write(paths.spec, specification('ログイン画面の仕様', { status: 'agreed' }))
    project.write(refs + 'specs/README.md', '# 仕様\n\n- [ログイン](login-screen.md)\n')
    project.apply('register', ...screens(S1))
    project.commit('harness and registration')
    // 「両ホストの通知と明示検査が一致」: a notice speaks when the threshold is the count, and not when it is one more.
    function counted(drift, status = 0) {
      for (const host of hosts) {
        const answer = project.harness(['check', '--host', host], { status })
        assert.deepEqual([host, answer.drift, answer.stale], [host, drift, drift >= 1])
      }
      for (const threshold of new Set([Math.max(drift, 1), drift + 1])) {
        project.altered({ [paths.state]: project.text(paths.state).replace('"threshold_commits": 1', '"threshold_commits": ' + threshold) }, () => {
          const [said, other] = hosts.map(project.notice)
          assert.equal(said, other)
          assert.equal(said.includes('harness-update'), drift >= threshold, `threshold ${threshold}, count ${drift}: ${said || 'silent'}`)
        })
      }
    }
    let edits = 0
    const touch = (...files) => { for (const path of files) project.write(path, page(path, ++edits)) }
    let alone
    condition('「登録済み HTML だけ、製品コードと HTML の混在、管理外の同名ディレクトリ」: 0, 1 and 1', () => {
      counted(0)
      touch(html(S1))
      project.commit('the registered mock alone')
      counted(0)
      alone = project.harness(['changes'])
      touch(html(S1), 'src/top.js')
      project.commit('the product and the mock')
      counted(1)
      touch('app/' + html(S1))
      project.commit('the same name in another folder')
      counted(2)
    })
    condition('the list of changes that harness-update works through has no mock that the count leaves out', () => {
      // 「登録済みの設計書・HTML・PNG と管理する共通雛形のパスだけを、製品差分の分類、…drift 計算から除く」 (chapter 4, work 3)
      assert.deepEqual(alone.product, [], 'the count is 0')
    })
    condition('「未コミットの台帳変更で件数が変わらない」: registered, taken back, broken and gone, staged or not', () => {
      touch(doc(S2), html(S2))
      project.commit('a screen that nobody registered')
      counted(3)
      for (const change of [['register', ...screens(S2)], ['unregister', '--screen', S1]]) {
        project.apply(...change)
        counted(3)
        project.git('add', '-A')
        counted(3)
        project.git('reset', '-q', '--hard')
      }
      // 「台帳不正時に製品変更を隠さず、明示検査で原因を示す」
      project.altered({ [paths.registry]: '{' }, () => {
        counted(3, 1)
        project.harness(['check', ...both], { status: 1, says: /台帳.*screens\.json/ })
      })
      project.altered({ '.agent/references/design': null }, () => counted(3))
    })
    condition('each commit by the registry before and after it: both names of a move, fixed paths, templates', () => {
      const register = (...ids) => project.write(paths.registry, JSON.stringify({ version: 1, screens: ids.map(id => ({ id, spec: main, mock: null, capture: null })) }))
      const move = (from, to) => { for (const path of [doc, html, png]) renameSync(project.full(path(from)), project.full(path(to))) }
      const { drift } = project.harness(['check', ...both])
      let sum = drift
      for (const [name, adds, change] of [
        ['document, image and both templates of a registered screen', 0, () => touch(doc(S1), png(S1), paths.tokens, paths.layout)],
        ['a stylesheet beside the mocks', 1, () => touch(css)],
        ['a name that would be a pattern', 1, () => touch('mocks/[S001_login].html')],
        ['a screen that comes with its registration', 0, () => { register(S1, S3); touch(doc(S3), html(S3), png(S3)) }],
        ['a screen renamed together with its registration', 0, () => { move(S3, 'S004_top'); register(S1, 'S004_top') }],
        ['a registered mock moved to a name that is not registered', 1, () => renameSync(project.full(html('S004_top')), project.full('mocks/old.html'))],
        ['a file of the product moved to a registered name', 1, () => renameSync(project.full('mocks/old.html'), project.full(html('S004_top')))],
        ['a screen deleted together with its registration', 0, () => { register(S1); for (const path of [doc, html, png]) rmSync(project.full(path('S004_top'))) }],
        ['a registry that nobody can read, and the product', 1, () => { project.write(paths.registry, '{'); touch('src/top.js') }]
      ]) {
        change()
        project.commit(name)
        const answer = project.harness(['check', ...both], { status: [0, 1] })
        assert.equal(answer.drift, sum += adds, name)
      }
    })
    condition('a notice never stops a session, whatever the state says', () => {
      for (const body of ['{', '{}', project.text(paths.state).replace(/"[0-9a-f]{40}"/, '"' + '0'.repeat(40) + '"')]) {
        project.altered({ [paths.state]: body }, () => { for (const host of hosts) assert.equal(project.notice(host), '') })
      }
    })
  }],

  ['04', 'what changed after the records, for each file on its own', condition => {
    const project = settled('検証 04')
    const synchronised = project.text(paths.state)
    // 「保存後に」: a revision of each screen, saved from what is recorded.
    for (const id of [S1, S2]) save(project, id, 2)
    const same = ['unchanged', 'unchanged']
    // Every way to ask gives these reasons and no other: the screens alone, 「全量監査」, and in short the harness of each
    // host with 「乖離ゼロ」. The changes are 「未コミット」.
    const alarm = /要確認|再撮影|差分|突合|未照合|未確認/
    function noticed(expected) {
      const answers = [project.check(), project.check('--full')]
      const [{ screens: all }] = answers
      for (const host of hosts) {
        const { drift, stale, screens } = project.harness(['check', '--host', host])
        assert.deepEqual([drift, stale, screens.ok], [0, false, true])
        assert.deepEqual(screens.screens, all.filter(item => item.state !== words.unchanged)
          .map(({ id, state, findings }) => ({ id, state, codes: findings.map(item => item.code) })))
        assert.equal(Object.values(screens.states).reduce((sum, count) => sum + count, 0), all.length)
      }
      for (const { ok, screens } of answers) {
        assert.equal(ok, true, 'a file that has to be looked at is no failure')
        for (const screen of screens) {
          const wanted = expected[screen.id] ?? []
          for (const [word, path] of wanted) assert.ok(says(screen, word, path), `${screen.id} does not say ${word} for ${path}:\n${reasons(screen)}`)
          assert.equal(screen.findings.filter(item => alarm.test(item.message)).length, wanted.length, reasons(screen))
          if (!wanted.length) assert.equal(screen.state, screen.id === S3 ? words.noMock : words.unchanged, reasons(screen))
        }
      }
    }
    condition('「全記録が一致」: 「記録時から変更なし」, and the saved revisions are unchanged', () => {
      noticed({})
      assert.deepEqual([S1, S2].map(id => compared(project, id, 2)), [same, same])
    })
    const everyScreen = path => ({ [S1]: [[words.mockToCheck, path]], [S2]: [[words.mockToCheck, path]] })
    for (const [name, path, expected, first] of [
      ['「雛形だけ変更」 _tokens.html: 「影響する全画面を表示」, 「保存版の2原文は unchanged」', paths.tokens, everyScreen(paths.tokens), same],
      ['「雛形だけ変更」 _layout.html: the same', paths.layout, everyScreen(paths.layout), same],
      ['主仕様の変更: every screen of it', paths.spec, everyScreen(paths.spec), same],
      ['「設計書」 of one screen: 「設計書変更・モック要確認」 for that screen alone', doc(S1), { [S1]: [[words.documentChanged, doc(S1)]] }, ['changed', 'unchanged']],
      ['「HTML」: compare with the design, and the image is old', html(S1), { [S1]: [[words.compare, html(S1)], [words.capture, html(S1)]] }, ['unchanged', 'changed']],
      ['「CSS」 that the image was made with: another capture', css, { [S1]: [[words.capture, css]] }, same],
      ['「PNG」: look at the difference', png(S1), { [S1]: [[words.difference, png(S1)]] }, same]
    ]) condition(name, () => project.altered(append(project, path), () => {
      noticed(expected)
      assert.deepEqual([S1, S2].map(id => compared(project, id, 2)), [first, same])
    }))
    condition('「改行差も検出するため、共有時は改行規約を確認する」: found, and named with the way to agree on them', () => {
      // That such a file is not called a change of the design is a decision of screen-spec.md, section 5. The
      // instruction leaves it open.
      project.altered({ [doc(S2)]: project.text(doc(S2)).replaceAll('\n', '\r\n') }, () => {
        noticed({})
        assert.ok(project.check().notes.some(({ message, paths, next }) => /改行/.test(message) && paths.includes(doc(S2)) && next.includes('.gitattributes')))
        assert.match(project.validate(), new RegExp('改行.*' + doc(S2)))
      })
    })
    condition('several reasons for one screen stand side by side', () => {
      project.altered({ ...append(project, doc(S1)), ...append(project, paths.tokens), ...append(project, css) }, () =>
        noticed({ [S1]: [[words.documentChanged, doc(S1)], [words.mockToCheck, paths.tokens], [words.capture, css]], [S2]: [[words.mockToCheck, paths.tokens]] }))
    })
    condition('chapter 2: the wording of an error changes, the mock follows, and the old image is left', () => {
      project.write(doc(S1), project.text(doc(S1)).replace('メールアドレスを入力してください', 'メールアドレスを入れてください'))
      noticed({ [S1]: [[words.documentChanged, doc(S1)]] })
      // validate_harness.sh gives the same reason to a person, and does not fail for it.
      assert.match(project.validate(), new RegExp(S1 + '.*' + words.documentChanged + '.*' + doc(S1)))
      const other = project.sha(html(S2))
      const { inputs } = project.screen(S1)
      project.write(html(S1), project.text(html(S1)) + '<!-- メールアドレスを入れてください -->\n')
      project.apply('record', '--screen', S1, '--mock', '--inputs', inputs)
      const screen = project.screen(S1)
      assert.ok(says(screen, words.capture, html(S1)) && !says(screen, words.mockToCheck), reasons(screen))
      assert.equal(project.sha(html(S2)), other)
    })
    condition('the same after the commit, and nothing of it moves the baseline, the dates or the threshold', () => {
      project.commit('screens alone')
      noticed({ [S1]: [[words.capture, html(S1)]] })
      assert.equal(project.text(paths.state), synchronised)
    })
  }],

  ['05', 'a link to an image is no change of the design, and a change that was not reflected stays visible', condition => {
    const project = settled('検証 05')
    const recorded = id => project.registry().screens.find(item => item.id === id).mock
    const before = { [S1]: recorded(S1), [S2]: recorded(S2) }
    condition('「画像リンクだけを追記」 to one screen, 「別の画面では未反映の設計変更も残す」', () => {
      project.write(doc(S1), project.text(doc(S1)).replace('メールアドレスを入力してください', 'メールアドレスを入れてください'))
      project.write(png(S2), picture(S2))
      const image = `](../assets/${S2}.png)`
      assert.ok(!project.text(doc(S2)).includes(image))
      captured(project, S2, [], '--link')
      project.apply('refresh', '--link', '--screen', S1, '--screen', S2)
      assert.ok(project.text(doc(S2)).includes(image))
      // 「前者は誤警告なし」
      assert.equal(project.screen(S2).state, words.unchanged, reasons(project.screen(S2)))
      // 「後者は要確認を維持」
      assert.ok(says(project.screen(S1), words.documentChanged, doc(S1)), reasons(project.screen(S1)))
    })
    condition('「該当文書のハッシュだけを追随させる」', () => {
      assert.deepEqual(recorded(S2), { ...before[S2], screenSha256: project.sha(doc(S2)) })
      assert.deepEqual(recorded(S1), before[S1])
    })
    condition('「保存版との比較には従来どおり原文全体を使う」', () => {
      assert.deepEqual(compared(project, S2, 1), ['changed', 'unchanged'])
    })
    condition('a stop in between is told, and the way back that it names leaves no false warning either', () => {
      const stopped = settled('検証 05 中断')
      stopped.write(png(S2), picture(S2))
      const args = ['record', '--screen', S2, '--capture', '--reviewed', '--link']
      const registry = stopped.text(paths.registry)
      const said = stopped.screens([...args, '--apply', '--expect', stopped.screens(args).plan],
        { ...writes, status: 1, preload: disk(space), env: { REFUSES: 'design/screens.json' } })
      // 「途中失敗時は作成済み、未反映、再開方法を報告し、未完了の記録を成功扱いにしない」 (chapter 4, work 2)
      for (const part of [doc(S2), paths.registry, '再開']) assert.ok(said.includes(part), part + ' is not in: ' + said)
      assert.equal(stopped.text(paths.registry), registry)
      stopped.apply(...args)
      assert.ok(stopped.text(doc(S2)).includes(`](../assets/${S2}.png)`))
      assert.ok(!says(stopped.screen(S2), words.mockToCheck), reasons(stopped.screen(S2)))
    })
    condition('two branches that recorded the same screen: what nobody compared is told, whichever record is kept', () => {
      const merged = settled('検証 05 分岐')
      const base = merged.git('rev-parse', 'HEAD')
      for (const [branch, path] of [['design', doc(S1)], ['mock', html(S1)]]) {
        merged.git('checkout', '-q', '-b', branch, base)
        merged.write(path, merged.text(path) + (path === html(S1) ? '<!-- 変更 -->\n' : '\n変更\n'))
        merged.record(S1)
        assert.ok(!says(merged.screen(S1), words.mockToCheck))
        merged.commit(branch)
      }
      assert.throws(() => merged.git('-c', 'user.name=Sample', '-c', 'user.email=sample@example.invalid', 'merge', '-q', '--no-edit', 'design'), 'Git made one record of both')
      for (const [side, word, path] of [['--ours', words.documentChanged, doc(S1)], ['--theirs', words.compare, html(S1)]]) {
        merged.git('checkout', '-q', side, '--', paths.registry)
        assert.ok(says(merged.screen(S1), word, path), side + ': ' + reasons(merged.screen(S1)))
      }
    })
    condition('the table that a registration adds to the specification: the same rule', () => {
      project.write(doc('S004_help'), drafted('S004_help'))
      project.apply('register', ...screens('S004_help'))
      assert.equal(project.screen(S2).state, words.unchanged, reasons(project.screen(S2)))
      project.write(paths.spec, project.text(paths.spec).replace('10 分間', '15 分間'))
      project.apply('unregister', '--screen', 'S004_help')
      for (const id of [S1, S2]) assert.ok(says(project.screen(id), words.mockToCheck, paths.spec), reasons(project.screen(id)))
    })
  }],

  ['06', 'names, places and links that do not fit: the reason and the file are named, and nothing is written elsewhere', condition => {
    const project = settled('検証 06')
    const entries = project.registry().screens
    const registry = (...screens) => ({ [paths.registry]: JSON.stringify({ version: 1, screens }) })
    // Both checks fail, and one reason has all of the texts.
    function broken(...texts) {
      const { ok, errors } = project.check()
      assert.equal(ok, false)
      const found = errors.map(({ screen, message, paths, next }) => [screen, message, ...paths, next].join(' '))
      assert.ok(found.some(text => texts.every(part => text.includes(part))), texts.join(', ') + ' is not in:\n' + found.join('\n'))
      project.harness(['check', ...both], { status: 1 })
    }
    const refused = (args, ...patterns) => project.screens(args, { status: [1, 2], says: patterns })
    condition('「同じ ID」, in a command and in the registry', () => {
      refused(['register', ...screens('S004_help', 'S004_help')], /S004_help/)
      project.altered({ [refs + 'specs/other.md']: specification('別の仕様') }, () =>
        refused(['register', '--screen', S1 + '=specs/other.md'], /S001_login/, /login-screen\.md/))
      project.altered(registry(entries[0], entries[0]), () => broken(S1, paths.registry))
    })
    condition('「大小文字違い」, in a command, in the registry and among the files', () => {
      refused(['register', ...screens('S004_help', 's004_HELP')], /S004_help/, /s004_HELP/)
      refused(['register', ...screens('s001_LOGIN')], /s001_LOGIN/, /S001_login/)
      project.altered(registry(entries[0], { ...entries[0], id: 's001_LOGIN' }), () => broken(S1, 's001_LOGIN', paths.registry))
      renameSync(project.full(html(S2)), project.full(html('s002_RESET')))
      broken(S2, html(S2))
      renameSync(project.full(html('s002_RESET')), project.full(html(S2)))
    })
    condition('「予約名」 and every other name of the table of IDs, templates included', () => {
      const { accepted, refused: names } = JSON.parse(readFileSync(join(repo, 'tests/extra/design-ids.json'), 'utf8')).screens
      for (const id of names) project.screens(['register', '--screen=' + id + '=' + main], { status: [1, 2], says: /画面 ID/ })
      for (const id of accepted.filter(id => id !== S1)) project.screens(['register', '--screen=' + id + '=' + main], { status: 1, says: /画面設計書/ })
      project.altered(registry({ ...entries[0], id: 'NUL' }), () => broken('NUL', paths.registry))
    })
    condition('「範囲外パス」: specifications, resources, tasks and roots outside their place', () => {
      for (const spec of ['../../README.md', 'specs/../../../README.md', 'specs/a/b/c.md', '/etc/x.md', 'C:/x.md', 'specs\\x.md', 'system-designs/README.md']) {
        refused(['register', '--screen', 'S004_help=' + spec], /主仕様/)
        project.altered(registry({ ...entries[0], spec }), () => broken(S1, paths.registry))
      }
      const { capture } = entries[0]
      for (const path of ['../secret.css', 'mocks/../../secret.css', '/etc/passwd', 'C:/secret.css']) {
        project.altered(registry({ ...entries[0], capture: { ...capture, resources: [{ path, sha256: 'a'.repeat(64) }] } }), () => broken(S1, paths.registry))
      }
      // 「任意の出力パスやコマンドを台帳から受け取らない」
      project.altered(registry({ ...entries[0], output: '../elsewhere.html' }), () => broken('output', paths.registry))
      refused(['record', '--screen', S1, '--capture', '--task', '../' + project.task, '--entry', 'a'.repeat(64)], /--task/)
      assert.equal(project.call(process.execPath, [join(plugin, 'references/scripts/screens.mjs'), 'refresh', '--root', project.full('specs')], { status: 1 }).stdout, '')
    })
    condition('「未登録候補」: named by the full check in the fixed places alone, and registered by nobody', () => {
      const other = { [doc('S004_help')]: drafted('S004_help'), [html('S004_help')]: page('S004_help'), 'app/mocks/S005_other.html': page('S005_other') }
      project.altered(other, () => {
        const { ok, notes } = project.check('--full')
        assert.equal(ok, true)
        const found = notes.filter(item => item.message.includes('未登録'))
        assert.deepEqual(found.map(item => item.paths), [[doc('S004_help'), html('S004_help')]])
        assert.ok(found[0].message.includes('S004_help'))
        assert.deepEqual(project.registry().screens, entries)
      })
    })
    const kinds = [doc, html, png]
    condition('「画面の改名」: the old name, its files and the new ones are named, and a person decides', () => {
      const move = (from, to) => { for (const path of kinds) renameSync(project.full(path(from)), project.full(path(to))) }
      move(S1, 'S001_signin')
      for (const path of kinds) broken(S1, path(S1), path('S001_signin'))
      // validate_harness.sh fails as well, for the same reasons.
      assert.match(project.validate({ status: 1 }), new RegExp('NG .*' + S1 + '.*' + doc(S1) + '.*' + doc('S001_signin')))
      assert.deepEqual(project.registry().screens, entries)
      project.apply('unregister', '--screen', S1)
      project.apply('register', ...screens('S001_signin'))
      project.apply('refresh', '--link', '--screen', 'S001_signin')
      assert.equal(project.check().ok, true)
      assert.ok(says(project.screen('S001_signin'), words.unverified, html('S001_signin')))
      project.git('reset', '-q', '--hard')
      project.git('clean', '-qfd')
    })
    condition('「画面の削除」: named for each file, and nothing else is deleted', () => {
      for (const path of kinds) project.altered({ [path(S1)]: null }, () => broken(S1, path(S1)))
      project.altered({ [paths.tokens]: null }, () => broken(S2, paths.tokens))
      project.altered({ [paths.spec]: null }, () => broken(S1, paths.spec))
      // 「記録済みファイルの消失」 is meant for the files that a capture used as well.
      project.altered({ [css]: null }, () => broken(S1, css))
      rmSync(project.full(doc(S1)))
      project.apply('unregister', '--screen', S1)
      assert.ok(project.exists(html(S1)) && project.exists(png(S1)))
      assert.equal(project.check().ok, true)
      project.git('reset', '-q', '--hard')
    })
    condition('「主仕様不明」 after a rename: the new name is a candidate for each screen, and nothing advises to empty it', () => {
      const [to, list] = ['specs/sign-in.md', refs + 'specs/README.md']
      project.altered({ [paths.spec]: null, [refs + to]: project.text(paths.spec), [list]: project.text(list).replace('login-screen.md', 'sign-in.md') }, () => {
        for (const id of [S1, S2, S3]) broken(id, paths.spec, refs + to)
        const { next } = project.check().errors.find(({ paths: [path] }) => path === refs + to)
        assert.ok(!/^refresh/.test(next) && next.includes('register'), next)
      })
    })
    condition('「壊れたリンク」 in the list, the specification, the document and the index: named with the screen, and refresh puts them back', () => {
      const edited = (path, from, to) => ({ [path]: project.text(path).replace(from, () => to) })
      for (const [path, from, to, ...texts] of [
        [paths.index, `mocks/${S1}.html)`, 'mocks/none.html)', 'mocks/none.html', `（${S1}）`],
        [paths.index, `../../../mocks/${S1}.html)`, '../../../../secret.html)', 'secret.html', `（${S1}）`],
        [paths.index, `mocks/${S1}.html)`, `mocks/${S2}.html)`, `（${S1}）`],
        [paths.index, new RegExp(`\\| ${S2}.*\n`), '', `（${S2}）`],
        [paths.spec, `screens/${S1}.md)`, 'screens/none.md)', 'none.md', `（${S1}）`]
      ]) {
        const good = project.text(path)
        project.altered(edited(path, from, to), () => {
          broken(path, ...texts)
          project.apply('refresh')
          assert.equal(project.text(path), good, 'refresh did not put it back')
        })
      }
      project.altered(edited(paths.parent, '](design/README.md)', '](design.md)'), () => broken(paths.parent, 'refresh'))
      project.altered(edited(doc(S1), `mocks/${S1}.html)`, 'mocks/none.html)'), () => broken(S1, doc(S1), 'none.html'))
      // 「片方だけ存在する場合は修復候補を出す」
      project.altered({ [paths.index]: null }, () => broken(paths.index, 'refresh'))
      project.altered({ [paths.registry]: null }, () => broken(paths.registry, 'Git'))
    })
    condition('「手書き領域を残す」: the text around the table stays, whatever the table does', () => {
      const text = project.text(paths.index)
      project.write(paths.index, '\uFEFF' + text.replace('# 画面一覧', '# 会員の画面') + '\n手書きの注意\n')
      project.apply('unregister', '--screen', S2)
      const now = project.text(paths.index)
      assert.ok(now.startsWith('\uFEFF# 会員の画面') && now.endsWith('\n手書きの注意\n') && !now.includes(S2))
      project.git('reset', '-q', '--hard')
    })
    condition('files that Git ignores are named, and the rules stay (chapter 3)', () => {
      // The document of a registered screen, which nobody has committed.
      project.altered({ ...append(project, '.gitignore', '/specs/screens/\n'), [doc('S004_help')]: drafted('S004_help') }, () => {
        project.write(paths.registry, project.text(paths.registry).replaceAll(S3, 'S004_help'))
        assert.ok(project.check().notes.some(item => /無視/.test(item.message) && item.paths.includes(doc('S004_help'))))
        project.git('checkout', '--', paths.registry)
      })
      project.altered(append(project, '.gitignore', '/.agent/references/design/\n'), () => refused(['refresh'], /無視/))
    })
    const given = {}
    condition('「リンクやジャンクションを経由して書き込まない」: screens', () => {
      project.write(doc('S004_help'), drafted('S004_help'))
      // The plan was made before the link was there.
      const [register, record, remove] = [['register', ...screens('S004_help'), '--link'], ['record', '--screen', S1, '--capture', '--reviewed'], ['unregister', '--screen', S2]]
        .map(args => [...args, '--apply', '--expect', project.screens(args).plan])
      for (const folder of ['.agent', '.agent/references', '.agent/references/design', '.agent/references/specs', 'specs', 'specs/screens']) {
        linked(project, folder, () => { given[folder] = refused(register) })
      }
      for (const folder of ['.agent/references/design', '.agent/references']) linked(project, folder, () => { for (const args of [record, remove]) refused(args) })
      linked(project, 'mocks', () => assert.equal(project.check().ok, false))
      // Another name of the same file is a link as well.
      const [kept, away] = [project.read(paths.registry), join(space.home, 'elsewhere.json')]
      writeFileSync(away, kept)
      rmSync(project.full(paths.registry))
      linkSync(away, project.full(paths.registry))
      refused(remove, /screens\.json/)
      assert.ok(readFileSync(away).equals(kept))
      rmSync(project.full(paths.registry))
      project.write(paths.registry, kept)
      rmSync(project.full(doc('S004_help')))
    })
    condition('「原因と対象を特定」: the reason of those refusals is the link', () => {
      for (const [folder, reason] of Object.entries(given)) assert.match(reason, /リンク|link/i, 'with a link at ' + folder + ': ' + reason)
    })
    condition('the same for a new harness, a saved revision and the progress', () => {
      const bare = open(space.project('none', { folder: '検証 06 構築前' }))
      mkdirSync(bare.full('.agent'))
      linked(bare, '.agent', () => bare.harness(['init', ...both, '--apply'], { status: 1, says: /link/i }))
      assert.deepEqual([readdirSync(bare.full('.agent')), bare.exists('AGENTS.md')], [[], false])
      const { sha256, progressSha256 } = version(project, 'snapshot', S1, 7)
      const { sha } = project.work(['resume', '--task', project.task])
      const work = '.agent/.local/work'
      for (const folder of ['.agent', '.agent/.local', work, work + '/' + project.task]) linked(project, folder, () => {
        version(project, 'snapshot', S1, 7, ['--apply', '--expect', sha256, '--expect-progress', progressSha256], { status: 1, says: /link/i })
        project.work(['update', '--task', project.task, '--sha', sha, '--done', '確認', '--next', '続き', '--status', '進行中', '--apply'], { status: 1, says: /link/i })
      })
      for (const folder of ['specs/screens', 'mocks']) linked(project, folder, () => version(project, 'snapshot', S1, 7, [], { status: 1, says: /link/i }))
    })
  }],

  ['07', 'saved revisions of the old version, and work that goes from one host to the other and back', async condition => {
    const project = open(space.project('both', { folder: '検証 07' }))
    const alone = open(space.project('design-only', { folder: '検証 07 設計だけ' }))
    const work = '.agent/.local/work/' + project.task + '/'
    const verified = (project, saved, options) => {
      const { verified, sha256 } = version(project, 'verify', saved.screen, saved.revision, ['--expect', saved.sha256], options)
      assert.deepEqual([verified, sha256], [true, saved.sha256])
    }
    condition('「旧保存版を新名で照合」, by both hosts, also without a harness', () => {
      for (const host of hosts) for (const target of [project, alone]) for (const saved of target.saved) verified(target, saved, { host })
    })
    condition('「正本がなくても旧版を検証可能」', () => {
      for (const target of [project, alone]) target.altered({ specs: null, mocks: null }, () => {
        for (const saved of target.saved) {
          verified(target, saved)
          assert.deepEqual(compared(target, saved.screen, saved.revision), ['missing', 'missing'])
        }
      })
    })
    condition('「期待値不一致」 and 「改変版」 are refused', () => {
      const [first, second] = project.saved
      const refused = (sha256, says) => version(project, 'verify', first.screen, first.revision, ['--expect', sha256], { status: 1, says })
      refused(second.sha256, /digest/i)
      for (const file of ['handoff.md', 'spec.md.txt', 'mock.html.txt']) {
        const path = work + first.folder + '/' + file
        for (const change of [append(project, path, ' '), { [path]: null }]) project.altered(change, () => refused(first.sha256, /snapshot|handoff/i))
      }
      // A set that agrees with itself is told apart by the value of the sender alone.
      project.altered({ [work + first.folder]: null, ...append(project, doc(S1)) }, () => {
        const { sha256 } = save(project, S1, 1)
        assert.notEqual(sha256, first.sha256)
        refused(first.sha256, /digest/i)
      })
    })
    condition('「同版再保存」, 「版衝突で上書きしない」', () => {
      const [saved] = project.saved
      for (const change of [{}, append(project, html(S1))]) project.altered(change, () => {
        const progress = project.sha(work + 'progress.md')
        for (const args of [[], ['--apply', '--expect', saved.sha256, '--expect-progress', progress]]) {
          version(project, 'snapshot', S1, 1, args, { status: 1, says: /exist/i })
        }
      })
    })
    condition('「両ホスト間で双方向に再開」: the same task, its revisions and the next step', () => {
      const resume = host => project.work(['resume', '--task', project.task], { host })
      // One host saves a revision and leaves it in the progress. The other picks both up, and answers with its own.
      function handOver(from, to, revision, next) {
        const { sha } = resume(from)
        const saved = save(project, S1, revision, { host: from })
        assert.deepEqual(readdirSync(project.full(work + saved.folder)).sort(), ['handoff.md', 'mock.html.txt', 'spec.md.txt'])
        project.work(['update', '--task', project.task, '--sha', sha, '--done', '版を保存した ' + saved.sha256, '--next', next,
          '--status', '引き継ぎ待ち', '--artifact', saved.folder + '/handoff.md', '--apply'], { host: from, ...writes })
        const { contents, artifacts } = resume(to)
        assert.ok(contents.includes(next) && artifacts.includes(saved.folder + '/handoff.md'), contents)
        const [expected] = /[0-9a-f]{64}(?![\s\S]*[0-9a-f]{64})/.exec(contents)
        verified(project, { screen: S1, revision, sha256: expected }, { host: to })
        assert.deepEqual(compared(project, S1, revision), ['unchanged', 'unchanged'])
      }
      handOver('claude', 'codex', 2, 'モックの文言を直す')
      project.write(html(S1), project.text(html(S1)) + '<!-- 文言 -->\n')
      assert.deepEqual(compared(project, S1, 2), ['unchanged', 'changed'])
      handOver('codex', 'claude', 3, '直したモックを確かめる')
      for (const saved of project.saved) verified(project, saved)
    })
    const update = (sha, done) => ['update', '--task', project.task, '--sha', sha, '--done', done, '--next', '続き', '--status', '進行中', '--apply']
    condition('「原文の編集」 and 「進捗の編集」 between the preview and the saving: nothing is saved', () => {
      const { sha256, progressSha256 } = version(project, 'snapshot', S2, 2)
      const args = ['--apply', '--expect', sha256, '--expect-progress', progressSha256]
      for (const path of [doc(S2), html(S2), work + 'progress.md']) {
        project.altered(append(project, path), () => version(project, 'snapshot', S2, 2, args, { status: 1, says: /changed/i }))
      }
    })
    condition('「進捗競合で上書きしない」: the draft of the later one stays beside it', () => {
      const { sha } = project.work(['resume', '--task', project.task])
      project.work(update(sha, '先の更新'), writes)
      const progress = project.text(work + 'progress.md')
      const drafts = () => readdirSync(project.full(work)).filter(name => name.endsWith('.draft'))
      assert.deepEqual(drafts(), [])
      project.work(update(sha, '後の更新'), { host: 'codex', status: 1, says: /conflict/i, ...writes })
      assert.equal(project.text(work + 'progress.md'), progress)
      const [file] = drafts()
      assert.ok(project.text(work + file).includes('後の更新'))
      rmSync(project.full(work + file))
    })
    await condition('「同時編集」: both hosts at the same moment, and one of them has it', async () => {
      const { sha } = project.work(['resume', '--task', project.task])
      const updates = await project.together('work.mjs', ['一方の更新', '他方の更新'].map(done => update(sha, done)))
      assert.deepEqual(updates.map(item => item.status).sort(), [0, 1], updates.map(item => item.output).join('\n'))
      const winner = updates[0].status ? '他方の更新' : '一方の更新', loser = updates[0].status ? '一方の更新' : '他方の更新'
      const progress = project.text(work + 'progress.md')
      assert.ok(progress.includes(winner) && !progress.includes(loser), progress)
      const { sha256, progressSha256 } = version(project, 'snapshot', S2, 3)
      const args = ['snapshot', '--task', project.task, '--screen', S2, '--revision', '3', '--apply', '--expect', sha256, '--expect-progress', progressSha256]
      const saves = await project.together('local-design.mjs', [args, args])
      assert.deepEqual(saves.map(item => item.status).sort(), [0, 1], saves.map(item => item.output).join('\n'))
      verified(project, { screen: S2, revision: 3, sha256 })
    })
    await condition('two records at the same moment: what is reported as done is in the registry', async () => {
      // 「競合では上書きしない」「未完了の記録を成功扱いにしない」 (chapter 4, work 2)
      const shared = open(space.project('both', { folder: '検証 07 台帳' }))
      shared.apply('register', ...screens(S1, S2))
      const calls = [S1, S2].map(id => ['record', '--screen', id, '--mock', '--inputs', shared.screen(id).inputs])
        .map(args => [...args, '--apply', '--expect', shared.screens(args).plan])
      const results = await shared.together('screens.mjs', calls)
      const recorded = shared.registry().screens.filter(item => item.mock).map(item => item.id)
      assert.ok(recorded.length, results.map(item => item.output).join('\n'))
      for (const [i, id] of [S1, S2].entries()) {
        assert.ok(results[i].status || recorded.includes(id), id + ' was reported as recorded, and the registry has only ' + recorded)
      }
    })
    condition('「受領で正本・承認・同期基準を変更しない」', () => {
      const receiver = settled('検証 07 受領')
      const [saved] = receiver.saved
      const before = receiver.snapshot()
      for (const host of hosts) {
        verified(receiver, saved, { host })
        version(receiver, 'status', saved.screen, saved.revision, [], { host })
      }
      assert.deepEqual(changed(before, receiver.snapshot()), [])
      // Neither the version that came in nor its originals count as a mock that someone compared.
      receiver.altered(append(receiver, doc(S1)), () => {
        verified(receiver, saved)
        assert.ok(says(receiver.screen(S1), words.documentChanged, doc(S1)))
      })
      assert.match(receiver.text(paths.spec), /^status: agreed$/m)
    })
  }],

  ['08', 'without permission nothing is fetched, built, removed or shown (the captures: acceptance-capture.mjs)', condition => {
    const project = settled('検証 08')
    const PATH = accountHome(space, bash)
    const home = () => existsSync(join(space.home, '.agent'))
    const run = (script, args, options) => project.call(bash, [forward(join(plugin, script)), '--project-root', project.root, ...args],
      { ...options, env: { PATH } })
    const setup = 'references/scripts/setup/', capture = 'skills/mock-capture/references/scripts/capture/run_via_job.sh'
    const shot = ['--task', project.task, '--screen', S1]
    const environment = '.agent/.local/plugins/design-bridge/capture'
    let plan
    condition('「撮影環境なし」: a capture stops, and nothing is made in its place', () => {
      const answer = JSON.parse(run(capture, shot, { status: 2 }).stdout)
      assert.deepEqual([answer.error, answer.screens], ['environment', undefined])
      assert.ok(!project.exists(environment) && !home())
      // 「通常のハーネス利用、HTML 生成、版照合には撮影環境を要求しない」
      assert.equal(project.harness(['check', ...both]).screens.ok, true)
      project.record(S1)
      version(project, 'verify', S1, 1, ['--expect', project.saved[0].sha256])
    })
    condition('「非対話」: without the approval of the plan that was shown, nothing is fetched, built or removed', () => {
      const { stdout } = run(setup + 'setup_venv.sh', [])
      plan = /[0-9a-f]{64}(?![\s\S]*[0-9a-f]{64})/.exec(stdout)[0]
      for (const part of ['playwright', 'pypi.org', '500 MB']) assert.ok(stdout.includes(part), part + ' is not in the plan')
      run(setup + 'setup_venv.sh', ['--allow-download', 'a'.repeat(64)], { status: 1, says: /digest/ })
      run(setup + 'teardown_venv.sh', [])
      assert.ok(!project.exists(environment) && !home())
    })
    condition('「所有不一致」: an environment that is not this user\'s is not run, built over or removed', () => {
      const owner = JSON.stringify({ plugin: 'design-bridge', id: 'a'.repeat(32), folder: project.full(environment) })
      for (const files of [{ '.venv/pyvenv.cfg': 'home = elsewhere\n' }, { '.venv/pyvenv.cfg': 'home = elsewhere\n', 'owner.json': owner }]) {
        project.altered(Object.fromEntries(Object.entries(files).map(([name, body]) => [environment + '/' + name, body])), () => {
          assert.equal(JSON.parse(run(capture, shot, { status: 2 }).stdout).error, 'environment')
          run(setup + 'setup_venv.sh', [], { status: 1, says: /Preserved/ })
          run(setup + 'setup_venv.sh', ['--allow-download', plan], { status: 1, says: /Preserved/ })
          run(setup + 'teardown_venv.sh', [])
          run(setup + 'teardown_venv.sh', ['--apply'], { status: 1, says: /Refusing/ })
        })
      }
      assert.ok(!home())
    })
    condition('「機密情報」: no output repeats what the documents say (「値を出力しない」)', () => {
      // Nothing real: a word that only this test knows, where a password would stand.
      const secret = 'himitsu-' + 'k3y'.repeat(6)
      const hidden = output => assert.ok(!JSON.stringify(output).includes(secret), 'the value was printed')
      const text = '\npassword: ' + secret + '\n'
      project.altered({ ...append(project, doc(S1), text), ...append(project, html(S1), text), ...append(project, css, text) }, () => {
        hidden(project.check('--full'))
        hidden(project.harness(['check', ...both]))
        const record = ['record', '--screen', S1, '--mock', '--inputs']
        hidden(project.screens([...record, project.screen(S1).inputs]))
        hidden(project.screens([...record, 'a'.repeat(64)], { status: 1 }))
        for (const action of ['status', 'snapshot']) hidden(version(project, action, S1, 9))
      })
      project.altered(append(project, paths.spec, text), () => {
        const said = project.validate({ status: 1 })
        assert.match(said, /秘匿値.*login-screen\.md/)
        hidden(said)
        hidden(project.check())
      })
    })
  }]
]

if (wanted.length) {
  space = workspace('acceptance-')
  open = entrances(space, bash)
}
try { await report(scenarios, [bash], wanted) } finally {
  if (space) rmSync(space.home, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })
}
