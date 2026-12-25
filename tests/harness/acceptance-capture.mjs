// Acceptance tests 04, 05, 06 and 08 of docs/project-harness-design-bridge-integration.md, chapter 6, as far as they
// need a capture: how its results get into the registry of the screens. The rest is in acceptance.mjs.
// setup_venv.sh, run_via_job.sh, launch.mjs and capture.py are the real ones, in a copy of the plugin whose browser
// record names a stand-in. Packages and browser come from this file, so no network and no browser take part.
// Run: node tests/harness/acceptance-capture.mjs <python 3.12 to 3.14> <absolute path of bash> [ID ...]
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { cpSync, existsSync, mkdirSync, readFileSync, readdirSync, renameSync, rmSync, symlinkSync, unlinkSync, writeFileSync } from 'node:fs'
import { isAbsolute, join, resolve } from 'node:path'
import { repo } from '../wave0/sandbox.mjs'
import { digest, workspace } from './fixtures.mjs'
import { S1, S2, S3, accountHome, changed, doc, entrances, forward, html, named, paths, plugin, png, reasons, report, says, snapshot, words } from './acceptance-tools.mjs'

const [python, bash, ...wanted] = process.argv.slice(2)
assert.ok(python && bash && isAbsolute(bash), 'Give a Python 3.12 to 3.14 interpreter and the absolute path of bash')
const win = process.platform === 'win32'
const S4 = 'S004_help'
const css = 'mocks/css/site.css', logo = 'mocks/img/logo.png', outside = 'https://example.invalid/pixel.png'
const environment = '.agent/.local/plugins/design-bridge/capture'
let space, open, lab

