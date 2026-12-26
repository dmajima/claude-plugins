// 配布物が利用者とモデルに見せるもの。増えたものを、公開範囲の拡大として数える（設計書 8.2 節）。
import { decode, gitBlobs, gitTree, outputOf, sha256 } from './files.mjs'
import { hookEvents, outputRules, restrictionFields } from './rules.mjs'
import { redact } from './secrets.mjs'
import { parseFrontmatter } from './text.mjs'

const words = value => (Array.isArray(value) ? value : String(value).split(/[,\s]+(?![^(]*\))/)).map(item => item.trim()).filter(Boolean)
const parseJson = data => { try { return JSON.parse(decode(data)) } catch { return null } }
// 旧構成のファイルには、BOM と CRLF のものがある。
const fields = data => { try { return parseFrontmatter(decode(data).replace(/^\uFEFF/, '').replace(/\r\n?/g, '\n')).fields } catch { return {} } }

// 禁じている道具。減ると、できることが増える。expansions が、減った分を「allowed-again」として数える。
const denied = '-denied-tool:'

// 接続先。問い合わせ文字列と利用者情報には、秘密値が入り得る。値は書かず、違いが分かるように要約値を添える。
function placeOf(url) {
  let parts
  try { parts = new URL(url) } catch { return redact(url) }
  const bare = redact(parts.origin + parts.pathname)
  const hidden = parts.search || parts.hash || parts.username || parts.password || bare.includes('***')
  return hidden ? `${bare}（書いていない部分の要約値 ${sha256(url).slice(0, 12)}）` : url
}

// files は Map(パス → 内容)。「種別:名前」の集合を返す。
export function exposureOf(target, files) {
  const found = new Set()
  for (const [path, data] of files) {
    const skill = /^skills\/([^/]+)\/SKILL\.md$/.exec(path)?.[1]
    if (skill) {
      found.add(`skill:${skill}`)
      const extra = fields(data)
      for (const tool of extra['allowed-tools'] === undefined ? [] : words(extra['allowed-tools'])) found.add(`allowed-tool:${skill}:${tool}`)
      for (const tool of extra['disallowed-tools'] === undefined ? [] : words(extra['disallowed-tools'])) found.add(`${denied}${skill}:${tool}`)
      // 制限が無いことも、見せている範囲として数える。制限を外すと 1 件増える。
      for (const [kind, by] of Object.entries(restrictionFields)) {
        const field = by[target]
        if (field && !(Object.hasOwn(extra, field[0]) && field[1](extra[field[0]] === 'true' ? true : extra[field[0]] === 'false' ? false : extra[field[0]]))) found.add(`unrestricted:${skill}:${kind}`)
      }
    }
    const command = /^commands\/([^/]+)\.md$/.exec(path)?.[1]
    if (command) found.add(`command:${command}`)
    const agent = /^agents\/([^/]+)\.md$/.exec(path)?.[1]
    if (agent) {
      const tools = fields(data).tools
      for (const tool of tools === undefined ? [] : words(tools)) found.add(`agent-tool:${agent}:${tool}`)
      if (tools === undefined && target === 'claude-code') found.add(`agent-tool:${agent}:*`)
    }
  }
  const rules = outputRules[target]
  if (rules.hooks) {
    for (const [event, groups] of Object.entries(parseJson(files.get(`${rules.hooks}/hooks.json`) ?? Buffer.from('null'))?.hooks ?? {})) {
      for (const group of groups) {
        for (const part of String(group.matcher ?? '*').split('|')) found.add(`hook:${event}:${part}`)
        // 同じイベントと matcher に別の機能を足したときと、助言を守りに変えたときも、1 件増える。
        for (const item of group.hooks ?? [group]) {
          const [, kind, id] = / (advice|context|lifecycle|guard) "[^"]+" ([a-z0-9-]+)/.exec(item.command ?? item.bash ?? '') ?? []
          if (id) found.add(`hook-feature:${id}:${kind}`)
        }
      }
    }
  }
  for (const [id, server] of Object.entries(parseJson(files.get(rules.mcp) ?? Buffer.from('null'))?.mcpServers ?? {})) found.add(`mcp:${id}:${server.command ?? placeOf(server.url)}`)
  return found
}

// 旧構成の plugins/<名前> が、同じホストに見せていたもの。最初の生成で、何が増えたかを比べる基準になる。
export function legacyExposure(target, files) {
  const found = new Set()
  const host = { 'claude-code': 'claude', codex: 'codex' }[target]
  if (!host) return found
  const manifest = parseJson(files.get(`.${host}-plugin/plugin.json`) ?? Buffer.from('null'))
  if (!manifest) return found
  const renamed = new Map([...files].map(([path, data]) => [path.replace(/^adapters\/claude-commands\//, 'commands/'), data]))
  const only = /^\.\/skills\/([a-z0-9-]+)\/?$/.exec(manifest.skills)?.[1]
  const visible = new Map([...renamed].filter(([path]) => (target === 'claude-code' || !path.startsWith('commands/')) && (!only || !path.startsWith('skills/') || path.startsWith(`skills/${only}/`)) && !path.endsWith('.json')))
  for (const item of exposureOf(target, visible)) found.add(item)
  const hooks = parseJson(files.get(`adapters/${target}.json`) ?? files.get('hooks/hooks.json') ?? Buffer.from('null'))
  for (const [event, groups] of Object.entries(hooks?.hooks ?? {})) for (const group of groups) for (const part of String(group.matcher ?? '*').split('|')) found.add(`hook:${event}:${part}`)
  return found
}

function filesAt(root, commit, directory) {
  const tree = gitTree(root, commit, directory)
  const blobs = gitBlobs(root, tree.map(entry => entry.oid))
  return new Map(tree.map(entry => [entry.path, blobs.get(entry.oid)]))
}

// 基準のコミットと比べて増えたもの。「<配布先>/<種別>:<名前>」の一覧。
export function expansions(root, base, name, outputs) {
  const grown = []
  for (const output of outputs) {
    let before = exposureOf(output.target, filesAt(root, base, outputOf(output.target, name)))
    // 旧構成のフックには機能 ID が無いので、イベントと matcher だけで比べる。
    const legacy = !before.size
    if (legacy) before = legacyExposure(output.target, filesAt(root, base, `plugins/${name}`))
    const after = exposureOf(output.target, output.files)
    for (const item of before) {
      const [skill, tool] = item.startsWith(denied) ? item.slice(denied.length).split(/:(.*)/s) : []
      if (skill && !after.has(item) && after.has(`skill:${skill}`) && [...after].some(other => other.startsWith(`${denied}${skill}:`))) grown.push(`${output.target}/allowed-again:${skill}:${tool}`)
    }
    for (const item of after) {
      if (item.startsWith(denied) || (legacy && before.size && item.startsWith('hook-feature:'))) continue
      // 新しい Skill そのものを数えるので、その Skill に制限が無いことは重ねて数えない。
      const fresh = /^unrestricted:([^:]+):/.exec(item)?.[1]
      if (!before.has(item) && !(fresh && !before.has(`skill:${fresh}`))) grown.push(`${output.target}/${item}`)
    }
  }
  return grown.sort()
}

export { filesAt, hookEvents }
