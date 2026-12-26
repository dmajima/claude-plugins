// 手動検査と CI の入口。フックと同じ処理を呼び、結果の JSON を標準出力に出す。
//
//   echo '{"formatVersion":1,"feature":"stop-check"}' | node cli.mjs
//   node cli.mjs --input <JSON か、JSON を書いたファイルのパス>
//
// 入力の形は、native/schemas/toolkit/hook-input.schema.json の advice。次の項目は省ける。
//   worktree  作業ツリーの中の場所。省くと今の場所。相対でもよい
//   paths     調べるパス。作業ツリーのルートからの / 区切りの相対。省くと全体
//   compare   版の照合で見る変更（index・include・all・worktree・stop）。省くと、commit-check は index、stop-check は stop。意味は version-check.mjs
//   base      版の照合で、公開の枝（origin/main、無ければ main）の代わりに比べるコミット。40 桁の SHA
//   until     締め切り。1970 年からのミリ秒。省くと 1 分後
//
// 結果の形は hook-result.schema.json の advice。終了コードは 0 = ok、1 = finding、2 = skipped か error。
// 合格とみなすのは 0 だけ。2 は確かめていないという意味で、版の確認が済んだことにはならない。
// フックは、確かめられないときも通す。フックの通知が無いことも、版の確認には使わない。
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { parseArgs } from 'node:util'

const patience = 60000

// 形の正しくない入力は null。
function read() {
  try {
    const { input } = parseArgs({ options: { input: { type: 'string' } } }).values
    const text = input === undefined ? readFileSync(0, 'utf8') : input.trimStart().startsWith('{') ? input : readFileSync(input, 'utf8')
    const value = JSON.parse(text.replace(/^\uFEFF/, ''))
    return { paths: [], until: Date.now() + patience, ...value, worktree: resolve(value.worktree ?? '.') }
  } catch { return null }
}

// 部品を読み込めなければ、この値のまま終える。
let found = { formatVersion: 1, feature: null, status: 'error', reasons: [{ code: 'CHECK_FAILED', count: 1 }], count: 1, skills: [], detail: [] }
try {
  const { advise } = await import('./advice.mjs')
  found = advise(read())
} catch { /* 上の値のまま */ }
process.stdout.write(JSON.stringify(found, null, 2) + '\n')
process.exitCode = { ok: 0, finding: 1 }[found.status] ?? 2
