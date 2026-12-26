// 版の照合。変更のあるプラグインの版が、比べる相手より上かを見る。
//
// 見る変更（compare）。どれも HEAD との差で見る。
//   index     索引（通常の commit の前）
//   include   索引に、paths の作業中の内容を重ねたもの（-i を付けた commit の前）
//   all       追跡しているファイルの作業中の内容（-a かパスを指定した commit の前）
//   worktree  作業中の内容。まだ追跡していないファイルを含む
//   stop      worktree に加えて、公開の枝から分かれた後の commit（応答の終了時）
//
// paths は、include・all・worktree では commit に渡すパスとみなす。そこに無いマニフェストは commit に入らないので、
// commit の後も残る版（include は索引、ほかは HEAD）で見る。index と stop では、その下の変更だけに絞る。
//
// 比べる相手
//   新構成  公開の枝（origin/main、無ければ main。base があれば、そのコミット）の版。公開中の版から 1 回上げれば足りる（ADR-106）。
//           取り込んだプラグインは、旧構成で公開した版よりも上でなければならないので、両方のマニフェストを見る。公開の枝が無ければ HEAD。
//           commit した後の内容が、プラグインの全体で公開の枝と同じなら、変更とみなさない。main を取り込む途中と、公開の内容へ戻したときに、
//           HEAD との差に現れる。パスごとには決めない。main の版を採って競合を解くと、残っている自分の変更は、HEAD との差に現れない。
//   旧構成  全てのコミットで版を上げる決まりなので HEAD。commit 済みの変更だけがあれば、公開の枝。
// 相手に無いプラグインは、まだ公開していないので、上げなくてよい。
//
// 通知の目安であり、版を上げる要否の最終の判定ではない。最終の判定は、配布物の差で生成器の validate が行う。
import { HookFailure } from '../_shared/launch/entry.mjs'
import { gitAt } from './git.mjs'
import { classify, dependents, folderOf, hasPlugins, isFolder, manifestsOf, readText } from './paths.mjs'
import { shown } from './result.mjs'

const folders = ['plugins', 'sources', 'client-adapters', 'distributions']
const generator = 'sources/extension-toolkit/core/scripts/native'
const branches = { 'refs/remotes/origin/main': 'origin/main', 'refs/heads/main': 'main' }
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

// 変更されたパスから、版の更新が要るプラグインを選ぶ。[名前, 構成] の列を返す。
// 生成器を変えたとき（regenerated が真を返すとき）は、出力が変わった全てのプラグインの版も要る。
function owners(root, changed, known, regenerated) {
  return changed.flatMap(path => {
    const { structure, kind, plugin, version } = classify(root, path, known)
    if (version !== 'required' && !(kind === 'distribution' && regenerated())) return []
    // 名前として正しくないものは、プラグインとして公開できない。
    return (kind === 'shared' ? dependents(root, path) : [plugin]).filter(name => /^[A-Za-z0-9][A-Za-z0-9._-]*$/.test(name)).map(name => [name, structure])
  })
}

// 1 つのプラグインを、比べる相手と照らす。files は { path, now, then } の列。then は、相手にあるマニフェスト { path, state, version } の列。
function judge(root, plugin, structure, label, files) {
  const items = []
  const tell = (code, text, about) => items.push({ code, skills: ['plugin-toolkit'], detail: `${shown(plugin)}: ${text}（${about.map(({ path }) => shown(path)).join('、')}）` })
  const present = files.filter(({ now }) => now.state !== 'absent')
  if (!present.length) {
    // 相手にも無いか、プラグインごと無くなったのなら、照合するものは無い。
    if (files.some(({ then }) => then.length) && isFolder(root, folderOf(structure, plugin))) tell('VERSION_UNREADABLE', 'マニフェストを読めない', files)
    return items
  }
  const broken = present.filter(({ now }) => now.state === 'unreadable')
  if (broken.length) tell('VERSION_UNREADABLE', 'マニフェストを読めない', broken)
  const odd = present.filter(({ now }) => now.state === 'invalid')
  if (odd.length) tell('VERSION_INVALID', '版が数値 3 要素でない', odd)

  const valid = present.filter(({ now }) => now.state === 'valid')
  const versions = [...new Set(valid.map(({ now }) => now.version))]
  if (versions.length > 1) tell('VERSION_MISMATCH', `版が ${versions.join(' と ')} に分かれている`, valid)
  const lost = valid.flatMap(({ then }) => then.filter(({ state }) => state !== 'valid'))
  if (lost.length) tell('BASE_UNREADABLE', `${label} の版を読めない`, lost)
  const stale = valid.flatMap(({ path, now: { version }, then }) => {
    const known = then.filter(({ state }) => state === 'valid').map(item => item.version)
    const top = known.reduce((a, b) => raised(b, a) ? b : a, known[0])
    return top === undefined || raised(version, top) ? [] : [{ path, version, top }]
  })
  if (stale.length) tell('VERSION_NOT_RAISED', `版 ${stale[0].version} は、${label} の ${stale[0].top} から上がっていない`, stale)
  return items
}

