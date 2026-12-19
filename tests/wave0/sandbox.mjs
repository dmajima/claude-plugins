import { mkdirSync, mkdtempSync, realpathSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

export const repo = realpathSync(fileURLToPath(new URL('../..', import.meta.url)))

// Never reuse an existing project or descend through a symlink/junction.
export function sandbox(prefix) {
  let dir = repo
  for (const part of ['.agent', '.local', 'work']) {
    dir = join(dir, part)
    try { mkdirSync(dir) } catch (e) { if (e.code !== 'EEXIST') throw e }
    if (realpathSync.native(dir) !== dir) throw Error(`Unexpected work path: ${dir}`)
  }
  return mkdtempSync(join(dir, prefix))
}
