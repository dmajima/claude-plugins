// 固定したブラウザの見直しの期限と、撮影の回帰試験の記録（capture-regression.json）。
// No browser starts here: capture_network.py is run by hand on Windows and Linux, and its RECORD lines are kept in
// capture-regression.json. The record is self-reported: it says what was run, not that it is true. Synthetic records show
// what is accepted, whatever the real record holds.
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { appendFileSync, cpSync, readFileSync, writeFileSync } from 'node:fs'
import { basename, join } from 'node:path'
import { test } from 'node:test'
import { plugin, sandbox } from './support/place.mjs'

const requirements = 'scripts/setup/requirements.txt'
const browsersFile = 'scripts/setup/browsers.json'
const scripts = 'skills/mock-capture/scripts/capture/'
const regression = join(import.meta.dirname, 'capture_network.py')
const recorded = JSON.parse(readFileSync(join(import.meta.dirname, 'capture-regression.json'), 'utf8')).runs
// A run counts only while these six files are the ones it ran with: five of the plugin and the regression script
// itself, so that a weaker script does not keep an older run valid.
const bound = (dir, script) => ({
  requirementsSha256: join(dir, requirements),
  browsersSha256: join(dir, browsersFile),
  captureSha256: join(dir, scripts + 'capture.py'),
  launcherSha256: join(dir, scripts + 'launch.mjs'),
  wrapperSha256: join(dir, scripts + 'run_via_job.sh'),
  regressionSha256: script
})
// What platform.machine() says in the two environments with a recorded browser.
const machines = { 'win32-x64': 'AMD64', 'linux-x64': 'x86_64' }
const environments = Object.keys(machines)

const text = (dir, file) => readFileSync(join(dir, file), 'utf8')
const digest = file => createHash('sha256').update(readFileSync(file)).digest('hex')
const current = (dir, script) =>
  Object.fromEntries(Object.entries(bound(dir, script)).map(([key, file]) => [key, digest(file)]))
const reviewDate = dir => /^# 見直しの期限: (\d{4}-\d{2}-\d{2})$/m.exec(text(dir, requirements))?.[1]
const pinned = dir => /^playwright==([0-9A-Za-z.]+)/m.exec(text(dir, requirements))?.[1]

// The pinned browser ages. Past the review date the pins have to be reviewed.
function reviewProblem(dir, today) {
  const date = reviewDate(dir)
  if (!date) return requirements + ' has no line "# 見直しの期限: YYYY-MM-DD". Restore it'
  if (today > date) return 'the review date ' + date + ' of the pinned browser has passed. Check the latest stable ' +
    'Playwright and Chromium and their known vulnerabilities, update the pins and the date as the first lines of ' +
    requirements + ' describe, and run the browser regression again'
}

// One line for each environment whose last run of the current files does not count.
function recordProblems(dir, runs, script = regression) {
  const files = Object.entries(current(dir, script))
  const browsers = JSON.parse(text(dir, browsersFile))
  const playwright = pinned(dir)
  return environments.flatMap(environment => {
    // Runs are appended, so a later failure of the same files outweighs an earlier pass.
    const run = runs.filter(one => one.environment === environment && files.every(([key, value]) => one[key] === value)).at(-1)
    if (!run) return [environment + ': no run of the current ' +
      Object.values(bound(dir, script)).map(file => basename(file)).join(', ') + ' is recorded']
    const wrong = [
      run.result !== 'PASS' && 'result is ' + run.result,
      run.mode !== 'project' && 'mode is ' + run.mode + ', not project (--project-root and --bash)',
      run.machine !== machines[environment] && 'machine is ' + run.machine + ', not ' + machines[environment],
      run.playwright !== playwright && 'playwright is ' + run.playwright + ', not the pinned ' + playwright,
      run.chromium !== browsers.chromium && 'chromium is ' + run.chromium + ', not ' + browsers.chromium,
      run.browserTree !== browsers.environments[environment].sha256 && 'browserTree is not the digest in browsers.json',
      !(typeof run.vulnerabilities === 'string' && run.vulnerabilities.trim()) && 'there is no "vulnerabilities" note'
    ].filter(Boolean)
    return wrong.length ? [environment + ': the last run of the current files does not count: ' + wrong.join('; ')] : []
  })
}

const howTo = 'On each environment named above, build a capture environment in a throwaway Git repository, run ' +
  'capture_network.py there with --project-root and --bash (its first lines show how), and append its RECORD line with ' +
  'a "vulnerabilities" note to the runs of capture-regression.json'

