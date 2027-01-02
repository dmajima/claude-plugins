import { existsSync, lstatSync, realpathSync } from 'node:fs'
import { isAbsolute, join, relative, sep } from 'node:path'
import { fileURLToPath } from 'node:url'

export function resolveDocument(root, input) {
  const base = realpathSync(root)
  const parts = input.split(/[\\/]/)
  let current = base
  for (const part of parts) {
    if (!part || part === '.' || part === '..' || /[:\x00-\x1f\x7f]|[ .]$/.test(part) ||
        /^(?:\.git|\.ssh|\.env(?:\..*)?|credentials\.json)$/i.test(part)) throw Error()
    current = join(current, part)
    if (lstatSync(current).isSymbolicLink()) throw Error()
  }
  const actual = realpathSync(current)
  const rel = relative(base, actual)
  if (!rel || isAbsolute(rel) || rel === '..' || rel.startsWith('..' + sep) || !lstatSync(actual).isFile()) throw Error()
  return actual
}

// 置き場所がリンクを通ると、起こされたときの綴りと、このファイルの実際のパスが違う。
if (process.argv[1] && existsSync(process.argv[1]) && realpathSync(process.argv[1]) === realpathSync(fileURLToPath(import.meta.url))) {
  try {
    if (process.argv.length !== 4) throw Error()
    console.log(resolveDocument(process.argv[2], process.argv[3]))
  } catch {
    console.error('資料の所在と読み取り範囲を確認してください')
    process.exitCode = 1
  }
}
