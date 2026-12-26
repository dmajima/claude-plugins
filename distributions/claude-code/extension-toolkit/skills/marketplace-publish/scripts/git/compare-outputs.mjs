// 2 つのコミットで、1 つのプラグインの配布物が同じ内容かを、配布ルートの tree SHA で比べる。読むだけ。
//   node compare-outputs.mjs [--root <リポジトリ>] --name <プラグイン> --candidate <検査したコミット> --published <公開したコミット>
// 終了コード: 0 は、ある配布先の全てで同じ。1 は、違うか、比べられない（コミットか配布物が無い）。
import { parseArgs } from 'node:util'
import { identifier, outputOf, rootPath, targets, tryGit } from '../../../../scripts/native/files.mjs'

function compare() {
  const { values } = parseArgs({ options: Object.fromEntries(['root', 'name', 'candidate', 'published'].map(key => [key, { type: 'string' }])) })
  const root = rootPath(values.root)
  const name = identifier(values.name)
  const object = name => tryGit(root, 'rev-parse', '--verify', '--quiet', name)
  const commits = ['candidate', 'published'].map(key => {
    const found = values[key] && object(`${values[key]}^{commit}`)
    if (!found) throw Error(`コミットが無い: --${key} ${values[key] ?? ''}`)
    return found
  })
  const rows = targets.map(target => ({ target, trees: commits.map(commit => object(`${commit}:./${outputOf(target, name)}`)) })).filter(({ trees }) => trees.some(Boolean))
  if (!rows.length) throw Error(`どちらのコミットにも、${name} の配布物が無い`)
  for (const { target, trees: [before, after] } of rows) console.log(`${before === after ? '同じ' : '違う'} ${target.padEnd(11)} ${before ?? '無し'} ${after ?? '無し'}`)
  return rows.every(({ trees: [before, after] }) => before === after) ? 0 : 1
}

try { process.exitCode = compare() } catch (error) {
  console.error(error.message)
  process.exitCode = 1
}
