// 版の照合。変更のあるプラグインの版が、比較の基準から上がっているかを見る。
//
//   index     索引を HEAD と比べる（通常の commit の前）
//   all       追跡しているファイルの作業中の内容を HEAD と比べる（-a・-i・-o かパスを指定した commit の前）
//   worktree  作業中の内容を HEAD と比べる。まだ追跡していないファイルを含む
//   stop      worktree に加えて、commit 済みの変更を origin/main（無ければ main）と比べる（応答の終了時）
//
// 新構成では、HEAD から上がっていなくても、公開の枝（origin/main、無ければ main）の版より上なら知らせない。公開中の版から 1 回上げれば足りる（ADR-106）。
// 旧構成は、全てのコミットで版を上げる決まりなので、HEAD とだけ比べる。
//
// 通知の目安であり、版を上げる要否の最終の判定ではない。最終の判定は、配布物の差で生成器の validate が行う。
import { HookFailure } from '../_shared/launch/entry.mjs'
import { gitAt } from './git.mjs'
import { classify, dependents, folderOf, hasPlugins, isFolder, manifestsOf, readText } from './paths.mjs'
import { shown } from './result.mjs'

const folders = ['plugins', 'sources', 'client-adapters', 'distributions']
const bases = { 'refs/remotes/origin/main': 'origin/main', 'refs/heads/main': 'main' }
const versionForm = /^(?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){2}$/

// マニフェストの版。state は absent（ファイルが無い）・unreadable（JSON として読めない）・invalid（形が違う）・valid。
function versionIn(text) {
  if (text === null) return { state: 'absent' }
  try {
    const { version } = JSON.parse(text.replace(/^\uFEFF/, ''))
    return typeof version === 'string' && versionForm.test(version) ? { state: 'valid', version } : { state: 'invalid' }
  } catch { return { state: 'unreadable' } }
}

// 数値には直さない。桁の大きい版で誤るので、桁数、同じなら辞書順で比べる。
function raised(version, before) {
  const [now, then] = [version.split('.'), before.split('.')]
  const at = now.findIndex((part, i) => part !== then[i])
  return at >= 0 && (now[at].length === then[at].length ? now[at] > then[at] : now[at].length > then[at].length)
}

// 変更されたパスから、版の更新が要るプラグインを選ぶ。Map(名前 → 構成) を返す。
function owners(root, changed, known) {
  const found = new Map()
  const rows = changed.map(path => ({ path, ...classify(root, path, known) }))
  // 生成器を変えたときは、出力が変わった全てのプラグインの版も要る。
  const regenerated = rows.some(({ kind }) => kind === 'generator')
  for (const { path, structure, kind, plugin, version } of rows) {
    if (version !== 'required' && !(regenerated && kind === 'distribution')) continue
    for (const name of kind === 'shared' ? dependents(root, path) : [plugin]) {
      // 名前として正しくないものは、プラグインとして公開できない。
      if (/^[A-Za-z0-9][A-Za-z0-9._-]*$/.test(name)) found.set(name, structure)
    }
  }
  return found
}

// 公開の枝にある版と比べる関数を返す。枝に無いプラグインは、まだ公開していないので、上げなくてよい。
// 取り込んだプラグインは、旧構成で公開した版よりも上でなければならない。
function aheadOf(git, commit, plugin) {
  let published
  return version => {
    published ??= git.contents([...manifestsOf('new', plugin), ...manifestsOf('old', plugin)].map(path => `${commit}:${path}`)).map(versionIn).filter(({ state }) => state !== 'absent')
    return published.every(known => known.state === 'valid' && raised(version, known.version))
  }
}

