// 作業ツリーの中身を調べ、調べたとおりのものだけを消す。リンク（Windows のジャンクションを含む）と、ほかのボリュームを割り当てた
// フォルダの先には、入らず、触れない。
import { lstatSync, readdirSync } from 'node:fs'
import { lstat, rmdir, unlink } from 'node:fs/promises'
import { join } from 'node:path'

// 遅い場所では、1 件ずつだと何分もかかるので、並べて行う。
async function each(names, action) {
  const rest = [...names]
  await Promise.all(Array.from({ length: 32 }, async () => { while (rest.length) await action(rest.pop()) }))
}

const look = path => lstatSync(path, { bigint: true, throwIfNoEntry: false })

// 中にあるもの。名前は、/ 区切りの相対パス。files は、フォルダのほかの全て（リンクも）と、読めないもの（値は undefined）。
// repositories は、.git の入ったフォルダ（取り出したサブモジュールなど）で、その中は見ない。
// ふつうのファイルは、フォルダを読んだときに種類まで分かる。1 つずつ調べ直すと、WSL の /mnt/c のような遅い場所では何分もかかるので、
// 大きさや時刻が要らないとき（確かめるだけのとき）は、details を false にする。
export function survey(root, details = true) {
  const files = new Map(), folders = [], repositories = [], { dev } = look(root)
  const visit = at => {
    let entries
    try { entries = readdirSync(join(root, at), { withFileTypes: true }) } catch (error) {
      if (!at) throw error
      return files.set(at, undefined)
    }
    if (at && entries.some(({ name }) => name.toLowerCase() === '.git')) return repositories.push(at)
    if (at) folders.push(at)
    for (const entry of entries) {
      const path = at ? `${at}/${entry.name}` : entry.name, info = entry.isFile() && !details ? entry : look(join(root, path))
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
  function kindOf(name) {
    if (known.has(name)) return known.get(name)
    folded ??= Map.groupBy(known.keys(), fold)
    // 番号を調べられないもの（UTF-8 でない名前など）は、同じだと確かめられない。
    const ino = look(join(root, name))?.ino
    return ino && known.get(folded.get(fold(name))?.find(other => look(join(root, other))?.ino === ino))
  }
  return [...files].filter(([name, info]) => {
    if (!info || name === '.git') return !info?.isFile()
    const kind = kindOf(name)
    return info.isSymbolicLink() ? kind !== '120000' : !info.isFile() || !kind || kind === '160000'
  }).map(([name]) => name)
}

// 消すときに照合する、大きさや時刻を調べる。中身を確かめる前に行う。
export async function measure(found) {
  await each(found.files.keys(), async name => found.files.set(name, await lstat(join(found.root, name), { bigint: true }).catch(() => undefined)))
  return found
}

// 調べたものを消す。調べた後に変わったファイルは消さない。フォルダは空のときだけ消えるので、増えたファイルも残る。
export async function erase({ root, files, folders }) {
  const quietly = async action => { try { await action() } catch { /* 使われているか、書き込めないか、中に何かある */ } }
  const drop = name => quietly(async () => {
    const path = join(root, name), now = await lstat(path, { bigint: true }), then = files.get(name)
    if (['ino', 'size', 'mtimeNs', 'ctimeNs'].every(key => now[key] === then[key])) await unlink(path)
  })
  await each([...files.keys()].filter(name => name !== '.git'), drop)
  // 深いものから、同じ深さのものを並べて消す。
  for (const [, names] of [...Map.groupBy(folders, name => name.split('/').length)].sort(([a], [b]) => b - a))
    await each(names, name => quietly(async () => { if ((await lstat(join(root, name))).isDirectory()) await rmdir(join(root, name)) }))
  // .git は、ほかが全て消えてから。残っている間は、何が残っているかを git で見られる。
  if (readdirSync(root).join() === '.git') await drop('.git')
  await quietly(() => rmdir(root))
}
