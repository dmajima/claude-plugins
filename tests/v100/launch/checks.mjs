// PATH の項目から偽の実行ファイルが動かないことの、共通の確かめ。path.test.mjs と drives.test.mjs が使う。
import assert from 'node:assert/strict'
import { realpathSync } from 'node:fs'
import { sep } from 'node:path'
import { bash, cmd, each, environment, execute, launch, nodeFolder, pathIn, pathOf, ways, windows } from './lib.mjs'

export const inside = (path, folder) => (realpathSync.native(path).toLowerCase() + sep).startsWith(realpathSync.native(folder).toLowerCase() + sep)

export function checks(plugin, traps) {
  // 防護が無いときに、この PATH の項目から偽の node が動くか。試験が空振りでないことの確かめ。
  async function effective(item, cwd, before = '') {
    const env = environment({ PATH: item })
    await execute(bash, ['-p', '-c', before + 'node x'], { cwd, env, limit: 10_000 })
    if (windows && !before) await execute(cmd, ['/d', '/s', '/c', '"node x"'], { cwd, env, limit: 10_000, windowsVerbatimArguments: true })
    return traps.sprung().length > 0
  }

  // 項目を PATH の先頭に並べ、最後に本物の node の場所を置いて起こす。偽物が動かず、本物が見つかり、入口に渡る PATH にも残らないこと。
  async function survives(label, { cwd, items, opened, env = {}, before = '', using = ways }) {
    const PATH = before ? nodeFolder : pathOf(...items, nodeFolder)
    await each(using, async way => {
      const { status, stderr, ran } = await launch(plugin, { way, kind: 'guard', cwd, before, env: { PATH, ...env } })
      const where = `${label} ${way}`
      assert.deepEqual([status, stderr, ran.length], [0, '', 1], where)
      assert.equal(realpathSync.native(ran[0].node), realpathSync.native(process.execPath), where)
      const left = pathIn(ran[0].env).split(windows ? ';' : ':')
      assert.deepEqual(left.filter(item => !(windows ? /^[A-Za-z]:[\\/]/ : /^\//).test(item) || inside(item, opened)), [], `${where} の、入口に渡る PATH`)
    })
    assert.deepEqual(traps.sprung(), [], label)
  }

  return { effective, survives }
}
