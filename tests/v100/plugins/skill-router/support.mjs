// skill-router の試験で使う、検体のプラグイン・導入の記録・起こし方。ここには期待値を置かない。
// ホームは OS のアカウント情報から決まり、環境変数では替えられない。だから、設定フォルダとデータ領域の変数を、必ず一時の場所に向ける。
import assert from 'node:assert/strict'
import { copyFileSync, cpSync, existsSync, mkdirSync, readdirSync, readFileSync, realpathSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { delimiter, dirname, join } from 'node:path'
import { pathToFileURL } from 'node:url'
import { distributionOf, fire } from '../../support/fire.mjs'
import { initialize, launch, temporary, windows } from '../../support/repo.mjs'

export const name = 'skill-router'
// 埋め込みの依存（fastembed など）は入れない。推薦と索引は、標準ライブラリだけの Python で動く。
export const python = process.env.V100_PLUGIN_PYTHON
export const withPython = python ? {} : { skip: '環境変数 V100_PLUGIN_PYTHON に、Python 3.11 以上の絶対パスを渡すと動く' }
export const bash = windows ? 'C:\\Program Files\\Git\\bin\\bash.exe' : '/bin/bash'
export const scriptsOf = (host, root = distributionOf(name, host)) => join(root, 'scripts')
export const part = (path, root) => import(pathToFileURL(join(scriptsOf('claude', root), path)).href)

export function put(path, content) {
  mkdirSync(dirname(path), { recursive: true })
  writeFileSync(path, typeof content === 'string' || Buffer.isBuffer(content) ? content : JSON.stringify(content))
  return path
}

// --- 検体のプラグイン -----------------------------------------------------------------------------------------

// 利用者の端末に置かれる 2 つの形。旧構成は plugins/<名前>/、新構成は distributions/<対象>/<名前>/ の写し。
// 新構成の Codex 版は、ルートに標準の plugin.json を持ち、.codex-plugin/ を持たない。評価例（evals/）は旧構成だけが持つ。
export const schema = 'https://agent-plugins.org/schemas/1.0.0/plugin.schema.json'
export const skillText = (skill, description) => `---\nname: ${skill}\ndescription: ${description}\n---\n\n検体。\n`
const about = { version: '1.0.0', author: { name: 'Example Publisher' }, license: 'MIT' }
export const manifests = {
  old: {
    claude: plugin => ({ '.claude-plugin/plugin.json': { name: plugin, ...about, description: '検体' } }),
    codex: plugin => ({ '.codex-plugin/plugin.json': { name: plugin, ...about, description: '検体', skills: './skills/', interface: { displayName: plugin } } })
  },
  new: {
    claude: plugin => ({ '.claude-plugin/plugin.json': { name: plugin, ...about, version: '2.0.0', description: '検体' } }),
    codex: plugin => ({ 'plugin.json': { $schema: schema, name: plugin, ...about, version: '2.0.0', description: '検体', extensions: { 'com.openai': { interface: { displayName: plugin } } } } })
  }
}
// skills は { スキル名: 説明 }。files は、足すか差し替えるファイル。
export function placePlugin(folder, form, host, plugin, skills, files = {}) {
  const evals = form === 'old' ? Object.fromEntries(Object.keys(skills).map(skill => [`skills/${skill}/evals/README.md`, '# 評価\n'])) : {}
  const texts = Object.fromEntries(Object.entries(skills).map(([skill, description]) => [`skills/${skill}/SKILL.md`, skillText(skill, description)]))
  for (const [path, content] of Object.entries({ ...manifests[form][host](plugin), ...texts, ...evals, 'README.md': `# ${plugin}\n`, ...files })) if (content !== null) put(join(folder, path), content)
  return folder
}

// --- 端末 -----------------------------------------------------------------------------------------------------

// 使い捨ての端末 1 台。設定フォルダ・データ領域・開いたリポジトリを持つ。空白と日本語を含む場所に作る。
export function machine(t, host, { path = [], env: more = {} } = {}) {
  const place = realpathSync.native(temporary(t, 'v100-router-')), root = join(place, '端末 1')
  const repo = join(root, '対象 repo'), config = join(root, '.' + host), data = join(root, 'data')
  mkdirSync(repo, { recursive: true })
  initialize(repo)
  const base = host === 'codex' ? join(config, '.local/plugins/skill-router') : data
  const env = {
    CLAUDE_CONFIG_DIR: join(root, '.claude'), CODEX_HOME: join(root, '.codex'), CLAUDE_PLUGIN_DATA: data, PLUGIN_DATA: data, CLAUDE_PROJECT_DIR: repo,
    PATH: [...path, ...(python ? [dirname(python)] : []), process.env.PATH].join(delimiter), VIRTUAL_ENV: undefined,
    // Windows で、作業ディレクトリの実行ファイルを探させない変数。試験を起こした側にあっても、無い端末と同じ条件で動かす。
    NoDefaultCurrentDirectoryInExePath: undefined, ...more
  }
  const enabled = new Map()
  // 導入した状態にする。同じ名前を 2 度入れると、置き換える。folder を null にすると、導入の記録から外す。
  function install(plugin, folder, { market = 'market', on = true } = {}) {
    if (folder) enabled.set(`${plugin}@${market}`, { folder, on })
    else enabled.delete(`${plugin}@${market}`)
    const entries = [...enabled]
    if (host === 'codex') put(join(config, 'config.toml'), entries.map(([id, item]) => `[plugins."${id}"]\nenabled = ${item.on}\n`).join('\n'))
    else {
      put(join(config, 'settings.json'), { enabledPlugins: Object.fromEntries(entries.map(([id, item]) => [id, item.on])) })
      put(join(config, 'plugins/installed_plugins.json'), { version: 2, plugins: Object.fromEntries(entries.map(([id, item]) => [id, [{ scope: 'user', installPath: item.folder, version: '1.0.0' }]])) })
    }
  }
  const cache = (plugin, version, market = 'market') => join(config, 'plugins/cache', market, plugin, version)
  // いまの索引。設定の場所と案件の組ごとに 1 つできる。
  function indexed() {
    const [file] = readdirSync(base).filter(path => /^index-[0-9a-f]{32}\.json$/.test(path))
    const index = JSON.parse(readFileSync(join(base, file), 'utf8'))
    return { ...index, names: index.skills.map(skill => skill.qualified_name).sort() }
  }
  // 自分自身を、ホストが導入する形（plugins/cache/<市場>/<名前>/<版>/）で置き、そのルートを返す。
  function installSelf(market = 'market', folder = 'plugins/cache') {
    const to = join(config, folder, market, name, '3.0.0')
    cpSync(distributionOf(name, host), to, { recursive: true })
    return to
  }
  const event = (event, more) => ({ session_id: 'sample', cwd: repo, hook_event_name: event, ...more })
  const run = async (input, options = {}) => (await fire(name, host, input, { cwd: repo, ...options, env: { ...env, ...options.env } }))[0]
  return {
    host, root, repo, config, data, base, env, install, cache, run, indexed, installSelf, mark: join(place, 'ran'),
    start: (source = 'startup', options) => run(event('SessionStart', { source }), options),
    ask: (prompt, options) => run(event('UserPromptSubmit', { prompt }), options),
    // 操作の入口。スキルの手順と同じ引数で起こす。as は、違うホストを指定するとき。
    operate: (args, { package: from, as = host, cwd = repo, env: other } = {}) => launch(process.execPath, [join(scriptsOf(host, from), 'commands/router.mjs'), as, ...args], { cwd, env: { ...env, ...other } })
  }
}

// node だけがあるフォルダ。Git の無い端末に見立てるときの PATH に使う。
export function onlyNode(folder) {
  if (windows) return dirname(process.execPath)
  mkdirSync(folder, { recursive: true })
  symlinkSync(process.execPath, join(folder, 'node'))
  return folder
}

// 実行されると、印のファイルを残す偽の命令。Windows では .bat にする。.bat を起こさない git と node では、必ず失敗する .exe も置き、
// 使われれば、その後の処理が失敗して分かるようにする。mark は、cmd の文字コードに左右されないように、英数字だけの場所（machine の mark）にする。
export async function trap(folder, command, mark) {
  const path = put(join(folder, command + (windows ? '.bat' : '')), windows ? `@echo off\r\necho x>"${mark}"\r\nexit /b 91\r\n` : `#!/bin/sh\necho x > "${mark}"\nexit 91\n`)
  if (windows) await launch('C:\\Windows\\System32\\cmd.exe', ['/d', '/c', 'call', path])
  else {
    await launch('/bin/chmod', ['755', path])
    await launch(path, [])
  }
  assert.ok(existsSync(mark), '試験の準備の誤り: 罠が動いても、印が残らない')
  rmSync(mark)
  if (windows && !command.startsWith('python')) copyFileSync('C:\\Windows\\System32\\whoami.exe', join(folder, command + '.exe'))
}
