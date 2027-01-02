// 場所の綴りの比べと、python の段に渡す PATH の整え・PATH の印。診断の対象の場所は、綴りだけで比べて開かない
// （つながらないネットワークの場所で、フックを待たせない）。
import { spawnSync } from 'node:child_process'
import { existsSync, lstatSync, realpathSync } from 'node:fs'
import { delimiter, dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { narrowPath, repositoryRanges } from '../_shared/launch/entry.mjs'

export const windows = process.platform === 'win32'
// Windows と macOS は、大文字小文字によらずに比べる。
export const foldsCase = windows || process.platform === 'darwin'
// そろえるのは ASCII の英字だけ。ほかの文字までそろえると、違う場所を同じとみなす。
export const fold = text => text.replace(/[A-Z]+/g, part => part.toLowerCase())

// 区切りを / にそろえ、Git Bash の /c/… をドライブ文字の綴りにし、続いた区切りを 1 つにする。
export const normalize = path => path.replaceAll('\\', '/').replace(/^\/([A-Za-z])\//, '$1:/').replace(/\/{2,}/g, '/')

// path が place そのものか、その下か。綴りだけで比べる。
export function under(path, place, folds = foldsCase) {
  const [item, root] = [path, place].map(text => normalize(text).replace(/\/$/, '')).map(text => folds ? fold(text) : text)
  return item !== '' && root !== '' && (item === root || item.startsWith(root + '/'))
}

const network = path => /^[\\/]{2}/.test(path)
const pathItems = () => (process.env.PATH ?? '').split(delimiter)
// ランチャーが絞った PATH。cleanPath が変える前のもの。
const launched = pathItems()

// ホームが、作業ディレクトリかプロジェクトの下にあって、同じでないか。そのときは、外の命令（python を含む）を起こさない。
export const exposed = (home, directories) => !windows && directories.some(item => under(home, item) && !under(item, home))

// PATH の項目を除く場所にしてよいか。根・ホーム・ホームの上を除く場所にすると、利用者が入れた道具の項目まで無くなる。
function removable(place, home) {
  const path = place.replaceAll('\\', '/')
  const bare = path.replace(/\/+$/, '')
  if (!/^(?:[A-Za-z]:)?\/./.test(path) || bare === '' || /^[A-Za-z]:$/.test(bare)) return false
  if (windows && /^\/(?:[A-Za-z]|cygdrive(?:\/[A-Za-z])?)$/.test(bare)) return false
  return !under(home, path)
}

// python の段に渡す PATH を作る。作業ディレクトリとプロジェクト（directories）の下は実体で、診断の対象（targets）の下は綴りで比べて除く。
export function cleanPath(home, directories, targets) {
  const places = targets.filter(item => removable(item, home))
  process.env.PATH = pathItems().filter(item => !places.some(place => under(item, place))).join(delimiter)
  narrowPath(directories.filter(item => !network(item)))
}

// PATH の項目を、この端末の綴りにする。Git Bash の /c/… のほかの置き場所（/usr・/tmp・利用者のマウント）は Git Bash だけが
// 知っているので、cygpath に聞く。聞けなければ null。
export function nativeItems(items) {
  if (!windows) return items
  const drive = item => item.replace(/^\/([A-Za-z])(?:\/|$)/, '$1:/')
  const asked = items.filter(item => /^\/(?!\/|[A-Za-z](?:\/|$))/.test(item))
  if (!asked.length) return items.map(drive)
  const tool = pathItems().map(item => join(item, 'cygpath.exe')).find(existsSync)
  if (!tool) return null
  const { status, stdout } = spawnSync(tool, ['-m', '-f', '-'], {
    input: asked.join('\n') + '\n', encoding: 'utf8', timeout: 5000, windowsHide: true, cwd: dirname(fileURLToPath(import.meta.url)), env: { ...process.env, LC_ALL: 'C.UTF-8' }
  })
  const answers = (stdout ?? '').split(/\r?\n/).slice(0, -1)
  if (status !== 0 || answers.length !== asked.length || answers.some(item => !/^(?:[A-Za-z]:)?\//.test(item))) return null
  const known = new Map(asked.map((item, index) => [item, answers[index]]))
  return items.map(item => known.get(item) ?? drive(item))
}

const real = path => { try { return network(path) ? undefined : realpathSync.native(path) } catch { return undefined } }
const present = path => { try { return Boolean(lstatSync(path)) } catch { return false } }
const isFolder = path => { try { return lstatSync(path).isDirectory() } catch { return false } }
// WSL が Windows のドライブを置く場所。NTFS は大文字小文字を区別しない。
const mounted = path => /^\/mnt\/[A-Za-z](?:\/|$)/.test(normalize(path))

// 自己確認（canary）の段の PATH の印。フックを起こした時の PATH（items。ランチャーが絞る前のもの）に、空・相対の項目、. か .. の段がある項目、
// 作業ディレクトリかプロジェクト（directories）の下の項目、仮想環境の中の項目があれば true。bb.sh を起こすモデルの命令の bash は、ふつうは
// 同じ PATH で探されるので、そこに置かれた bash が先に動き得る。ネットワークの場所の項目は、開かない。決められなければ true。
// ランチャーは、フックを起こした場所を渡さずに、その下の項目を除く。directories の範囲で説明できない、除かれた項目も、その下にあるとみなす。
export function pathMarked(items, home, directories, left = launched) {
  if (items.some(item => !/^(?:[A-Za-z]:)?\//.test(item) || /\/\.{1,2}(?:\/|$)/.test(item))) return true
  const natives = nativeItems(items)
  if (!natives) return true
  const places = directories.flatMap(item => [item, real(item)]).filter(item => item && removable(item, home))
  const kept = new Set(left.map(real)), ranges = directories.filter(item => !network(item)).flatMap(repositoryRanges)
  const dropped = path => path !== undefined && !network(path) && isFolder(path) && !kept.has(path) && !ranges.some(range => under(path, range))
  return natives.some(item => {
    const spellings = [item, real(item)].filter(Boolean)
    if (spellings.some(path => places.some(place => under(path, place) || (mounted(path) && mounted(place) && under(path, place, true))))) return true
    const parent = item.replace(/\/+$/, '').replace(/\/[^/]*$/, '')
    return dropped(real(item)) || (!network(item) && parent !== '' && present(`${parent}/pyvenv.cfg`))
  })
}
