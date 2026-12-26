// ProjectBoard の取得回。処理の間だけ使うファイルを置く専用のディレクトリを作り、終わりに片付ける。
//   node run-dir.mjs --create <workspace>         作って、名前を標準出力に 1 行で返す
//   node run-dir.mjs <workspace> <取得回の名前>   このスキルが書いた、決まった名前のファイルだけを消す
import { lstatSync, mkdtempSync, readFileSync, readdirSync, realpathSync,
  rmdirSync, unlinkSync, writeFileSync } from 'node:fs'
import { basename, dirname, isAbsolute, join, relative, resolve, sep } from 'node:path'
import { openProject } from '../../../../scripts/_shared/work/repository.mjs'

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

// 取得回には、ログイン済みの Cookie が平文で入る。置き場が Git に取り込まれ得るかを、作る前に確かめる。
// 作業領域に追跡済みのファイルがあれば止まる（条件は、作業 ID の手順と同じ）。いちばん近いリポジトリの .agent/.local/ の下で
// なければ、追跡されているかを確かめられないので、それも止まる。
// 除外の設定に入っていないだけなら、止めずに false を返す。Git の外では null。
function ignoredByGit(workspace) {
  let root = workspace
  while (!lstatSync(join(root, '.git'), { throwIfNoEntry: false })) {
    if (dirname(root) === root) return null
    root = dirname(root)
  }
  if (!workspace.startsWith(join(root, '.agent/.local') + sep)) throw Error('Outside the work area')
  const place = relative(root, workspace).replaceAll(sep, '/') + '/'
  return openProject(root, 'work').ignored(place, place + 'projectboard-x/cookies.txt')
}

function run(args) {
  const create = args[0] === '--create'
  const root = create ? args[1] : args[0]
  if (args.length !== 2 || !isAbsolute(root) || basename(root) !== 'workspace' ||
      /(^|[\\/])\.\.([\\/]|$)/.test(root)) throw Error('Expected workspace and run ID')
  const workspace = resolve(root)
  directory(workspace)
  if (create) {
    const ignored = ignoredByGit(workspace)
    const dir = mkdtempSync(join(workspace, 'projectboard-'))
    writeFileSync(join(dir, owner), dir, { flag: 'wx', mode: 0o600 })
    console.log(basename(dir))
    // 標準出力は名前だけにして、状態は標準エラー出力で知らせる。利用者に警告するのは、呼び出した手順の側。
    if (ignored === false) console.error('ignored: false（取得回の置き場が、Git の除外の設定に入っていない。処理の間、ログイン済みのセッションが平文で入ることを、利用者に警告してから続ける）')
    return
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

try { run(process.argv.slice(2)) } catch (error) {
  // 共有の検査が止めたときは、理由コードを付ける。作業 ID と進捗の手順の 5 節で引ける。
  console.error(error.reason ? `${error.reason}: ${error.message}` :
    'ProjectBoard の取得回と作業先を確認してください。残存ファイルは自動で再削除しません。')
  process.exitCode = 1
}
