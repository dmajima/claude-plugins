// 1 つのディレクトリの配置だけを確かめる。正本・アダプター・配布物・旧構成のどれを渡してもよい。
// node layout.mjs <sources/名前 | client-adapters/対象/名前 | distributions/対象/名前 | plugins/名前>
import { existsSync, realpathSync } from 'node:fs'
import { basename, dirname, join, resolve } from 'node:path'
import { adapterOf, isDirectory, listFiles, outputOf, readBytes, sourceOf, targets } from './files.mjs'
import { inspectOutput } from './inspect.mjs'
import { legacyLayout } from './legacy.mjs'
import { checkLayout, loadPlugin, readFolder } from './model.mjs'
import { Report, shown, shownLines } from './reasons.mjs'
import { adapterEntries, adapterRequired } from './rules.mjs'

function main(input) {
  if (!input) throw Error('使い方: node layout.mjs <確かめるディレクトリ>')
  const path = realpathSync.native(resolve(input))
  const name = basename(path)
  const parent = basename(dirname(path))
  const report = new Report()
  const kind = basename(dirname(dirname(path)))
  const place = targets.includes(parent) && kind === 'client-adapters' ? adapterOf(parent, name) : targets.includes(parent) && kind === 'distributions' ? outputOf(parent, name) : sourceOf(name)
  if (place.startsWith('client-adapters/')) {
    // 正本の targets.json に無い配布先のアダプターも調べる。
    const root = resolve(path, '../../..')
    checkLayout(readFolder(root, place, report), place, adapterEntries[parent], adapterRequired, report)
    if (isDirectory(root, sourceOf(name))) loadPlugin(root, name, report)
  } else if (place.startsWith('distributions/')) {
    const root = resolve(path, '../../..')
    const problems = []
    // 同梱する試験の宣言は、正本にある。無ければ（配布物だけを渡されたとき）、試験は全て誤りにする。
    const model = isDirectory(root, sourceOf(name)) ? loadPlugin(root, name, new Report()) : null
    inspectOutput(parent, name, new Map(listFiles(root, place, problems).map(({ path: file }) => [file, readBytes(root, `${place}/${file}`)])), report, model?.classes[parent] ? model : null)
    for (const { path: file } of problems) report.add('PATH_LINK', `${place}/${file}`)
  } else if (parent === 'sources' && isDirectory(resolve(path, '../..'), place)) loadPlugin(resolve(path, '../..'), name, report)
  else {
    if (!['claude', 'codex'].some(host => existsSync(join(path, `.${host}-plugin/plugin.json`)))) throw Error(`プラグインのルートではない: ${path}。sources/<名前>・client-adapters/<対象>/<名前>・distributions/<対象>/<名前>・plugins/<名前> のどれかを渡す`)
    const found = legacyLayout(path)
    for (const line of found) console.error(shown(line))
    if (!found.length) console.log('合格（旧構成の配置）')
    return found.length ? 1 : 0
  }
  const items = report.sorted().filter(item => (item.category === 'layout' || item.code === 'LOCATION_KIND') && item.severity === 'error' && (item.where === place || item.where.startsWith(place + '/')))
  for (const { code, where, meaning, detail } of items) console.error(`不合格 ${code} ${where}: ${meaning}${detail ? `（${detail}）` : ''}`)
  if (!items.length) console.log('合格（配置）')
  return items.length ? 1 : 0
}

try { process.exitCode = main(process.argv[2]) } catch (error) {
  console.error(shownLines(error.message))
  process.exitCode = 1
}
