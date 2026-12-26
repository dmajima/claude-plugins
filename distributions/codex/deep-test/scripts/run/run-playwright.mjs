// Playwright Test の実走の入口。ログインを伴う試験では、トレース・HTML レポート・動画・標準出力・失敗時の記録に、
// 入力したパスワードとログイン状態が入る。生の出力は、ログイン状態と同じ扱いの置き場にだけ書かせ、証跡には、選んだ項目だけの
// 結果（JSON）と画面の画像を写す。終わったら、生の出力と、残ったログイン状態を消す。
//   node run-playwright.mjs check   --sut <SUT> --target <slug> --task <作業 ID> [--role <ロール> ...] [--also <既存の保存先のファイル> ...]
//   node run-playwright.mjs run     --sut <SUT> --target <slug> --task <作業 ID> --evidence <証跡のフォルダ>
//                                   [--timeout-sec <秒>] [--keep-trace] -- <playwright test に渡す引数>
//   node run-playwright.mjs discard --sut <SUT> --target <slug> --task <作業 ID>
import { spawn, spawnSync } from 'node:child_process'
import { chmodSync, closeSync, existsSync, lstatSync, mkdirSync, openSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { basename, delimiter, dirname, extname, isAbsolute, join, relative, resolve, sep } from 'node:path'
import { fileURLToPath } from 'node:url'
import { parseArgs } from 'node:util'
import { area, gitEnvironment, openProject, refuseNested } from '../_shared/work/repository.mjs'
import { openStore } from '../_shared/work/storage.mjs'
import { localPath } from './local-path.mjs'
import { brief, collect, judge } from './playwright-result.mjs'
import { learn, veil } from './secret-values.mjs'

const windows = process.platform === 'win32'
const here = dirname(fileURLToPath(import.meta.url))
const home = `${area}/plugins/deep-test`
// 終了コード。playwright-test.md 2.2 の表と合わせる。
const codes = { passed: 0, failed: 1, 'not-run': 2, 'timed-out': 3, refused: 4, usage: 64, 'not-installed': 69 }

class Usage extends Error {}
const need = (ok, message) => { if (!ok) throw new Usage(message) }

// --- 置き場 --------------------------------------------------------------------------------------------------

// SUT のリポジトリと、その中の 2 つの置き場。auth はログイン状態（書くのは生成したテストコード）、raw は実行の生の出力。
// 途中にリンク・別のリポジトリ・追跡済みのファイルがあれば、理由コードの付いた例外で止まる。
function locate({ sut, target, task, role = ['user'] }) {
  need(sut && isAbsolute(sut) && lstatSync(sut, { throwIfNoEntry: false })?.isDirectory(), '--sut には、SUT のプロジェクトルートを絶対パスで指定してください')
  need(/^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$/.test(target ?? ''), '--target には、対象の slug を指定してください')
  need(task === 'manual' || /^\d{8}_(?!00)\d{2}_[\p{L}\p{N}][\p{L}\p{N}._-]{0,79}$/u.test(task ?? '') && !task.endsWith('.') && task === task.normalize('NFC'), '--task には、作業 ID を指定してください')
  need(role.every(name => /^[\p{L}\p{N}][\p{L}\p{N}_-]{0,39}$/u.test(name)), '--role には、ロールの名前を指定してください')
  const folder = realpathSync.native(resolve(sut))
  const hasGit = path => Boolean(lstatSync(join(path, '.git'), { throwIfNoEntry: false }))
  let root = folder
  while (!hasGit(root) && dirname(root) !== root) root = dirname(root)
  const repository = hasGit(root) ? openProject(root, 'plugins') : null
  if (!repository) root = folder
  const files = repository?.files ?? openStore(root)
  const places = { auth: `${home}/auth/${target}/${task}`, raw: `${home}/raw/${target}/${task}` }
  // 実際に書くもの。output/x は、テストごとのフォルダ。
  const written = [...role.map(name => `${places.auth}/${name}.json`), ...['output.txt', 'result.json', 'notes.json', 'output/x/trace.zip', 'output/x/error-context.md', 'output/x/test-failed-1.png'].map(name => `${places.raw}/${name}`)]
  for (const place of Object.values(places)) {
    const names = place.split('/')
    for (let depth = home.split('/').length; depth <= names.length; depth++) refuseNested(files, names.slice(0, depth).join('/'))
  }
  for (const file of written) files.stat(file)
  // 一部だけを除外した案件と、一部だけ除外を取り消した案件があるので、書くフォルダと、その中に書くファイルの両方で確かめる。Git の外では null。
  const ignored = repository ? repository.ignored(...Object.values(places).map(place => `${place}/`), ...written) : null
  return { folder, root, repository, files, places, ignored }
}

const at = ({ root }, place) => join(root, ...place.split('/'))

// 既存の基盤が別の場所に保存しているときの、そのファイルの状態。中身は読まない。
function elsewhere({ folder, root, repository, files }, file) {
  need(repository, '--also は、Git の管理下にある SUT でだけ使えます')
  const exists = Boolean(files.stat(file)), inner = relative(root, folder).split(sep).join('/')
  // 起点を SUT のフォルダと取り違えると、追跡済みのファイルも「無い」と見えるので、続けずに正しい書き方を伝える。
  need(exists || !inner || !files.stat(`${inner}/${file}`), `--also には、Git のルートからの相対パス（${inner}/${file}）を指定してください`)
  const ignored = repository.ignored(file)
  const { status, stdout, stderr } = spawnSync('git', ['--no-optional-locks', '-C', root, '-c', 'core.fsmonitor=false', 'ls-files', '-z', '--', `:(top,icase,literal)${file}`],
    { cwd: here, env: gitEnvironment(), encoding: 'utf8', windowsHide: true, timeout: 30_000 })
  // 索引を読み切れないと、git は誤りを書き、足りない一覧を返したまま 0 で終わることがある。
  if (status !== 0 || /^(?:error|fatal|BUG): /m.test(stderr)) throw Error('git で、既存の保存先の状態を確かめられません')
  return { file, exists, ignored, tracked: Boolean(stdout) }
}

// この作業の分だけを消す。リンクの先には進まない。
function discard(site, names = Object.keys(site.places)) {
  const removed = [], left = []
  for (const place of names.map(name => site.places[name])) {
    if (!site.files.stat(place)) continue
    try { rmSync(at(site, place), { recursive: true, force: true, maxRetries: 10, retryDelay: 100 }) } catch { /* 残ったかを、下で見る */ }
    ;(existsSync(at(site, place)) ? left : removed).push(place)
  }
  return { removed, left }
}

// --- 起動 ----------------------------------------------------------------------------------------------------

// SUT に入っているランナー。無ければ null。npx は、無いときに取得先へ接続するので使わない。
function runner(folder) {
  const { resolve: find } = createRequire(join(folder, 'package.json'))
  for (const name of ['@playwright/test/package.json', 'playwright/package.json']) {
    try {
      const cli = join(dirname(find(name)), 'cli.js')
      if (existsSync(cli)) return cli
    } catch { /* 次の名前を見る */ }
  }
  return null
}

// 子と、その子孫を止める。Windows 以外では、子をグループの先頭にして起こし、グループごと止める。
function stop(child, signal = 'SIGKILL') {
  if (windows) return void spawnSync(join(process.env.SystemRoot ?? 'C:\\Windows', 'System32/taskkill.exe'), ['/PID', String(child.pid), '/T', '/F'], { windowsHide: true, stdio: 'ignore' })
  try { process.kill(-child.pid, signal) } catch { /* もう終わっている */ }
}

// npx と同じに、対象の node_modules/.bin にある道具を、名前だけで呼べるようにする（設定の webServer の命令など）。
function searchPath(folder, root) {
  const name = Object.keys(process.env).find(key => key.toUpperCase() === 'PATH') ?? 'PATH', places = [folder]
  while (places.at(-1) !== root && dirname(places.at(-1)) !== places.at(-1)) places.push(dirname(places.at(-1)))
  return { [name]: [...places.map(place => join(place, 'node_modules/.bin')), process.env[name]].filter(Boolean).join(delimiter) }
}

// 標準出力とエラー出力には、失敗の経過として入力した値が出るので、画面に出さず、生の出力の置き場に書く。
function start(cli, args, { folder, root, raw, task, seconds, children }) {
  const log = openSync(join(raw, 'output.txt'), 'wx', 0o600), result = join(raw, 'result.json'), notes = join(here, 'playwright-notes.mjs')
  // レポーターの並びは , で区切るので、場所に , が入るときは、環境変数で渡す。環境に元からある指定は、使わない。
  const listed = !notes.includes(',')
  const child = spawn(process.execPath, [cli, 'test', ...args, `--reporter=json${listed ? `,${notes}` : ''}`], {
    cwd: folder, windowsHide: true, detached: !windows, stdio: ['ignore', log, log],
    env: {
      ...process.env, ...searchPath(folder, root), PW_TEST_REPORTER: listed ? undefined : notes, DEEP_TEST_TASK: task, DEEP_TEST_NOTES: join(raw, 'notes.json'),
      PLAYWRIGHT_JSON_OUTPUT_FILE: result, PLAYWRIGHT_JSON_OUTPUT_NAME: result, PLAYWRIGHT_HTML_OPEN: 'never', NoDefaultCurrentDirectoryInExePath: '1'
    }
  })
  children.add(child)
  return new Promise((done, fail) => {
    let late = false, timer = setTimeout(() => {
      late = true
      // 端末の Ctrl+C と同じ合図で、ブラウザと画面のサーバーを閉じさせる。閉じ終わらなければ、残りごと止める。
      stop(child, 'SIGINT')
      timer = setTimeout(stop, 5000, child)
    }, seconds * 1000)
    const end = action => { clearTimeout(timer); if (late) stop(child); children.delete(child); closeSync(log); action() }
    child.on('error', error => end(() => fail(error)))
    child.on('exit', () => end(() => done(late)))
  })
}

// --- 証跡 ----------------------------------------------------------------------------------------------------

function evidencePlace(given) {
  const hint = '--evidence には、evidence/<run_id>/<case_id> を絶対パスで指定してください'
  need(given && isAbsolute(given), hint)
  const place = localPath(given)
  const [name, run, top] = [place, dirname(place), dirname(dirname(place))].map(path => basename(path))
  need(top === 'evidence' && /^R\d{8}-\d{6}$/.test(run) && /^TC-[A-Z]+-\d{3,}$/.test(name), hint)
  return place
}

// 同じ名前があれば、番号を付けて残す。返すのは、実績に書く形（evidence/ からの相対）。
function save(place, name, data) {
  const extension = extname(name), stem = name.slice(0, -extension.length)
  for (let n = 1; ; n++) {
    const file = `${stem}${n > 1 ? `-${n}` : ''}${extension}`
    try { writeFileSync(join(place, file), data, { flag: 'wx' }) } catch (error) {
      if (error.code === 'EEXIST' && n < 100) continue
      throw error
    }
    return ['evidence', basename(dirname(place)), basename(place), file].join('/')
  }
}

// テストに添付された画面の画像。生の出力の中のファイルか、結果に埋め込まれたもので、画像として読めるものだけ。
const isImage = data => data.subarray(0, 8).equals(Buffer.from('89504e470d0a1a0a', 'hex')) || data.subarray(0, 3).equals(Buffer.from('ffd8ff', 'hex'))
function images(tests, raw) {
  const top = realpathSync.native(raw) + sep
  const inside = path => isAbsolute(path) && lstatSync(path, { throwIfNoEntry: false })?.isFile() && realpathSync.native(path).startsWith(top)
  const found = new Map(tests.flatMap(test => test.images).map(({ path, body }) => [path ?? body, path ? inside(path) && readFileSync(path) : Buffer.from(body, 'base64')]))
  return [...found.values()].filter(data => data && isImage(data)).map(data => [data[0] === 0xff ? '.jpg' : '.png', data])
}

// 結果の JSON ができなかったときの誤り。標準出力のうち、誤りの文から先だけを使う（その前には、対象のコードが書いた物が混ざる）。
function outputError(raw) {
  const text = readFileSync(join(raw, 'output.txt'), 'utf8'), at = text.search(/^.*\b\w*Error\b.*$/m)
  return at < 0 ? text : text.slice(at)
}

// 控えには秘密の値があるので、読んだらすぐに消す。
function takeNotes(raw) {
  const file = join(raw, 'notes.json')
  try { return JSON.parse(readFileSync(file, 'utf8')) } catch { return { values: [], running: [] } /* テストを始める前に止まった */ } finally { rmSync(file, { force: true }) }
}

function report({ late, seconds, args, raw, evidence, folder }) {
  const notes = takeNotes(raw)
  learn(notes.values)
  let told = null
  try { told = JSON.parse(readFileSync(join(raw, 'result.json'), 'utf8')) } catch { /* 設定の誤りと時間切れでは、できていない */ }
  const tests = told ? collect(told, folder) : []
  const { outcome, counts, support } = judge(tests, args)
  const errors = (told ? (told.errors ?? []).map(item => item.message) : late ? [] : [outputError(raw)]).map(text => brief(text, folder)).filter(Boolean)
  const plain = list => list.map(({ images: _, ...test }) => test)
  const result = {
    outcome: late ? 'timed-out' : outcome, counts,
    ...(late && { message: `${seconds} 秒で終わらなかったので止めました`, running: notes.running.map(test => ({ ...test, title: veil(test.title) })) }),
    ...(errors.length && { errors }), ...(support.length && { support: plain(support) })
  }
  mkdirSync(evidence, { recursive: true })
  localPath(evidence)
  const saved = [save(evidence, '80_playwright-result.json', JSON.stringify({ tool: `Playwright Test ${told?.config?.version ?? ''}`.trim(), startedAt: told?.stats?.startTime ?? null, args: args.map(veil), ...result, tests: plain(tests) }, null, 2) + '\n')]
  for (const [extension, data] of images(tests, raw)) saved.push(save(evidence, `81_screenshot${extension}`, data))
  const shown = plain(tests.filter(test => test.status !== 'passed' && !support.includes(test))).slice(0, 20)
  return { ...result, ...(shown.length && { tests: shown }), evidence: saved }
}

// --- 操作 ----------------------------------------------------------------------------------------------------

async function run(options, args) {
  const reserved = args.find(arg => /^--(?:reporter|output|trace|ui|ui-host|ui-port|debug|last-failed-file)(?:=|$)/.test(arg))
  need(!reserved, `${reserved} は渡せません。生の出力の種類と置き場は、このスクリプトが決めます`)
  const seconds = Number(options['timeout-sec'] ?? 120)
  need(Number.isInteger(seconds) && seconds > 0 && seconds <= 86400, '--timeout-sec には、秒数を整数で指定してください')
  const evidence = evidencePlace(options.evidence), site = locate(options), { folder, ignored } = site
  const cli = runner(folder)
  if (!cli) return { outcome: 'not-installed', message: 'SUT に Playwright Test（@playwright/test）が入っていません', ignored }

  // 前の実行が途中で止まって残した分は、始める前に消す。
  const { left } = discard(site)
  if (left.length) return { outcome: 'refused', message: '前の実行が残した物を消せません', left, ignored }
  site.files.folder(site.places.raw)
  const raw = at(site, site.places.raw), keep = options['keep-trace']
  if (!windows) chmodSync(raw, 0o700)

  const children = new Set(), signals = { SIGINT: 130, SIGTERM: 143, SIGHUP: 129 }
  const interrupted = signal => { for (const child of children) stop(child); discard(site); process.exit(signals[signal]) }
  for (const signal of Object.keys(signals)) process.on(signal, interrupted)
  let answer
  try {
    const late = await start(cli, [...args, `--trace=${keep ? 'retain-on-failure' : 'off'}`, `--output=${join(raw, 'output')}`], { folder, root: site.root, raw, task: options.task, seconds, children })
    answer = report({ late, seconds, args, raw, evidence, folder })
  } finally {
    // トレースを頼まれたときだけ、生の出力を残す。ログイン状態は、どちらでも残さない。
    const after = discard(site, keep && answer ? ['auth'] : undefined)
    if (answer) Object.assign(answer, { ignored }, keep && { kept: site.places.raw }, after.left.length && { left: after.left })
    for (const signal of Object.keys(signals)) process.off(signal, interrupted)
  }
  return answer
}

function check(options) {
  const site = locate(options), also = options.also?.map(file => elsewhere(site, file))
  return { ok: !also?.some(file => file.tracked), ignored: site.ignored, places: site.places, ...(also && { also }) }
}

function clean(options) {
  const { removed, left } = discard(locate(options))
  return { ok: !left.length, removed, left }
}

const text = { type: 'string' }, texts = { type: 'string', multiple: true }, site = { sut: text, target: text, task: text }
const actions = {
  check: [check, { ...site, role: texts, also: texts }],
  run: [run, { ...site, evidence: text, 'timeout-sec': text, 'keep-trace': { type: 'boolean' } }],
  discard: [clean, site]
}

async function main([name, ...given]) {
  need(Object.hasOwn(actions, name ?? ''), 'check・run・discard のどれかを指定してください')
  const [action, options] = actions[name], cut = given.indexOf('--')
  need(name === 'run' || cut < 0, 'テストの引数は、run にだけ渡せます')
  let values
  try { ({ values } = parseArgs({ args: cut < 0 ? given : given.slice(0, cut), options })) } catch (error) { throw new Usage(error.message) }
  const answer = await action(values, cut < 0 ? [] : given.slice(cut + 1))
  console.log(JSON.stringify(answer, null, 2))
  return answer.outcome ? codes[answer.outcome] : answer.ok ? 0 : codes.refused
}

try { process.exitCode = await main(process.argv.slice(2)) } catch (error) {
  const usage = error instanceof Usage
  console.log(JSON.stringify({ ok: false, reason: usage ? 'USAGE' : error.reason ?? 'FAILED', message: veil(error.message) }, null, 2))
  process.exitCode = usage ? codes.usage : codes.refused
}