export function versionCheck({ worktree: root, paths, compare, base: given, until }) {
  if (!hasPlugins(root)) return [{ code: 'NOT_TARGET' }]
  const git = gitAt(root, until)
  const candidates = given ? [given] : Object.keys(branches)
  const commits = git.commits(['HEAD', ...candidates])
  const base = candidates.find(name => commits.includes(name))
  if (!commits.includes('HEAD')) return [{ code: 'BASE_UNAVAILABLE', detail: 'まだ commit が無い' }]
  if (given && !base) return [{ code: 'BASE_UNAVAILABLE', detail: '指定した基準のコミットが無い' }]

  const items = []
  const under = path => paths.some(item => !item || path === item || path.startsWith(item + '/'))
  let committed = []
  if (compare === 'stop') {
    const found = base && git.since(base, folders)
    if (found) committed = found
    else items.push({ code: 'BASE_UNAVAILABLE', detail: base ? `${branches[base] ?? '指定した基準'} と共通の祖先が無い` : 'origin/main も main も無い' })
  }
  const pending = compare === 'index' ? git.staged(folders)
    : compare === 'include' ? [...git.staged(folders), ...git.unsaved(folders, false).filter(under)]
      : git.unsaved(folders, compare !== 'all')

  // 生成器を変えたか。配布物とは別の commit に入れた変更も数える。
  const known = new Map()
  const touched = changed => changed.some(path => { const { kind, version } = classify(root, path, known); return kind === 'generator' && version === 'required' })
  let answer
  const regenerated = () => (answer ??= touched([...committed, ...pending]) || touched(git.unsaved([generator], true)) || touched((base && git.since(base, [generator])) ?? []))

  // commit した後に残る内容のうち、公開の枝と違うパス。
  function differing() {
    if (compare === 'index') return git.stagedFrom(base, folders)
    const working = git.workingFrom(base, folders, compare !== 'all' && compare !== 'include')
    if (compare === 'include') return [...git.stagedFrom(base, folders).filter(path => !under(path)), ...working.filter(under)]
    if (compare === 'stop' || !paths.length) return working
    return [...git.committedFrom(base, folders).filter(path => !under(path)), ...working.filter(under)]
  }
  // 公開の枝と違うプラグインか。新構成だけで見る（旧構成は、全てのコミットで上げる）。Git には、要るときに 1 回だけ尋ねる。
  let own
  const mine = plugin => !base || (own ??= new Set(owners(root, differing(), known, regenerated).filter(([, structure]) => structure === 'new').map(([name]) => name))).has(plugin)

  // 版の更新が要るプラグイン。名前 → { structure, reference }。旧構成は、未コミットの変更があれば HEAD と比べる。
  const plugins = new Map()
  for (const [changed, former] of [[committed, base], [pending, 'HEAD']]) {
    const chosen = paths.length && compare !== 'include' ? changed.filter(under) : changed
    for (const [plugin, structure] of owners(root, chosen, known, regenerated)) {
      if (structure === 'new' && !mine(plugin)) continue
      plugins.set(plugin, { structure, reference: structure === 'new' ? base ?? 'HEAD' : former })
    }
  }

  // Git から読むものは、まとめて 1 回で読む。
  const names = []
  const stored = name => { const at = names.push(name) - 1; return () => versionIn(contents[at]) }
  // 照合する版の置き場。: は索引、null は作業中の内容。
  const place = path => {
    if (compare === 'index') return ':'
    if (compare === 'include') return under(path) ? null : ':'
    return compare === 'stop' || !paths.length || under(path) ? null : 'HEAD:'
  }
  const files = [...plugins].flatMap(([plugin, { structure, reference }]) => manifestsOf(structure, plugin).map(path => ({
    plugin, path,
    now: place(path) === null ? () => versionIn(readText(root, path)) : stored(place(path) + path),
    then: (structure === 'new' ? [path, ...manifestsOf('old', plugin)] : [path]).map(item => ({ path: item, read: stored(`${reference}:${item}`) }))
  })))
  const contents = git.contents(names)
  for (const [plugin, { structure, reference }] of plugins) {
    if (Date.now() >= until) throw new HookFailure('TIME_LIMIT')
    const own = files.filter(file => file.plugin === plugin).map(({ path, now, then }) => ({
      path, now: now(), then: then.map(({ path, read }) => ({ path, ...read() })).filter(({ state }) => state !== 'absent')
    }))
    items.push(...judge(root, plugin, structure, reference === 'HEAD' ? 'HEAD' : branches[reference] ?? `基準 ${reference.slice(0, 12)}`, own))
  }
  return items
}
