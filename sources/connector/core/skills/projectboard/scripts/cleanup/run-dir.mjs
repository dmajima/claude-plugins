import { lstatSync, mkdtempSync, readFileSync, readdirSync, realpathSync,
  rmdirSync, unlinkSync, writeFileSync } from 'node:fs'
import { basename, isAbsolute, join, resolve } from 'node:path'

// Only the files written by this skill. HAR captures and reports are not temporary outputs.
const temporary = [
  'cookies.txt', 'pb_sheets.json', 'pb_pagedetail.json', 'pb_wbsnodes.json',
  'pb_tasks.csv', 'pb_analysis.json', 'pb_body.json', 'pb_body_injected.json',
  'pb_write_response.json'
]
const owner = '.projectboard-owner'

function directory(path) {
  if (!lstatSync(path).isDirectory() || realpathSync.native(path) !== path)
    throw Error('Unexpected link or alias')
}

function regular(path) {
  const info = lstatSync(path, { throwIfNoEntry: false })
  if (!info) return false
  if (!info.isFile() || info.nlink !== 1 || realpathSync.native(path) !== path)
    throw Error('Unexpected file type or link')
  return true
}

function run(args) {
  const create = args[0] === '--create'
  const root = create ? args[1] : args[0]
  if (args.length !== 2 || !isAbsolute(root) || basename(root) !== 'workspace' ||
      /(^|[\\/])\.\.([\\/]|$)/.test(root)) throw Error('Expected workspace and run ID')
  const workspace = resolve(root)
  directory(workspace)
  if (create) {
    const dir = mkdtempSync(join(workspace, 'projectboard-'))
    writeFileSync(join(dir, owner), dir, { flag: 'wx', mode: 0o600 })
    return console.log(basename(dir))
  }
  if (!/^projectboard-[A-Za-z0-9]{6}$/.test(args[1])) throw Error('Invalid run ID')
  const dir = join(workspace, args[1])
  directory(dir)
  const marker = join(dir, owner)
  if (!regular(marker) || readFileSync(marker, 'utf8') !== dir) throw Error('Wrong run')
  const targets = temporary.map(name => join(dir, name)).filter(regular)
  for (const file of targets) unlinkSync(file)
  unlinkSync(marker)
  if (!readdirSync(dir).length) rmdirSync(dir)
  console.log(`機密ファイル後始末完了: ${targets.length} 件削除`)
}

try { run(process.argv.slice(2)) } catch {
  console.error('ProjectBoard の取得回と作業先を確認してください。残存ファイルは自動で再削除しません。')
  process.exitCode = 1
}