const browsers = JSON.parse(text(plugin, browsersFile))
const good = environment => ({ ...current(plugin, regression), environment, result: 'PASS', mode: 'project',
  machine: machines[environment], playwright: pinned(plugin), chromium: browsers.chromium,
  browserTree: browsers.environments[environment].sha256, vulnerabilities: 'checked' })
const rejected = runs => recordProblems(plugin, runs).map(line => line.slice(0, line.indexOf(':')))

test('記録は、環境ごとに、6 つのファイル・版・方法・機械がそろった最後の実行だけを数える', () => {
  assert.deepEqual(recordProblems(plugin, environments.map(good)), [])
  assert.deepEqual(rejected([]), environments)
  for (const environment of environments) {
    const other = environments.find(name => name !== environment)
    // Each requirement on its own, and a run bound to other files.
    const changes = [{ result: 'FAIL' }, { mode: 'venv' }, { machine: 'ARM64' }, { machine: machines[other] },
      { playwright: '0.0.0' }, { chromium: '0.0.0.0' }, { browserTree: '0'.repeat(64) }, { browserTree: null },
      { vulnerabilities: ' ' }, { vulnerabilities: undefined },
      ...Object.keys(bound(plugin, regression)).map(key => ({ [key]: '0'.repeat(64) }))]
    for (const change of changes) {
      assert.deepEqual(rejected([{ ...good(environment), ...change }, good(other)]), [environment], JSON.stringify(change))
    }
    const failed = { ...good(environment), result: 'FAIL' }
    assert.deepEqual(rejected([good(environment), good(other), failed]), [environment], 'a later failure')
    assert.deepEqual(rejected([failed, good(environment), good(other)]), [], 'a later pass')
    assert.deepEqual(rejected([good(environment), good(other), { ...failed, captureSha256: '0'.repeat(64) }]), [],
      'a later run of other files')
  }
})

test('どれかのファイルを変えると、前の実行は数えなくなる。見直しの期限は、その日まで有効', () => {
  const home = sandbox('capture-record-')
  // A change to any of the six files makes the runs of the old ones stale. The script is changed in a copy.
  const copy = join(home, 'changed')
  cpSync(plugin, copy, { recursive: true })
  const script = join(home, 'capture_network.py')
  cpSync(regression, script)
  for (const file of Object.values(bound(copy, script))) {
    const original = readFileSync(file)
    appendFileSync(file, '\n')
    assert.equal(recordProblems(copy, environments.map(good), script).length, environments.length, file)
    writeFileSync(file, original)
  }
  // The review date itself still counts; the day after it does not, nor a missing date.
  const date = reviewDate(plugin)
  assert.ok(date, 'requirements.txt has no review date')
  assert.equal(reviewProblem(plugin, date), undefined)
  assert.ok(reviewProblem(plugin, new Date(Date.parse(date) + 86400000).toISOString().slice(0, 10)))
  writeFileSync(join(copy, requirements), text(copy, requirements).replace('# 見直しの期限: ', '# 見直しの目安: '))
  assert.ok(reviewProblem(copy, date))
})

test('固定した部品の見直しの期限を過ぎていない', () => assert.equal(reviewProblem(plugin, new Date().toISOString().slice(0, 10)), undefined))

// The launcher finds the setup scripts from its own place, which is the only line that differs from the recorded one.
test('記録のある実行と、今の配布物の違いは、入口が部品を探す 1 行だけ', () => {
  const now = current(plugin, regression)
  const moved = text(plugin, scripts + 'launch.mjs').replace("join(here, '../../../../scripts/setup')", () => "join(here, '../../../../../references/" + "scripts/setup')")
  const launcherSha256 = createHash('sha256').update(moved).digest('hex')
  for (const environment of environments) {
    const run = recorded.filter(one => one.environment === environment).at(-1)
    for (const key of ['requirementsSha256', 'browsersSha256', 'captureSha256', 'wrapperSha256']) assert.equal(now[key], run[key], environment + ' ' + key)
    assert.deepEqual([launcherSha256, run.result, run.mode], [run.launcherSha256, 'PASS', 'project'], environment)
  }
})

test('今の配布物で行った、回帰試験の記録がある', { todo: '実際のブラウザでの回帰試験を、この配布物で Windows と Linux でやり直す（約 500 MB の取得が要る）' }, () => {
  const problems = recordProblems(plugin, recorded)
  assert.deepEqual(problems, [], problems.join('\n') + '\n' + howTo)
})
