// パスワードやログイン状態が入り得る物の見分け。共有用のアーカイブに入れない。実走の結果の伏せ字も、同じ形を使う。
// scripts/common/private_files.py と同じ規則にする（変えるときは両方を直す。試験が、同じ検体で一致を確かめる）。
import { closeSync, existsSync, fstatSync, openSync, readdirSync, readSync } from 'node:fs'
import { basename, dirname, extname } from 'node:path'

// 中身を見るのは、ここまで。これより大きい文書と zip は、確かめられないので、入り得る物とみなす。
const sizeLimit = 32 * 1024 * 1024
const documents = ['.zip', '.txt', '.log', '.md', '.json', '.xml', '.html', '.htm', '.yaml', '.yml', '.csv']
// 動画に写った値は見分けられない。利用者が渡し、本人が確かめた録画だけは、呼び出し側が除く。
export const recording = '動画'
const byName = new Map([
  ...['.trace', '.network', '.stacks'].map(extension => [extension, 'トレース']), ['.har', '通信の記録'],
  ...['.webm', '.mp4', '.mov', '.mkv', '.avi', '.wmv', '.m4v', '.mpg', '.mpeg', '.gif', '.3gp', '.ogv', '.flv'].map(extension => [extension, recording])
])

// Playwright の操作の記録と画面の構造は、入力欄に入れた値をそのまま含む。JSON の中では引用符の前に \ が付き、詳しい記録（DEBUG）
// では間に色の指定が入る。
// 1 つ目の群は値の前。伏せ字にした値には合わない。
export const typedValues = [
  /((?:-|pw:api)(?:\s|(?:\x1b|\\u001b)?\[[\d;]*m)+(?:fill|elementHandle\.type)\(\\?")(?![^"\n]*\*{4})(?:[^"\\]|\\[^"])+/,
  /(\btextbox \\?"(?=[^"\n]*(?:pass|パスワード|暗証|secret|token|トークン))[^"\n]*"(?: \[[^\]\n]*\])*: (?:\\?")?)(?!\S*\*{4})[^\s\\"]+/i
]

// 展開したトレースでは、*.trace の隣の resources/ に、画面と通信の中身が入る。
function besideTrace(path) {
  const folder = dirname(path), trace = dirname(folder)
  return basename(folder) === 'resources' && existsSync(trace) && readdirSync(trace).some(name => name.toLowerCase().endsWith('.trace'))
}

// Windows の古いシェルは、出力をファイルに書くときに UTF-16 にする。
const decode = data => data[0] === 0xff && data[1] === 0xfe ? data.toString('utf16le') : data.toString('utf8')

// 名前を変えた物も見つけるために、拡張子によらず、中身の形で見分ける。
function kindOf(data) {
  if (data.subarray(0, 4).toString('latin1') === 'PK\x03\x04') {
    const names = data.toString('latin1')
    return /\.(?:trace|network)/.test(names) ? 'トレース' : names.includes('report.jsonl') ? '実行の記録' : null
  }
  const text = decode(data)
  if (text.includes('playwrightReportBase64')) return 'HTML レポート'
  if (/^\s*\{\s*"cookies"\s*:\s*\[/.test(text) && /"origins"\s*:/.test(text)) return 'ログイン状態'
  if (/^\s*\{\s*"log"\s*:\s*\{/.test(text) && /"entries"\s*:\s*\[/.test(text)) return '通信の記録'
  return typedValues.some(shape => shape.test(text)) ? '入力した値を含む記録' : null
}

// 入り得る物なら、その種類。そうでなければ null。
export function privateKind(path) {
  const extension = extname(path).toLowerCase()
  if (byName.has(extension)) return byName.get(extension)
  if (besideTrace(path)) return 'トレース'
  const file = openSync(path, 'r')
  try {
    const { size } = fstatSync(file)
    if (size > sizeLimit && documents.includes(extension)) return '大きすぎて確かめられない記録'
    const data = Buffer.alloc(Math.min(size, sizeLimit))
    return kindOf(data.subarray(0, readSync(file, data)))
  } finally { closeSync(file) }
}
