// 作業ツリーの中身を調べ、調べたとおりのものだけを消す。リンク（Windows のジャンクションを含む）と、ほかのボリュームを割り当てた
// フォルダの先には、入らず、触れない。
import { lstatSync, readdirSync, rmdirSync, unlinkSync } from 'node:fs'
import { join } from 'node:path'

const look = path => lstatSync(path, { bigint: true, throwIfNoEntry: false })

// 中にあるもの。名前は、/ 区切りの相対パス。files は、フォルダのほかの全て（リンクも）と、読めないもの（値は undefined）。
// repositories は、.git の入ったフォルダ（取り出したサブモジュールなど）で、その中は見ない。
export function survey(root) {
  const files = new Map(), folders = [], repositories = [], { dev } = look(root)
  const visit = at => {
    let names
    try { names = readdirSync(join(root, at)) } catch (error) {
      if (!at) throw error
      return files.set(at, undefined)
    }
    if (at && names.some(name => name.toLowerCase() === '.git')) return repositories.push(at)
    if (at) folders.push(at)
    for (const name of names) {
      const path = at ? `${at}/${name}` : name, info = look(join(root, path))
      if (info?.isDirectory() && info.dev === dev) visit(path)
      else files.set(path, info)
    }
  }
  visit('')
  return { root, files, folders, repositories }
}

// known（名前と、100644・120000 などの git の種類）に無いファイルの名前。リンクは、リンクとして追跡しているものだけを認める。
export function strangers({ root, files }, known) {
  // 大文字と小文字などの、綴りだけが違う名前は、known の名前で開いても同じファイルなら、同じものとする。
  const fold = name => name.normalize().toLowerCase()
  let folded
  function kindOf(name, info) {
    if (known.has(name)) return known.get(name)
    folded ??= Map.groupBy(known.keys(), fold)
    return known.get(folded.get(fold(name))?.find(other => look(join(root, other))?.ino === info.ino))
  }
  return [...files].filter(([name, info]) => {
    if (!info || name === '.git') return !info?.isFile()
    const kind = kindOf(name, info)
    return info.isSymbolicLink() ? kind !== '120000' : !info.isFile() || !kind || kind === '160000'
  }).map(([name]) => name)
}

// 調べたものを消す。調べた後に変わったファイルは消さない。フォルダは空のときだけ消えるので、増えたファイルも残る。
export function erase({ root, files, folders }) {
  const quietly = action => { try { action() } catch { /* 使われているか、書き込めないか、中に何かある */ } }
  const drop = name => quietly(() => {
    const path = join(root, name), now = look(path), then = files.get(name)
    if (now && ['ino', 'size', 'mtimeNs', 'ctimeNs'].every(key => now[key] === then[key])) unlinkSync(path)
  })
  for (const name of files.keys()) if (name !== '.git') drop(name)
  for (const name of folders.toReversed()) quietly(() => { if (look(join(root, name))?.isDirectory()) rmdirSync(join(root, name)) })
  // .git は、ほかが全て消えてから。残っている間は、何が残っているかを git で見られる。
  if (readdirSync(root).join() === '.git') drop('.git')
  quietly(() => rmdirSync(root))
}
