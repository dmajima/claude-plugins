// Playwright Test の結果（JSON）から、証跡に残してよい項目だけを選ぶ。JSON にも、失敗の経過として、入力した値がそのまま入る。
import { homedir } from 'node:os'
import { stripVTControlCharacters } from 'node:util'
import { typedValues } from './private-files.mjs'

// 環境変数で渡した秘密の値と、形で分かる値。結果に写す文では、値の全体を伏せる。
const secretName = /(?:^|_)(?:PASS(?:WORD|WD|PHRASE)?|PW|SECRET|TOKEN|(?:API)?KEY|CREDENTIALS?|COOKIE|SESSION)(?:_|$)|_PWD(?:_|$)/i
const accountName = /(?:^|_)(?:USER(?:NAME|ID)?|LOGIN|ACCOUNT|E?MAIL)(?:_|$)/i
const known = Object.entries(process.env)
  .filter(([name, value]) => value.length >= 4 && (secretName.test(name) || accountName.test(name) && value.includes('@')))
  .map(([, value]) => value).sort((a, b) => b.length - a.length)
  // 短い値は、ほかの語の一部まで伏せないように、単独で現れたものだけを伏せる。
  .map(value => new RegExp(value.length < 8 ? `(?<!\\w)${RegExp.escape(value)}(?!\\w)` : RegExp.escape(value), 'g'))
const shapes = [
  ...typedValues.map(shape => new RegExp(shape, `${shape.flags}g`)),
  /(\b(?:Bearer|Basic)\s+)[\w.~+/=-]{8,}/gi, /()\beyJ[\w-]{8,}\.[\w-]{8,}(?:\.[\w-]*)?/g, /(:\/\/)[^/\s:@]+:[^/\s@]+(?=@)/g,
  /((?:pass(?:word|wd)?|パスワード|secret|token|トークン|api[_-]?key|authorization|cookie|session(?:_?id)?)\\?["']?\s*[:=]\s*\\?["']?)(?!(?:Bearer|Basic)\s)[^\s"',;}\\]{4,}/gi
]
export const veil = text => shapes.reduce((rest, shape) => rest.replace(shape, '$1********'), known.reduce((rest, value) => rest.replace(value, '********'), text))

// 誤りの文は、要点だけを残す。操作の経過（入力した値が入る）、コードの抜粋、呼び出しの経路の前で切り、SUT とホームの場所は外す。
const detail = /^\s*(?:Call log:|=+ logs =+|>?\s*\d+ \||at )/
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
        // 前提のテストが失敗すると、本体は 1 度も動かずに skipped になる。test.skip（1 回分の結果がある）と区別する。
        status: test.status === 'skipped' && !results.length ? 'not-run' : statuses[test.status] ?? 'failed',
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
  const asked = args.flatMap((arg, i) => arg.startsWith('--project=') ? [arg.slice(10)] : arg === '--project' ? [args[i + 1] ?? ''] : [])
  const shapes = asked.map(name => new RegExp(`^${name.split('*').map(part => part.replace(/[.+?^${}()|[\]\\]/g, '\\$&')).join('.*')}$`, 'i'))
  const main = asked.length ? tests.filter(test => shapes.some(shape => shape.test(test.project))) : tests
  const of = status => main.filter(test => test.status === status)
  const failed = of('failed'), idle = of('not-run')
  const counts = { passed: of('passed').length, failed: failed.length, flaky: of('flaky').length, skipped: of('skipped').length, notRun: idle.length }
  // 動かなかったテストがあり、同じプロジェクトに不合格が無ければ、前提のテストで止まっている。
  const blocked = idle.length && !failed.some(test => idle.some(other => other.project === test.project))
  // ブラウザが入っていないときは、どのテストも同じ誤りで落ちる。対象の不合格ではない。
  const absent = tests.some(test => test.errors?.some(text => text.includes("Executable doesn't exist at")))
  const outcome = absent ? 'not-installed' : blocked || !(counts.passed + counts.failed + counts.flaky) ? 'not-run' : counts.failed ? 'failed' : 'passed'
  return { outcome, counts, support: tests.filter(test => !main.includes(test) && test.status === 'failed') }
}
