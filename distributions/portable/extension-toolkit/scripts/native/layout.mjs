// 1 つのディレクトリの配置だけを確かめる。正本・アダプター・配布物・旧構成のどれを渡してもよい。
// node layout.mjs <sources/名前 | client-adapters/対象/名前 | distributions/対象/名前 | plugins/名前>
import { existsSync, realpathSync } from 'node:fs'
import { basename, dirname, join, resolve } from 'node:path'
import { isDirectory, listFiles, outputOf, readBytes, targets } from './files.mjs'
import { inspectOutput } from './inspect.mjs'
import { legacyLayout } from './legacy.mjs'
import { loadPlugin } from './model.mjs'
import { Report } from './reasons.mjs'
import { redact } from './secrets.mjs'

function main(input) {
  if (!input) throw Error('使い方: node layout.mjs <確かめるディレクトリ>')
  const path = realpathSync.native(resolve(input))
  const name = basename(path)
  const parent = basename(dirname(path))
  const report = new Report()
  if (['client-adapters', 'distributions'].includes(basename(dirname(dirname(path)))) && targets.includes(parent)) {
    const root = resolve(path, '../../..')
    if (basename(dirname(dirname(path))) === 'client-adapters') loadPlugin(root, name, report)
    else inspectOutput(parent, name, new Map(listFiles(root, outputOf(parent, name)).map(({ path: file }) => [file, readBytes(root, `${outputOf(parent, name)}/${file}`)])), report)
  } else if (parent === 'sources' && isDirectory(resolve(path, '../..'), `sources/${name}`)) loadPlugin(resolve(path, '../..'), name, report)
  else {
    if (!['claude', 'codex'].some(host => existsSync(join(path, `.${host}-plugin/plugin.json`)))) throw Error(`プラグインのルートではない: ${path}。sources/<名前>・client-adapters/<対象>/<名前>・distributions/<対象>/<名前>・plugins/<名前> のどれかを渡す`)
    const found = legacyLayout(path)
    for (const line of found) console.error(redact(line))
    if (!found.length) console.log('合格（旧構成の配置）')
    return found.length ? 1 : 0
  }
  const items = report.sorted().filter(item => item.category === 'layout')
  for (const { code, where, meaning, detail } of items) console.error(`不合格 ${code} ${where}: ${meaning}${detail ? `（${detail}）` : ''}`)
  if (!items.length) console.log('合格（配置）')
  return items.length ? 1 : 0
}

try { process.exitCode = main(process.argv[2]) } catch (error) {
  console.error(redact(error.message))
  process.exitCode = 1
}
