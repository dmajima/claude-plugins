// Report the complete set only. The task owner records it in progress.md.
import { createHash } from 'node:crypto'
import { lstatSync, readFileSync, realpathSync } from 'node:fs'
import { basename, join, resolve } from 'node:path'

const names = ['metadata.json', 'response.json', 'summary.md', 'transcript.txt']
try {
  const [workspace, ...extra] = process.argv.slice(2)
  if (!workspace || extra.length) throw new Error()
  const dir = resolve(workspace)
  if (basename(dir) !== 'workspace' || realpathSync.native(dir) !== dir || !lstatSync(dir).isDirectory()) {
    throw new Error()
  }
  const rows = names.map(name => {
    const file = join(dir, name)
    const info = lstatSync(file)
    if (!info.isFile() || info.nlink !== 1) throw new Error()
    return '- workspace/' + name + ' SHA256 ' + createHash('sha256').update(readFileSync(file)).digest('hex')
  })
  console.log(rows.join('\n'))
} catch {
  console.error('取得先の workspace と4ファイルを確認してください。')
  process.exitCode = 1
}
