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

// --- フックの起動の行（ADR-105） --------------------------------------------------------------------------

const roots = { 'claude-code': ['${CLAUDE_PLUGIN_ROOT}'], codex: ['${PLUGIN_ROOT}', '${PLUGIN_ROOT}'], copilot: ['$COPILOT_PLUGIN_ROOT', '$env:COPILOT_PLUGIN_ROOT'] }
const powershell = 'C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File'

export function markerPaths(plugin, feature, event) {
  if (!feature.markers || feature.markers === 'always') return []
  const base = feature.markerBase === 'legacy-claude' ? '.claude' : '.agent'
  return (feature.markers[event] ?? []).map(marker => `${base}/.local/plugins/${plugin}/${marker}`)
}

export function handler(target, plugin, id, feature, event, registered) {
  const [unix, windows] = roots[target]
  const tail = root => [feature.kind, `"${root}/${outputRules[target].hooks}/run.mjs"`, id, ...markerPaths(plugin, feature, event).map(path => `"${path}"`)].join(' ')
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
