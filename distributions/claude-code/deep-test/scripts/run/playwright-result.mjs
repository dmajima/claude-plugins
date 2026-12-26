// Playwright Test の結果（JSON）から、証跡に残してよい項目だけを選ぶ。JSON にも、失敗の経過として、入力した値がそのまま入る。
import { homedir } from 'node:os'
import { stripVTControlCharacters } from 'node:util'
import { veil } from './secret-values.mjs'

// 誤りの文は、要点だけを残す。操作の経過（入力した値が入る）、コードの抜粋、呼び出しの経路の前で切り、SUT とホームの場所は外す。
const detail = /^\s*(?:Call log:|=+ logs =+|(?:>\s*)?\d+ \||at )/
export function brief(message, folder) {
  const lines = stripVTControlCharacters(String(message ?? '')).trim().split(/\r?\n/)
  const end = lines.findIndex((line, i) => i > 0 && detail.test(line))
  let text = (end < 0 ? lines : lines.slice(0, end)).join('\n').trim()
  for (const [path, short, inside] of [[folder, '.', ''], [homedir(), '~', '~/']]) {
    if (path.length > 3) for (const form of [path, path.replaceAll('\\', '/')]) text = text.replaceAll(`${form}\\`, inside).replaceAll(`${form}/`, inside).replaceAll(form, short)
  }
  return veil(text).slice(0, 2000)
}

const statuses = { expected: 'passed', unexpected: 'failed', flaky: 'flaky', skipped: 'skipped' }

// テストごとの結果。images は、画面の画像の場所か中身（証跡へ写すために使い、結果には残さない）。
export function collect(report, folder) {
  const tests = []
  const visit = (suite, titles) => {
    for (const spec of suite.specs ?? []) for (const test of spec.tests ?? []) {
      const results = test.results ?? []
      const reason = (test.annotations ?? []).map(item => item.description).filter(Boolean).join('、')
      const errors = (results.at(-1)?.errors ?? []).map(item => brief(item.message, folder)).filter(Boolean)
      tests.push({
        file: spec.file, line: spec.line, title: veil([...titles, spec.title].join(' › ')), project: test.projectName,
        // 前提のテストの失敗で 1 度も動かなかったものと、途中で止められたものも、skipped になる。test.skip と区別する。
        status: test.status === 'skipped' && (!results.length || results.at(-1).status === 'interrupted') ? 'not-run' : statuses[test.status] ?? 'failed',
        durationMs: Math.round(results.reduce((sum, item) => sum + (item.duration ?? 0), 0)), attempts: results.length,
        ...(reason && { reason: veil(reason) }), ...(errors.length && { errors }),
        images: results.flatMap(item => item.attachments ?? []).filter(item => /^image\/(?:png|jpeg)$/.test(item.contentType) && (item.path || item.body))
      })
    }
    for (const inner of suite.suites ?? []) visit(inner, inner.title && inner.title !== inner.file ? [...titles, inner.title] : titles)
  }
  for (const suite of report.suites ?? []) visit(suite, [])
  return tests
}

// 頼まれたプロジェクトのテストだけで判定する。準備（ログイン）と片付けの失敗は、support として別に伝える。
export function judge(tests, args) {
  const asked = []
  for (let i = 0; i < args.length; i++) {
    if (args[i].startsWith('--project=')) asked.push(args[i].slice(10))
    // 空白で区切ると、次のオプションまでの全てがプロジェクトの名前になる。
    else if (args[i] === '--project') while (i + 1 < args.length && !/^-./.test(args[i + 1])) asked.push(args[++i])
  }
  const shapes = asked.map(name => new RegExp(`^${name.split('*').map(part => part.replace(/[.+?^${}()|[\]\\]/g, '\\$&')).join('.*')}$`, 'i'))
  const main = asked.length ? tests.filter(test => shapes.some(shape => shape.test(test.project))) : tests
  const of = status => main.filter(test => test.status === status)
  const failed = of('failed'), idle = of('not-run')
  const counts = { passed: of('passed').length, failed: failed.length, flaky: of('flaky').length, skipped: of('skipped').length, notRun: idle.length }
  // 動かなかったテストがあれば、前提のテストで止まっている。ただし、頼んだプロジェクトに不合格があれば、そちらを先に伝える（準備の
  // 失敗で片方が動かなくても、もう片方が見つけた欠陥を隠さない）。プロジェクトを頼まれていないときは、準備の失敗と区別できないので、
  // 動かなかったテストと同じプロジェクトの不合格だけを見る。
  const blocked = idle.length && !(asked.length ? failed.length : failed.some(test => idle.some(other => other.project === test.project)))
  // ブラウザが入っていないときは、どのテストも同じ誤りで落ちる。対象の不合格ではない。
  const absent = tests.some(test => test.errors?.some(text => text.includes("Executable doesn't exist at")))
  const outcome = absent ? 'not-installed' : blocked || !(counts.passed + counts.failed + counts.flaky) ? 'not-run' : counts.failed ? 'failed' : 'passed'
  return { outcome, counts, support: tests.filter(test => !main.includes(test) && test.status === 'failed') }
}
