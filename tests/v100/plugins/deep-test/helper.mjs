// deep-test の試験で共通に使う、配布物の場所と、Python・Bash の起動。ここには期待値を置かない。
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { packaged } from '../../support/packaged.mjs'
import { launch, temporary, windows } from '../../support/repo.mjs'

export const plugin = packaged('deep-test')
export const at = (...parts) => join(plugin, ...parts)
export const read = (path, target = 'claude-code') => readFileSync(join(packaged('deep-test', target), path), 'utf8')
export const slashed = path => path.replaceAll('\\', '/')
export const python = process.env.V100_PLUGIN_PYTHON
export const skip = python ? false : '環境変数 V100_PLUGIN_PYTHON（PyYAML と openpyxl の入った Python の絶対パス）が無い'
// PATH の先頭にある bash.exe は、WSL のものであることがある。Git に同梱のものを、git の場所から求める。
const gitRoot = windows ? resolve(execFileSync('git', ['--exec-path'], { encoding: 'utf8' }).trim(), '../../..') : null
export const bash = windows ? join(gitRoot, 'bin/bash.exe') : '/bin/bash'

// 利用者の設定に左右されないように、ホームを使い捨ての場所に向ける。
export const home = temporary(null, 'v100-home-')
export const isolated = { HOME: home, USERPROFILE: home, XDG_CONFIG_HOME: undefined, PIP_CONFIG_FILE: windows ? 'NUL' : '/dev/null', PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8', PYTHONDONTWRITEBYTECODE: undefined }
export const py = (script, args, { cwd = home, input } = {}) => launch(python, ['-B', at(script), ...args], { cwd, env: isolated, input })

// 手順書のコードのうち、words を全て含む塊を 1 つ取り出す。
export function code(document, ...words) {
  const found = [...read(document).matchAll(/```(?:bash|sh|ts)\n([\s\S]*?)```/g)].map(([, text]) => text.trimEnd()).filter(text => words.every(word => text.includes(word)))
  assert.equal(found.length, 1, `${document} に、${words.join('・')} のコードが 1 つだけ要る`)
  return found[0]
}
// 取り出した命令を、変数に値を入れて Bash で動かす。
export function shell(command, variables, { cwd = home } = {}) {
  const lines = Object.entries({ PACKAGE_DIR: plugin, ...variables }).map(([name, value]) => { assert.ok(!value.includes("'")); return `${name}='${slashed(value)}'` })
  return launch(bash, ['--noprofile', '--norc', '-c', ['set -eu', ...lines, command].join('\n')], { cwd, env: isolated })
}

export const explain = result => `${result.stdout}\n${result.stderr}`
export async function succeeds(promise) {
  const result = await promise
  assert.equal(result.code, 0, explain(result))
  return result.stdout
}
// 終了コードは、手順書に書いてあるものだけを決め打ちする。ほかは、0 でないことを見る。
export async function refused(promise, reason = /./, exit = null) {
  const result = await promise
  if (exit === null) assert.notEqual(result.code, 0, explain(result))
  else assert.equal(result.code, exit, explain(result))
  assert.match(explain(result), reason)
  return result
}

export const scripts = {
  results: 'skills/orchestrator-test/scripts/results/results_manager.py',
  manual: 'skills/orchestrator-test/scripts/manual/generate_manual_sheet.py',
  markdown: 'skills/test-report/scripts/report/generate_markdown.py',
  excel: 'skills/test-report/scripts/report/generate_excel.py',
  local: 'scripts/report/local_report.py'
}
// 圧縮しない ZIP の、見分けに使う所（先頭の印とファイルの名前）だけの写し。
const zip = name => Buffer.concat([Buffer.from('504b03041400000000000000000000000000000000000000000000000000', 'hex'), Buffer.from(name)])
// 証跡に置かない物と、紛らわしいが置いてよい物。[名前, 中身, 種類（置いてよければ null）]。
// 形は Playwright 1.61.0 の出力に、種類は evidence-policy.md 5.4 に合わせる。後半は、名前や形を変えた物。
export const typed = ['typed', 'secret', '4711'].join('-')
const state = JSON.stringify({ cookies: [{ name: 's', value: typed }], origins: [] }, null, 2), har = JSON.stringify({ log: { version: '1.2', entries: [{ request: { postData: { text: `p=${typed}` } } }] } }, null, 2)
export const samples = [
  ['trace.zip', zip('test.trace'), 'トレース'], ['0-trace.network', '{}', 'トレース'], ['blob.zip', zip('report.jsonl'), '実行の記録'],
  ['page.webm', 'x', '動画'], ['screen recording.MP4', 'x', '動画'], ['record.mov', 'x', '動画'], ['requests.har', '{}', '通信の記録'], ['state.json', state, 'ログイン状態'],
  ['report/index.html', '<script>window.playwrightReportBase64 = "data:application/zip;base64,UEsDBA==";</script>', 'HTML レポート'],
  ['stdout.txt', `Call log:\n  - fill("${typed}")\n`, '入力した値を含む記録'], ['junit.xml', `<![CDATA[    - fill("${typed}")]]>`, '入力した値を含む記録'],
  ['result.json', JSON.stringify({ message: `Call log:\n  - fill("${typed}")` }), '入力した値を含む記録'], ['debug.log', `pw:api   fill("${typed}")`, '入力した値を含む記録'],
  ['color.log', `\x1b[38;5;45;1mpw:api \x1b[0m  fill("${typed}")`, '入力した値を含む記録'], ['color.json', JSON.stringify({ stderr: `\x1b[1mpw:api \x1b[0m  elementHandle.type("${typed}")` }), '入力した値を含む記録'], ['color.xml', `[1mpw:api [0m  fill("${typed}")`, '入力した値を含む記録'],
  ['error-context.md', `- textbox "パスワード" [active] [ref=e5]: ${typed}`, '入力した値を含む記録'], ['snapshot.yml', `- textbox "Password": "${typed}"`, '入力した値を含む記録'],
  ['renamed.bin', zip('test.trace'), 'トレース'], ['network.json', har, '通信の記録'], ['session.bak', state, 'ログイン状態'], ['report.txt', 'window.playwrightReportBase64 = "UEsDBA=="', 'HTML レポート'], ['transcript.txt', Buffer.from(`\ufeff  - fill("${typed}")\r\n`, 'utf16le'), '入力した値を含む記録'],
  ...['0-trace.trace', '0-trace.stacks', 'resources/page@1.jpeg', 'resources/body.dat'].map(name => [`unzipped/${name}`, 'x', 'トレース']), ...['wmv', 'm4v', 'mpg', 'gif', '3gp', 'ogv', 'flv'].map(extension => [`clip.${extension}`, 'x', '動画']),
  ['screen.png', Buffer.from('89504e470d0a1a0a', 'hex'), null], ['data.zip', zip('list.csv'), null], ['80_playwright-result.json', '{"outcome":"passed","tests":[]}', null],
  ['masked.txt', '  - fill("type****4711")\n- textbox "パスワード": ********\n', null], ['before-login.md', '- textbox "パスワード" [ref=e5]\n- textbox "検索": 注文\n- button "ログイン"', null], ['cookies.json', '{"cookies": 3}', null],
  ['images/resources/logo.svg', '<svg/>', null], ['log.json', '{"log": {"level": "info"}, "entries": 3}', null], ['book.xlsx', zip('xl/workbook.xml'), null]
]
export function putSamples(folder) {
  return samples.map(([name, data, kind]) => { const file = join(folder, name); mkdirSync(dirname(file), { recursive: true }); writeFileSync(file, data); return { name, file, kind } })
}
// 実行の開始時に控える、ケースの定義の SHA-256。計算の仕方は yaml-schema-results.md 2 章。
export const digest = row => {
  const fields = { deprecated: false, destructive: false, timeout_sec: 120, ...row }
  return createHash('sha256').update(JSON.stringify(fields, Object.keys(fields).sort())).digest('hex')
}