// 1 つのプラグインを、比較の基準と照らす。files は { path, now, then } の列。ahead は、公開中の版より上かを答える関数。
function judge(root, plugin, structure, label, files, ahead) {
  const items = []
  const tell = (code, text, about) => items.push({ code, skills: ['plugin-toolkit'], detail: `${shown(plugin)}: ${text}（${about.map(({ path }) => shown(path)).join('、')}）` })
  const present = files.filter(({ now }) => now.state !== 'absent')
  if (!present.length) {
    // プラグインごと無くなったのなら、照合するものは無い。
    const expected = structure === 'new' || files.some(({ then }) => then.state !== 'absent')
    if (expected && isFolder(root, folderOf(structure, plugin))) tell('VERSION_UNREADABLE', 'マニフェストを読めない', files)
    return items
  }
  const broken = present.filter(({ now }) => now.state === 'unreadable')
  if (broken.length) tell('VERSION_UNREADABLE', 'マニフェストを読めない', broken)
  const odd = present.filter(({ now }) => now.state === 'invalid')
  if (odd.length) tell('VERSION_INVALID', '版が数値 3 要素でない', odd)

  const valid = present.filter(({ now }) => now.state === 'valid')
  const versions = [...new Set(valid.map(({ now }) => now.version))]
  if (versions.length > 1) tell('VERSION_MISMATCH', `版が ${versions.join(' と ')} に分かれている`, valid)
  const compared = valid.filter(({ then }) => then.state !== 'absent')
  const lost = compared.filter(({ then }) => then.state !== 'valid')
  if (lost.length) tell('BASE_UNREADABLE', `${label} の版を読めない`, lost)
  const stale = compared.filter(({ now, then }) => then.state === 'valid' && !raised(now.version, then.version))
  if (stale.length && !stale.every(({ now }) => ahead(now.version))) tell('VERSION_NOT_RAISED', `版 ${stale[0].now.version} は、${label} の ${stale[0].then.version} から上がっていない`, stale)
  return items
}

// paths を渡すと、その下の変更だけを見る。
export function versionCheck({ worktree: root, paths, compare, until }) {
  if (!hasPlugins(root)) return [{ code: 'NOT_TARGET' }]
  const git = gitAt(root, until)
  const commits = git.commits(['HEAD', ...Object.keys(bases)])
  if (!commits.includes('HEAD')) return [{ code: 'BASE_UNAVAILABLE', detail: 'まだ commit が無い' }]

  const items = []
  const base = Object.keys(bases).find(name => commits.includes(name))
  const known = new Map()
  const plugins = new Map()
  const collect = (changed, reference) => {
    const within = changed.filter(path => !paths.length || paths.some(given => !given || path === given || path.startsWith(given + '/')))
    for (const [plugin, structure] of owners(root, within, known)) plugins.set(plugin, { structure, reference })
  }
  if (compare === 'stop') {
    const committed = base && git.since(base, folders)
    if (committed) collect(committed, base)
    else items.push({ code: 'BASE_UNAVAILABLE', detail: base ? `${bases[base]} と共通の祖先が無い` : 'origin/main も main も無い' })
  }
  // 未コミットの変更があるプラグインは、HEAD と比べる。
  collect(compare === 'index' ? git.staged(folders) : git.unsaved(folders, compare !== 'all'), 'HEAD')

  const files = [...plugins].flatMap(([plugin, { structure, reference }]) => manifestsOf(structure, plugin).map(path => ({ plugin, path, reference })))
  const before = git.contents(files.map(({ path, reference }) => `${reference}:${path}`))
  const now = compare === 'index' ? git.contents(files.map(({ path }) => `:${path}`)) : files.map(({ path }) => readText(root, path))
  for (const [plugin, { structure, reference }] of plugins) {
    if (Date.now() >= until) throw new HookFailure('TIME_LIMIT')
    const own = files.flatMap((file, i) => file.plugin === plugin ? [{ path: file.path, now: versionIn(now[i]), then: versionIn(before[i]) }] : [])
    const ahead = structure === 'new' && reference === 'HEAD' && base ? aheadOf(git, base, plugin) : () => false
    items.push(...judge(root, plugin, structure, bases[reference] ?? reference, own, ahead))
  }
  return items
}
