// 配布先ごとの決まり。固定のデータと、そこから決まる起動の行だけを置く。
import { readFileSync } from 'node:fs'

const load = name => JSON.parse(readFileSync(new URL(name, import.meta.url), 'utf8'))
export const pluginSchemaUri = 'https://agent-plugins.org/schemas/1.0.0/plugin.schema.json'
export const mcpSchemaUri = 'https://agent-plugins.org/schemas/1.0.0/mcp.schema.json'
export const schemas = {
  plugin: load('./schemas/agent-plugins-1.0.0/plugin.schema.json'),
  mcp: load('./schemas/agent-plugins-1.0.0/mcp.schema.json'),
  ...Object.fromEntries(['targets', 'features', 'adapter', 'hooks', 'overlay', 'ledger'].map(name => [name, load(`./schemas/toolkit/${name}.schema.json`)]))
}
export const hookEvents = load('./hook-events.json')

export const skillLineLimit = 200
export const requirementsMarker = '<!-- generated:requirements -->'
export const guideMarker = '<!-- generated:host -->'
export const hostNotes = 'references/host.md'

// 配布ルートの直下に置いてよいもの。ここに無ければ、その配布先への混入とみなす。
const common = ['skills', 'agents', 'references', 'scripts', 'assets', 'README.md', 'LICENSE', 'THIRD_PARTY_NOTICES.md', 'licenses']
export const outputRules = {
  portable: { allowed: ['plugin.json', 'mcp.json', ...common], manifest: 'plugin.json', mcp: 'mcp.json', hooks: null },
  codex: { allowed: ['plugin.json', 'mcp.json', 'com.openai', ...common], manifest: 'plugin.json', mcp: 'mcp.json', hooks: 'com.openai/hooks', namespace: 'com.openai' },
  copilot: { allowed: ['plugin.json', 'mcp.json', 'com.github.copilot', ...common], manifest: 'plugin.json', mcp: 'mcp.json', hooks: 'com.github.copilot/hooks', namespace: 'com.github.copilot' },
  'claude-code': { allowed: ['.claude-plugin', '.mcp.json', 'hooks', 'commands', ...common], manifest: '.claude-plugin/plugin.json', mcp: '.mcp.json', hooks: 'hooks' }
}

// 直下に置けるもののうち、ディレクトリのもの。ほかは通常のファイル。
const folders = new Set(['skills', 'agents', 'references', 'scripts', 'assets', 'licenses', 'evals', 'commands', 'hooks', '.claude-plugin', 'com.openai', 'com.github.copilot'])
export const isFolderEntry = entry => folders.has(entry)

// ホストの名前と、対応する版と面。最低対応版は、生成するものが頼る機能の下限で、これより低い版は指定できない。
// 確かめた版と、未実測であることは、台帳からルートの README に書く。配布物に書くと、実測に合格しただけで配布物が変わる。
export const hosts = {
  portable: { name: 'Agent Plugins v1.0.0 に対応したクライアント', minimumVersion: null },
  codex: { name: 'Codex', minimumVersion: '0.175.0', surfaces: ['CLI', 'desktop（手動導入）'] },
  copilot: { name: 'GitHub Copilot CLI', minimumVersion: '1.0.129', surfaces: ['CLI'] },
  'claude-code': { name: 'Claude Code', minimumVersion: '2.1.295', surfaces: ['端末', 'デスクトップアプリ'], requirements: ['Windows では Git Bash が要る。Git Bash の無い Windows は対象外'] }
}

