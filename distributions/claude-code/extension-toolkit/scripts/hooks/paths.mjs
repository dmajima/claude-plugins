// 変更されたパスが、どのプラグインの何に当たるか。推奨するスキルと、版の更新が要るかも、ここの表だけで決める。
//
// sources/<名前>/targets.json があるプラグインを新構成、無いものを旧構成として、プラグインごとに見分ける。
// パスは作業ツリーのルートからの相対で見る。無関係なリポジトリの sources/ や plugins/ は、どちらの構成にも当てない。
import { lstatSync, readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { HookFailure } from '../_shared/launch/entry.mjs'

export const catalogs = ['.claude-plugin/marketplace.json', '.agents/plugins/marketplace.json', '.github/plugin/marketplace.json']
export const targets = ['portable', 'codex', 'copilot', 'claude-code']
const sizeLimit = 1024 * 1024

// --- 表 ------------------------------------------------------------------------------------------------------
// どれも上から順に見て、最初に合った行を使う。

// sources/<名前>/core/ の中。3 つ目は、場所の表と違うときの版の更新。
const core = [
  [/^(?:skills\/[^/]+\/)?evals\//, 'skill-toolkit', 'not-required'], // 配布物に含めない
  [/(?:^|\/)README\.md$/, 'readme-toolkit'],
  [/^LICENSE$/, 'mit-license-toolkit'],
  [/^skills\//, 'skill-toolkit'],
  [/^agents\//, 'agent-toolkit'],
  [/^(?:scripts\/hooks\/|features\.json$)/, 'hook-toolkit'],
  [/^scripts\/setup\//, 'environment-setup-toolkit'],
  [/^scripts\/native\//, 'native-toolkit'],
  [/^/, 'plugin-toolkit']
]
// client-adapters/<対象>/<名前>/ の中
const adapter = [
  [/^(?:hooks\.json|run\.mjs)$/, 'hook-toolkit'],
  [/^commands\//, 'command-toolkit'],
  [/^skills\//, 'skill-toolkit'],
  [/^agents\//, 'agent-toolkit'],
  [/^readme\.md$/, 'readme-toolkit'],
  [/^/, 'plugin-toolkit']
]
// 旧構成の plugins/<名前>/ の中
const former = [
  [/(?:^|\/)(?:\.(?:claude|agent)\/\.local|\.git|tmp)\//, null], // 作業領域と一時ファイルは案内しない
  [/(?:^|\/)(?:\.claude-plugin|\.agents\/plugins)\/marketplace\.json$/, 'marketplace-toolkit'], // 雛形など
  [/^LICENSE$/, 'mit-license-toolkit'],
  [/(?:^|\/)SKILL\.md$/, 'skill-toolkit'],
  [/(?:^|\/)(?:commands|adapters\/claude-commands)\/[^/]+\.md$/, 'command-toolkit'],
  [/(?:^|\/)agents\/[^/]+\.(?:md|toml)$/, 'agent-toolkit'],
  [/(?:^|\/)(?:hooks|adapters)\/[^/]+\.(?:json|sh)$/, 'hook-toolkit'],
  [/(?:^|\/)README\.md$/, 'readme-toolkit'],
  [/(?:^|\/)\.(?:claude|codex)-plugin\/plugin\.json$/, 'plugin-toolkit'],
  [/(?:^|\/)references\/scripts\/setup\//, 'environment-setup-toolkit'],
  [/(?:^|\/)(?:references|evals|skills)\//, 'skill-toolkit'],
  [/^/, 'plugin-toolkit']
]

// 場所。[構成, 種類, パス, 版の更新, スキルか中の表, 知らせ]
const anyTarget = `(?:${targets.join('|')})`
const places = [
  ['new', 'catalog', /^\.(?:claude-plugin|agents\/plugins|github\/plugin)\/marketplace\.json$/, 'none', 'marketplace-toolkit'],
  ['new', 'shared', /^sources\/_shared\/[^/]+\/(?<rest>.+)/s, 'required', 'native-toolkit'],
  ['new', 'targets', /^sources\/(?<plugin>[^/]+)\/targets\.json$/, 'required', 'plugin-toolkit'],
  ['new', 'generator', /^sources\/(?<plugin>extension-toolkit)\/core\/(?<rest>scripts\/native\/.+)/s, 'required', 'native-toolkit'],
  ['new', 'core', /^sources\/(?<plugin>[^/]+)\/core\/(?<rest>.+)/s, 'required', core],
  ['new', 'adapter', new RegExp(`^client-adapters/${anyTarget}/(?<plugin>[^/]+)/(?<rest>.+)`, 's'), 'required', adapter],
  ['new', 'distribution', new RegExp(`^distributions/${anyTarget}/(?<plugin>[^/]+)/.`, 's'), 'none', null, 'GENERATED_EDIT'],
  ['new', 'frozen', /^plugins\/(?<plugin>[^/]+)\/./s, 'none', null, 'FROZEN_EDIT'],
  ['old', 'catalog', /^\.(?:claude-plugin|agents\/plugins)\/marketplace\.json$/, 'none', 'marketplace-toolkit'],
  ['old', 'plugin', /^plugins\/(?<plugin>[^/]+)\/(?<rest>.+)/s, 'required', former]
]

// --- 作業ツリーの中のファイル --------------------------------------------------------------------------------

// リンクを通らずにたどり着くもの。無ければ null。
function located(root, path) {
  let current = root
  let info = null
  for (const part of path.split('/')) {
    current = join(current, part)
    info = lstatSync(current, { throwIfNoEntry: false })
    if (!info || info.isSymbolicLink()) return null
  }
  return { path: current, info }
}
export const isFile = (root, path) => located(root, path)?.info.isFile() ?? false
export const isFolder = (root, path) => located(root, path)?.info.isDirectory() ?? false
// 中身。通常のファイルとして読めないか、大きすぎれば null。
export function readText(root, path) {
  const found = located(root, path)
  return found?.info.isFile() && found.info.size <= sizeLimit ? readFileSync(found.path, 'utf8') : null
}
const folders = (root, path) => isFolder(root, path)
  ? readdirSync(join(root, path), { withFileTypes: true }).filter(entry => entry.isDirectory()).map(entry => entry.name) : []

const targetsOf = plugin => `sources/${plugin}/targets.json`
const formerManifests = plugin => ['.claude-plugin', '.codex-plugin'].map(folder => `plugins/${plugin}/${folder}/plugin.json`)
// 版を書くファイル。旧構成ではホストごとに 1 つで、片方だけのこともある。
export const manifestsOf = (structure, plugin) => structure === 'new' ? [`sources/${plugin}/core/plugin.json`] : formerManifests(plugin)
export const folderOf = (structure, plugin) => `${structure === 'new' ? 'sources' : 'plugins'}/${plugin}`

// targets.json の中身。読めなければ null。
function selectionOf(root, plugin) {
  try { return JSON.parse(readText(root, targetsOf(plugin)).replace(/^\uFEFF/, '')) } catch { return null }
}

const newPlugins = root => folders(root, 'sources').filter(plugin => isFile(root, targetsOf(plugin)))
// 版を照合できるプラグインが 1 つでもあるか。
export const hasPlugins = root => newPlugins(root).length > 0 ||
  folders(root, 'plugins').some(plugin => formerManifests(plugin).some(path => isFile(root, path)))

// 共有の正本（sources/_shared/<名前>/）を使う全てのプラグイン。
export function dependents(root, path) {
  const shared = path.split('/')[2]
  return newPlugins(root).filter(plugin => {
    const used = selectionOf(root, plugin)?.shared
    if (!Array.isArray(used)) throw new HookFailure('TARGETS_UNREADABLE')
    return used.includes(shared)
  })
}

// --- 配布物に入れない試験 ------------------------------------------------------------------------------------

// 試験のファイルか。path は、core/ か共有の正本のフォルダからの相対。生成器の testPath（native/model.mjs）と同じ条件にする。
// Skill の名前の段は数えない（test という名前の Skill もある）。
export function testPath(path) {
  const rest = path.replace(/^skills\/[^/]+\//, '')
  return /(^|\/)(tests?|__tests__)\//.test(rest) || /(^|\/)(test_[^/]+\.(py|sh)|[^/]+\.test\.(mjs|js|cjs|ts))$/.test(rest)
}
// 導入先の自己診断のために、配布物に入れる試験か。宣言は、試験のファイルか、試験だけを置くフォルダ（native/model.mjs の bundledTest と同じ）。
// targets.json を読めなければ、どれも入るものとみなす。
function bundledTests(root, plugin) {
  const selection = plugin === null ? {} : selectionOf(root, plugin)
  if (!selection) return () => true
  const items = [selection.bundle?.tests ?? []].flat()
  return path => items.some(item => path === item || path.startsWith(item + '/'))
}
// 生成器が試験を除く場所
const withheld = ['shared', 'generator', 'core']

// --- 見分け方 ------------------------------------------------------------------------------------------------

// root は作業ツリーのルート、path はそこからの / 区切りの相対。known には、続けて呼ぶときに同じ Map を渡す。
// 対象でないパスは、structure が null になる。
export function classify(root, path, known = new Map()) {
  const recall = (key, find) => known.get(key) ?? known.set(key, find()).get(key)
  // これから作るファイルも、あるものとして見る。
  const has = file => file === path || recall(file, () => isFile(root, file))
  const applies = (structure, plugin) => {
    if (structure === 'new') return plugin ? has(targetsOf(plugin)) : recall('', () => newPlugins(root).length > 0)
    return !plugin || [...formerManifests(plugin), ...catalogs].some(has)
  }
  for (const [structure, kind, pattern, version, inside, notice = null] of places) {
    const match = pattern.exec(path)
    const { plugin = null, rest = '' } = match?.groups ?? {}
    if (!match || !applies(structure, plugin)) continue
    const [, skill, override] = Array.isArray(inside) ? inside.find(([part]) => part.test(rest)) : [null, inside]
    const test = withheld.includes(kind) && testPath(rest) && !recall(`${plugin} の試験`, () => bundledTests(root, plugin))(rest)
    return { structure, kind, plugin, skills: skill ? [skill] : [], version: test ? 'not-required' : override ?? version, notice }
  }
  return { structure: null, kind: null, plugin: null, skills: [], version: 'none', notice: null }
}