// A copy of the plugin that can build a capture environment and render without anything from outside.
function laboratory() {
  const copy = join(space.home, 'plugin')
  cpSync(plugin, copy, { recursive: true })
  const folder = 'chromium_headless_shell-1260', program = 'stand-in browser'
  const shell = win ? 'chrome-headless-shell-win64/chrome-headless-shell.exe' : 'chrome-headless-shell-linux64/chrome-headless-shell'
  writeFileSync(join(copy, 'references/scripts/setup/browsers.json'), JSON.stringify({ chromium: '161.0.8219.4', environments: {
    [process.platform + '-' + process.arch]: { revision: 1260, folder, files: 1, sha256: digest(shell + '\0' + program.length + '\0' + digest(program) + '\n') } } }))
  // capture_driver.py reads its scenario from the environment, which has to stay as it was recorded, and so does not
  // fit several captures. Here each page is looked up outside of it: what it asks for, its image, and how it goes wrong.
  const pages = join(space.home, 'pages.json')
  const driver = readFileSync(join(repo, 'tests/extra/capture_driver.py'), 'utf8') + `

def plan_of(screen):
    plan = json.loads(Path(${JSON.stringify(pages)}).read_text(encoding='utf-8')).get(screen, {})
    if plan.get('ends'):
        os._exit(9)
    return plan
`
  const packages = { 'pip/__init__.py': '', 'pip-99.0.dist-info/METADATA': 'pip', 'greenlet/__init__.py': '', 'greenlet-3.5.6.dist-info/METADATA': 'greenlet',
    'playwright/__init__.py': '', 'playwright/__main__.py': '', 'playwright/sync_api.py': driver, 'playwright-1.66.1.dist-info/METADATA': 'playwright' }
  // The virtual environment is real. ensurepip, pip and the installer of the browser only put the files above.
  const simulate = join(space.home, 'simulate.cjs')
  writeFileSync(simulate, `'use strict'
const cp = require('node:child_process')
const fs = require('node:fs')
const { dirname, join } = require('node:path')
const real = cp.execFileSync
const packages = ${JSON.stringify(packages)}
const write = (path, body) => { fs.mkdirSync(dirname(path), { recursive: true }); fs.writeFileSync(path, body) }
cp.execFileSync = (file, args, options) => {
  const tool = args[args.indexOf('-m') + 1]
  if (!args.includes('-m') || tool === 'venv') return real(file, args, options)
  if (tool === 'playwright') return write(join(options.env.PLAYWRIGHT_BROWSERS_PATH, ${JSON.stringify(folder + '/' + shell)}), ${JSON.stringify(program)})
  const venv = dirname(dirname(file))
  const lib = process.platform === 'win32' ? 'Lib' : 'lib/' + fs.readdirSync(join(venv, 'lib')).find(name => name.startsWith('python3'))
  for (const [name, body] of Object.entries(packages)) if (name.startsWith('pip') === (tool === 'ensurepip')) write(join(venv, lib, 'site-packages', name), body)
}
require('node:module').syncBuiltinESMExports()
`)
  const base = execFileSync(resolve(python), ['-I', '-B', '-X', 'utf8', '-c',
    "import sys; sys.stdout.reconfigure(encoding='utf-8'); sys.stderr.reconfigure(encoding='utf-8'); print(sys._base_executable)"], { encoding: 'utf8' }).trim()
  const PATH = { setup: accountHome(space, bash, 'bin-setup', simulate), capture: accountHome(space, bash) }
  const script = (kind, path) => (project, args, options) => project.call(bash, [forward(join(copy, path)), '--project-root', project.root, ...args],
    { ...options, env: { PATH: PATH[kind] } })
  const [setup, teardown, shoot] = [script('setup', 'references/scripts/setup/setup_venv.sh'), script('setup', 'references/scripts/setup/teardown_venv.sh'),
    script('capture', 'skills/mock-capture/references/scripts/capture/run_via_job.sh')]

  function build(project) {
    const [, plan] = /^Plan digest: ([0-9a-f]{64})$/m.exec(setup(project, []).stdout)
    assert.match(setup(project, ['--python', base, '--allow-download', plan], { writes: true }).stdout, /^Ready /m)
  }
  // As a browser would: a page asks for the stylesheets and images that it names, and looks like them. wrong says for
  // a screen that its page cannot be rendered ('raise') or that the whole process ends there ('ends').
  function draw(project, wrong) {
    const found = {}
    for (const name of readdirSync(project.full('mocks')).filter(name => name.endsWith('.html'))) {
      const page = project.text('mocks/' + name), id = name.slice(0, -5)
      const targets = [...page.matchAll(/<(link|img)[^>]* (?:href|src)="([^"]+)"/g)].map(([, tag, to]) => ({ tag, url: new URL(to, 'http://mock.invalid/mocks/' + name) }))
      const seen = targets.map(({ url }) => url.pathname.slice(1)).filter(path => /^mocks\//.test(path) && project.exists(path)).map(project.sha)
      found[name] = { requests: targets.map(({ tag, url }) => ['GET', url.href, tag === 'link' ? 'stylesheet' : 'image', 'main']), png: 'PNG ' + digest([page, ...seen].join('\n')),
        ...(wrong[id] === 'raise' && { raise: { at: 'screenshot', message: 'broken' } }), ...(wrong[id] === 'ends' && { ends: true }) }
    }
    writeFileSync(pages, JSON.stringify(found))
  }
  // Returns the summary of a capture, and the outcome of each screen by its ID.
  function capture(project, ids, { status = 0, wrong = {}, replace = {} } = {}) {
    draw(project, wrong)
    const approvals = Object.entries(replace).flatMap(([id, values]) => ['--replace', id + '=' + values.join(':')])
    const { stdout, status: exit } = shoot(project, ['--task', project.task, ...ids.flatMap(id => ['--screen', id]), ...approvals], { status, writes: true })
    const summary = JSON.parse(stdout)
    assert.equal(summary.exitCode, exit, stdout)
    return { stdout, summary, ...Object.fromEntries((summary.screens ?? []).map(item => [item.screen, item])) }
  }
  return { build, capture, setup, teardown, shoot, base }
}

const page = (id, body) => `<!doctype html><html lang="ja"><meta charset="utf-8"><title>${id}</title>\n<link rel="stylesheet" href="css/site.css">\n${body}\n</html>\n`
// The sample with everything and an environment, with four screens whose mocks are recorded and none captured. All of
// them use the stylesheet, and S001_login a picture as well.
function prepared(folder) {
  const project = open(space.project('both', { folder }))
  project.write(css, 'p { color: #1f2937 }\n')
  project.write(logo, 'logo')
  project.write(html(S1), page(S1, '<img src="img/logo.png" alt=""><p>ログイン</p>'))
  for (const id of [S2, S3, S4]) project.write(html(id), page(id, '<p>' + id + '</p>'))
  for (const id of [S3, S4]) project.write(doc(id), '# ' + id + '\n\n架空の画面。\n')
  rmSync(project.full(png(S1)))
  project.apply('register', ...[S1, S2, S3, S4].flatMap(id => ['--screen', id + '=specs/login-screen.md']))
  for (const id of [S1, S2, S3, S4]) project.record(id, '--link')
  lab.build(project)
  project.commit('screens')
  return project
}
const entry = (project, id) => project.registry().screens.find(item => item.id === id)
const recordOf = (project, id, { recordSha256 }, ...more) => ['record', '--screen', id, '--capture', '--task', project.task, '--entry', recordSha256, ...more]
// Records a capture from its summary, as the skill does after a run.
const record = (project, id, outcome, ...more) => project.apply(...recordOf(project, id, outcome, ...more))
const edit = (project, path, text = '\n/* 変更 */\n') => project.write(path, project.text(path) + text)
const approval = ({ existingSha256, pngSha256 }) => [existingSha256, pngSha256]

const scenarios = [
  ['04', 'after a real capture: the files that it used, and the image itself', condition => {
    const project = prepared('撮影 04')
    condition('the record names the mock, the image and each local file with its SHA-256 (chapter 3)', () => {
      const shots = lab.capture(project, [S1, S2])
      for (const id of [S1, S2]) {
        assert.equal(shots[id].result, 'written')
        record(project, id, shots[id])
        assert.deepEqual(named.capture(entry(project, id).capture), { htmlSha256: project.sha(html(id)), pngSha256: project.sha(png(id)),
          resources: (id === S1 ? [css, logo] : [css]).map(path => ({ path, sha256: project.sha(path) })) })
        assert.equal(project.screen(id).state, words.unchanged, reasons(project.screen(id)))
      }
      assert.equal(lab.capture(project, [S1])[S1].result, 'unchanged')
    })
    condition('「CSS」, a picture, 「HTML」 and 「PNG」 on their own: the screens that used it, and no other', () => {
      for (const [path, word, ...ids] of [[css, words.capture, S1, S2], [logo, words.capture, S1], [html(S2), words.capture, S2], [png(S1), words.difference, S1]]) {
        project.altered({ [path]: project.text(path) + ' ' }, () => {
          for (const args of [[], ['--full']]) for (const screen of project.check(...args).screens) {
            if (ids.includes(screen.id)) assert.ok(says(screen, word, path), reasons(screen))
            else assert.equal(screen.state, words.unchanged, reasons(screen))
          }
        })
      }
    })
  }],

  ['05', 'the link to a new image, and an image that waits for its approval', condition => {
    const project = prepared('撮影 05')
    condition('「モック作成後に画像リンクだけを追記」, 「別の画面では未反映の設計変更も残す」', () => {
      edit(project, doc(S3), '\n入力エラーの文言を変えた。\n')
      const shots = lab.capture(project, [S2, S3])
      for (const id of [S2, S3]) {
        record(project, id, shots[id], '--link')
        assert.ok(project.text(doc(id)).includes(`](../assets/${id}.png)`))
      }
      assert.equal(project.screen(S2).state, words.unchanged, reasons(project.screen(S2)))
      assert.ok(says(project.screen(S3), words.documentChanged, doc(S3)), reasons(project.screen(S3)))
      project.commit('images')
    })
    const pending = `.agent/.local/work/${project.task}/capture-pending/${S2}`
    // A mock that changed, and its image: another one is there already, so it waits.
    function waiting(text) {
      edit(project, html(S2), `<!-- ${text} -->\n`)
      project.record(S2)
      // Chapter 2: 「旧画像があれば「再撮影候補」と表示される」
      assert.ok(says(project.screen(S2), words.capture, html(S2)), reasons(project.screen(S2)))
      const old = project.read(png(S2))
      const outcome = lab.capture(project, [S2], { status: 3 })[S2]
      assert.equal(outcome.result, 'confirm')
      assert.ok(project.read(png(S2)).equals(old), 'the image was replaced without an approval')
      return outcome
    }
    const approve = outcome => lab.capture(project, [S2], { replace: { [S2]: approval(outcome) } })[S2]
    // A capture of what is there now, and its record.
    function captureAgain() {
      project.record(S2)
      const outcome = lab.capture(project, [S2], { status: [0, 3] })[S2]
      record(project, S2, outcome.result === 'confirm' ? approve(outcome) : outcome)
      assert.equal(project.screen(S2).state, words.unchanged, reasons(project.screen(S2)))
    }
    condition('while it waits: the old image stays, both are kept with their inputs, and nothing is recorded or listed', () => {
      const before = entry(project, S2)
      const outcome = waiting('一度目')
      const kept = JSON.parse(project.text(pending + '.json'))
      assert.deepEqual([kept.task, kept.screen, kept.existingSha256, kept.pngSha256, kept.mockSha256, kept.resources],
        [project.task, S2, project.sha(png(S2)), project.sha(pending + '.png'), project.sha(html(S2)), [{ path: css, sha256: project.sha(css) }]])
      project.screens(recordOf(project, S2, outcome), { status: 1, says: /confirm/ })
      project.apply('refresh')
      assert.deepEqual(entry(project, S2).capture, before.capture)
      for (const path of [paths.index, paths.registry, doc(S2)]) assert.ok(!project.text(path).includes('capture-pending') && !project.text(path).includes(outcome.pngSha256))
      // Approved with nothing changed since: the image is the one of the present mock.
      const placed = approve(outcome)
      assert.deepEqual([placed.result, placed.inputs, project.sha(png(S2))], ['written', 'current', outcome.pngSha256])
      record(project, S2, placed)
      assert.equal(project.screen(S2).state, words.unchanged, reasons(project.screen(S2)))
    })
    condition('「画像の承認待ちに入力が変われば再撮影候補になる」: the mock, or a file that it uses', () => {
      for (const [i, path] of [html(S2), css].entries()) {
        const outcome = waiting('待つ間に変わる ' + i)
        const rendered = { htmlSha256: project.sha(html(S2)), pngSha256: outcome.pngSha256, resources: [{ path: css, sha256: project.sha(css) }] }
        edit(project, path, '\n')
        const placed = approve(outcome)
        assert.deepEqual([placed.inputs, project.sha(png(S2))], ['changed', outcome.pngSha256])
        record(project, S2, placed)
        // The record is the one of the rendering, not of what lies there now.
        assert.deepEqual(named.capture(entry(project, S2).capture), rendered)
        assert.ok(says(project.screen(S2), words.capture, path), reasons(project.screen(S2)))
        captureAgain()
      }
    })
    condition('「記録がなければ未照合とし、現在の HTML で撮影済みと推定しない」', () => {
      for (const [i, spoil] of [() => rmSync(project.full(pending + '.json')), () => project.write(pending + '.json', project.text(pending + '.json').replace(S2, S1))].entries()) {
        const outcome = waiting('記録のない画像 ' + i)
        spoil()
        const placed = approve(outcome)
        assert.equal(placed.inputs, 'unrecorded')
        record(project, S2, placed)
        assert.equal(entry(project, S2).capture, null)
        assert.ok(says(project.screen(S2), words.unverified, png(S2)), reasons(project.screen(S2)))
        captureAgain()
      }
    })
  }],

  ['06', 'a capture does not write through links', condition => {
    const project = prepared('撮影 06')
    const work = '.agent/.local/work/' + project.task
    for (const folder of ['specs/assets', work + '/capture-pending', work, 'specs', 'mocks']) condition('「ジャンクションを経由して書き込まない」: ' + folder, () => {
      // Another image is there, so an image that may not replace it goes to the folder of the waiting ones.
      project.write(png(S1), 'an older image')
      mkdirSync(project.full(work + '/capture-pending'), { recursive: true })
      const away = join(space.home, 'outside')
      renameSync(project.full(folder), away)
      symlinkSync(away, project.full(folder), win ? 'junction' : 'dir')
      const before = snapshot(away)
      try {
        const { summary } = lab.capture(project, [S1, S2], { status: folder.endsWith('pending') ? 1 : 2 })
        assert.ok(!(summary.screens ?? []).some(item => item.screen === S1 && item.result !== 'failed'), JSON.stringify(summary))
        assert.deepEqual(changed(before, snapshot(away)), [])
      } finally {
        unlinkSync(project.full(folder))
        renameSync(away, project.full(folder))
      }
      rmSync(project.full(png(S2)), { force: true })
    })
  }],

  ['08', 'several screens at once, of which some fail or wait', condition => {
    const project = prepared('撮影 08')
    project.write(png(S3), 'an older image')
    let shots
    condition('「既存画像あり、複数画面の部分失敗」: each result has its name, and only the first image is written', () => {
      const [old, registry] = [project.sha(png(S3)), project.text(paths.registry)]
      shots = lab.capture(project, [S1, S2, S3], { status: 1, wrong: { [S2]: 'raise' } })
      assert.deepEqual([S1, S2, S3].map(id => shots[id].result), ['written', 'failed', 'confirm'])
      assert.deepEqual([project.sha(png(S1)), project.exists(png(S2)), project.sha(png(S3))], [shots[S1].pngSha256, false, old])
      assert.equal(project.text(paths.registry), registry, 'a capture records nothing by itself')
    })
    condition('「成功画面だけを記録し、未実施・確認待ち・失敗を区別する」', () => {
      record(project, S1, shots[S1], '--link')
      for (const id of [S2, S3]) project.screens(recordOf(project, id, shots[id]), { status: 1 })
      assert.deepEqual(project.registry().screens.filter(item => item.capture).map(item => item.id), [S1])
      assert.equal(project.screen(S1).state, words.unchanged, reasons(project.screen(S1)))
      // Failed and never asked for: no image. The one that waits: the image that is there belongs to no record.
      for (const id of [S2, S4]) assert.ok(says(project.screen(id), words.noImage, png(id)), reasons(project.screen(id)))
      assert.ok(says(project.screen(S3), words.unverified, png(S3)), reasons(project.screen(S3)))
      const row = id => project.text(paths.index).split('\n').find(line => line.startsWith(`| ${id} |`))
      assert.ok(row(S1).includes(`/${S1}.png)`))
      for (const id of [S2, S4]) assert.ok(row(id).includes(words.noImage) && !row(id).includes('.png'), row(id))
      assert.ok(!project.text(paths.index).includes('capture-pending'))
      assert.equal(project.harness(['check', '--host', 'both']).screens.ok, true)
    })
    condition('「不許可の置換なし」: an approval of other images replaces nothing', () => {
      const old = project.sha(png(S3))
      for (const values of [[old, 'a'.repeat(64)], ['a'.repeat(64), shots[S3].pngSha256]]) {
        const { result, replaced } = lab.capture(project, [S3], { status: 3, replace: { [S3]: values } })[S3]
        assert.deepEqual([result, replaced, project.sha(png(S3))], ['confirm', false, old])
      }
    })
    condition('a capture that ends in between: what was done is not taken for recorded, the rest is not done', () => {
      edit(project, html(S4), '<!-- 中断 -->\n')
      const { summary } = lab.capture(project, [S4, S2], { status: 2, wrong: { [S2]: 'ends' } })
      assert.deepEqual([summary.error, summary.screens], ['capture', undefined])
      assert.ok(project.exists(png(S4)) && !project.exists(png(S2)))
      assert.ok(says(project.screen(S4), words.unverified, png(S4)), reasons(project.screen(S4)))
      assert.ok(says(project.screen(S2), words.noImage, png(S2)))
    })
    condition('「外部参照」: stopped and counted, neither named nor recorded', () => {
      project.write(html(S2), page(S2, `<img src="${outside}" alt=""><p>外部の画像</p>`))
      const { stdout, ...found } = lab.capture(project, [S2])
      assert.deepEqual([found[S2].result, found[S2].blocked], ['written', 1])
      record(project, S2, found[S2])
      assert.deepEqual(entry(project, S2).capture.resources.map(item => item.path), [css])
      for (const text of [stdout, project.text(paths.registry), project.text(paths.index)]) assert.ok(!text.includes('example.invalid'))
    })
    condition('「機密情報」: the output and the log do not repeat what a mock says', () => {
      const secret = 'himitsu-' + 'k3y'.repeat(6)
      edit(project, html(S4), `<p>password: ${secret}</p>\n`)
      edit(project, css, `/* ${secret} */\n`)
      const { stdout } = lab.capture(project, [S4, S2], { status: 1, wrong: { [S2]: 'raise' } })
      for (const text of [stdout, project.text(`.agent/.local/work/${project.task}/capture-log.jsonl`)]) assert.ok(!text.includes(secret), 'the value was printed')
    })
    condition('「所有不一致」: a copied project has no environment of its own, and the copy is neither used nor removed', () => {
      const copy = open({ ...project, root: join(space.home, '撮影 08 写し'), read: path => readFileSync(join(space.home, '撮影 08 写し', path)) })
      cpSync(project.root, copy.root, { recursive: true, verbatimSymlinks: true })
      const args = ['--task', project.task, '--screen', S1]
      assert.equal(JSON.parse(lab.shoot(copy, args, { status: 2 }).stdout).error, 'environment')
      lab.setup(copy, ['--python', lab.base, '--allow-download', 'a'.repeat(64)], { status: 1, says: /Preserved/ })
      lab.teardown(copy, ['--apply'], { status: 1, says: /Refusing/ })
      assert.ok(existsSync(join(copy.root, environment, 'owner.json')))
      // The original is still the user's own, and is removed only when that is asked for.
      assert.equal(lab.capture(project, [S1], { status: [0, 3] })[S1].screen, S1)
      lab.teardown(project, [])
      lab.teardown(project, ['--apply'], { writes: true })
      assert.ok(!project.exists(environment))
    })
  }]
]

if (wanted.length) {
  space = workspace('acceptance-capture-')
  open = entrances(space, bash)
  lab = laboratory()
}
try { await report(scenarios, [python, bash], wanted) } finally {
  if (space) rmSync(space.home, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })
}