// 共通の本文で前提にしない、特定のホストの変数・道具・設定の場所（ADR-102）。PLUGIN_ROOT と PLUGIN_DATA は規格の変数なので、含めない。
export const hostWords = /CLAUDE_(?:PLUGIN|SKILL|CONFIG_DIR|PROJECT)|\b(?:CODEX_HOME|COPILOT_[A-Z]+(?:_[A-Z]+)*)\b|\.(?:claude|codex|copilot)[\\/]|\bAskUserQuestion\b|\bSkill\(/

// 掲載の条件に数える、実機の試験（段 c）。機能の種類ごとに決める（docs/restructure/test-plan.md）。守りは、止めることを確かめる試験だけを数える。
export const evidenceTests = {
  skill: ['V100-03', 'V100-09'], mcp: ['V100-04', 'V100-05', 'V100-09', 'V100-17'], guard: ['V100-08'], hook: ['V100-06', 'V100-07', 'V100-08', 'V100-09']
}

// 正本の側で置いてよいもの。
export const coreEntries = ['plugin.json', 'README.md', 'LICENSE', 'THIRD_PARTY_NOTICES.md', 'licenses', 'features.json', 'mcp.json', 'skills', 'agents', 'scripts', 'references', 'assets', 'evals']
export const coreRequired = ['plugin.json', 'README.md', 'LICENSE']
export const skillEntries = ['SKILL.md', 'README.md', 'references', 'scripts', 'assets', 'evals']
export const skillRequired = ['SKILL.md', 'README.md']
export const adapterEntries = {
  portable: ['adapter.json', 'readme.md', 'host.md'],
  codex: ['adapter.json', 'readme.md', 'host.md', 'hooks.json', 'run.mjs', 'skills'],
  copilot: ['adapter.json', 'readme.md', 'host.md', 'hooks.json', 'run.mjs', 'skills'],
  'claude-code': ['adapter.json', 'readme.md', 'host.md', 'hooks.json', 'run.mjs', 'skills', 'agents', 'commands']
}
export const adapterRequired = ['adapter.json', 'readme.md']
// scripts/ の直下で使わない名前。lib は、複数の業務が読み込む部品に限って認める。
export const forbiddenScriptFolders = ['knowledge', 'bin', 'py', 'sh', 'mjs', 'js', 'ps1']
// ルートの assets/ を使ってよいプラグイン（ADR-107）
export const assetPlugins = ['convert-doc']

// 制限の種類と、それを表す frontmatter の項目。項目を持たない配布先には、その Skill を出せない。
export const restrictionFields = {
  internal: { 'claude-code': ['user-invocable', value => value === false], copilot: ['user-invocable', value => value === false] },
  manual: { 'claude-code': ['disable-model-invocation', value => value === true], copilot: ['disable-model-invocation', value => value === true] },
  'deny-tools': { 'claude-code': ['disallowed-tools', value => value.length > 0] }
}

// Skill の frontmatter に重ねてよい項目。
export const skillOverlayFields = {
  portable: [],
  codex: [],
  copilot: ['allowed-tools', 'user-invocable', 'disable-model-invocation', 'argument-hint'],
  'claude-code': ['allowed-tools', 'disallowed-tools', 'user-invocable', 'disable-model-invocation', 'argument-hint', 'arguments', 'when_to_use', 'trigger', 'model', 'effort', 'context', 'agent', 'background', 'shell', 'paths']
}
// 役割定義に重ねてよい項目。Claude Code は、プラグインの役割定義の permissionMode・hooks・mcpServers・initialPrompt を無視する。
export const agentOverlayFields = ['model', 'tools', 'disallowedTools', 'effort', 'maxTurns', 'skills', 'memory', 'memory_scope', 'background', 'isolation', 'color']

// manifest のうち生成器が決める項目。adapter.json の manifest には書けない。
export const managedManifestFields = {
  codex: ['interface', 'hooks', 'skills', 'mcpServers'],
  copilot: [],
  'claude-code': ['$schema', 'name', 'version', 'description', 'author', 'homepage', 'repository', 'license', 'keywords', 'dependencies', 'skills', 'commands', 'agents', 'hooks', 'mcpServers', 'category', 'extensions']
}
export const allowedManifestFields = { codex: ['apps', 'onboardingSkill'], copilot: [] }

// --- フックの起動の行と、ランチャーの読む一覧（ADR-105） ---------------------------------------------------

const roots = { 'claude-code': ['${CLAUDE_PLUGIN_ROOT}'], codex: ['${PLUGIN_ROOT}', '${PLUGIN_ROOT}'], copilot: ['$COPILOT_PLUGIN_ROOT', '$env:COPILOT_PLUGIN_ROOT'] }
const powershell = 'C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File'

// 入口と同じフォルダに置く一覧。プラグインの名前と、機能とイベントごとの目印を、ランチャーが 1 行ずつ読む。途中で切れた一覧は、end が無いので分かる。
// 目印を登録の行に書かないのは、守りが止めたときに、ホストが登録の行を付けてモデルへ渡すため。記録の置き場所がモデルに届く。
export const launchList = 'launch.txt'
export function launchLines(plugin, features, registered) {
  const lines = Object.entries(registered).flatMap(([id, events]) => events.flatMap(event => {
    const { markers, markerBase } = features[id]
    const base = markerBase === 'legacy-claude' ? '.claude' : '.agent'
    return (markers?.[event] ?? []).map(marker => `marker ${id} ${event} ${base}/.local/plugins/${plugin}/${marker}`)
  }))
  return [`plugin ${plugin}`, ...lines, 'end', ''].join('\n')
}
// 一覧の、形の正しくない行。無ければ []。登録は「<機能 ID> <イベント>」の集まり。
export function launchProblems(text, plugin, registered) {
  const [first, ...rest] = text.split('\n')
  const end = rest.splice(-2).join('\n') === 'end\n'
  const area = new RegExp(`^\\.(?:agent|claude)/\\.local/plugins/${plugin}/(.+)$`)
  const sound = line => {
    const [word, id, event, path, more] = line.split(' ')
    return word === 'marker' && more === undefined && registered.has(`${id} ${event}`) && new RegExp(schemas.features.$defs.marker.pattern).test(area.exec(path)?.[1] ?? '')
  }
  return [...(first === `plugin ${plugin}` ? [] : ['プラグインの名前の行']), ...rest.filter(line => !sound(line)), ...(end ? [] : ['終わりの行'])]
}

export function handler(target, id, feature, event, registered) {
  const [unix, windows] = roots[target]
  const tail = root => `${feature.kind} "${root}/${outputRules[target].hooks}/run.mjs" ${id} ${event}`
  const bash = `/bin/bash -p "${unix}/scripts/_shared/launch/launch.sh" ${tail(unix)}`
  const command = () => `${powershell} "${windows}/scripts/_shared/launch/launch.ps1" ${tail(windows)}`
  const onFailure = feature.kind === 'guard' ? 'block' : 'continue'
  if (target === 'claude-code') return { ...registered, command: bash, shell: 'bash', onFailure }
  if (target === 'codex') return { ...registered, command: bash, commandWindows: command(), onFailure }
  return { ...registered, bash, powershell: command() }
}

// 登録に書いてよい項目。起動の行と失敗のときの扱いは書けない。
export const handlerFields = {
  'claude-code': ['type', 'timeout', 'statusMessage'],
  codex: ['type', 'timeout', 'statusMessage', 'additionalContextLimit'],
  copilot: ['type', 'timeoutSec', 'matcher']
}
