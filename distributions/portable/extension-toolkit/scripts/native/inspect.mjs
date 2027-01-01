// 配布物（生成した結果か、置いてあるもの）を、ファイルの内容だけから検査する。正本は見ない。
import { decode, outputOf } from './files.mjs'
import { bundledTest, checkKind, checkSkillText, checkTexts, testPath } from './model.mjs'
import { hostNotes, hostWords, launchList, launchProblems, mcpSchemaUri, outputRules, schemas } from './rules.mjs'
import { validateSchema } from './schema.mjs'
import { findExpansion, findInvisible, isExternal, isText, links, proseLines, resolveLink } from './text.mjs'

const parseJson = data => { try { return JSON.parse(decode(data)) } catch { return undefined } }
// 文字として読めないファイルは、checkTexts が報告する。ほかの検査では、空として扱う。
const readable = data => { try { return decode(data) } catch { return '' } }
// 雛形は、写した先で解決する相対パスを含む。
const template = path => /^references\/templates\/|^skills\/[^/]+\/(assets|references\/templates?)\//.test(path)

export function inspectOutput(target, name, files, report, model = null) {
  const root = outputOf(target, name)
  const rules = outputRules[target]
  checkTexts(files, root, report)
  for (const path of files.keys()) {
    const entry = path.split('/')[0]
    if (!rules.allowed.includes(entry)) report.add('LAYOUT_FORBIDDEN', `${root}/${path}`)
    else checkKind(path, root, report, { standard: target !== 'claude-code' })
    if (/^skills\/[^/]+\/evals\//.test(path) || (testPath(path) && !bundledTest(model?.selection, path))) report.add('LAYOUT_FORBIDDEN', `${root}/${path}`, '評価と試験は配布しない')
    if (rules.namespace && path.startsWith(rules.namespace + '/') && !path.startsWith(rules.hooks + '/')) report.add('LAYOUT_FORBIDDEN', `${root}/${path}`)
    if (rules.hooks && path.startsWith(rules.hooks + '/') && !['hooks.json', 'run.mjs', launchList].includes(path.slice(rules.hooks.length + 1))) report.add('LAYOUT_FORBIDDEN', `${root}/${path}`)
  }
  for (const path of [rules.manifest, 'README.md', 'LICENSE']) if (!files.has(path)) report.add('LAYOUT_REQUIRED', `${root}/${path}`)

  const manifest = files.has(rules.manifest) ? parseJson(files.get(rules.manifest)) : null
  if (!files.has(rules.manifest) && target !== 'claude-code') report.add('MANIFEST_SCHEMA', `${root}/${rules.manifest}`, '無い')
  if (files.has(rules.manifest)) {
    const where = `${root}/${rules.manifest}`
    if (manifest === undefined) {
      report.add('SOURCE_JSON', where)
      if (target !== 'claude-code') report.add('MANIFEST_SCHEMA', where, 'JSON として読めない')
    } else {
      if (target !== 'claude-code') for (const problem of validateSchema(schemas.plugin, manifest)) report.add('MANIFEST_SCHEMA', where, `${problem.path} ${problem.message}`)
      if (manifest?.name !== name) report.add('NAME_MISMATCH', where, `${manifest?.name} と ${name}`)
      if (target !== 'codex' && manifest?.extensions !== undefined) report.add('LAYOUT_FORBIDDEN', where, 'extensions')
      if (target === 'codex') inspectCodex(manifest, files, where, report)
    }
  }
  inspectMcp(target, files, root, report)
  inspectHooks(target, name, files, root, report)

  for (const [path, data] of files) {
    if (!isText(path, data)) continue
    let text
    try { text = decode(data) } catch { continue }
    const where = `${root}/${path}`
    const hidden = findInvisible(text)
    if (hidden) report.add('INVISIBLE_TEXT', where, `${hidden.line} 行目の ${hidden.code}`)
    if (!path.endsWith('.md')) continue
    const verified = findVerified(text)
    if (verified) report.add('VERIFIED_VERSION', where, `${verified} 行目`)
    const skill = /^skills\/([^/]+)\/SKILL\.md$/.exec(path)?.[1]
    const parsed = skill ? checkSkillText(skill, text, where, report, { source: false }) : null
    if (parsed && !parsed.fields?.compatibility && usesScripts(skill, parsed.body, files)) report.add('SKILL_RUNTIME', where)
    // Skill の本文と、そこから読む資料は、全ての配布物で同じ。特定のホストの前提は、補足（host.md）に分ける。
    const word = skill || (path.startsWith('references/') && path !== hostNotes) || /^skills\/[^/]+\/references\//.test(path) ? hostWords.exec(skill ? parsed?.body ?? '' : text) : null
    if (word) report.add(skill ? 'HOST_SPECIFIC' : 'HOST_SPECIFIC_NOTE', where, word[0])
    const expansion = findExpansion(skill ? parsed?.body ?? '' : text)
    if (expansion) report.add(skill ? 'HOST_EXPANSION' : 'HOST_EXPANSION_NOTE', where, `${skill ? expansion.line + parsed.bodyLine - 1 : expansion.line} 行目の ${expansion.form}`)
    if (template(path)) continue
    for (const { line, raw } of links(text)) {
      if (isExternal(raw)) continue
      const resolved = resolveLink(path, raw)
      if (resolved === null) report.add('REFERENCE_FORM', where, `${line} 行目の ${raw}`)
      else if (!files.has(resolved.replace(/\/$/, '')) && ![...files.keys()].some(known => known.startsWith(resolved.replace(/\/?$/, '/')))) report.add('REFERENCE_BROKEN', where, `${line} 行目の ${raw}`)
    }
  }
  inspectDepth(files, root, report)
  inspectNotes(target, files, root, report, model)
}

// Skill の中か、プラグイン直下の同梱スクリプトを使うか。
const usesScripts = (skill, body, files) => [...files.keys()].some(path => path.startsWith(`skills/${skill}/scripts/`)) || /(?:^|[\s"'`(\/])scripts\/[\w./-]+\.(?:mjs|js|py|sh|ps1)\b/.test(body)

// 「動作を確認した版」に、版の番号が添えてある行。見出しなら次の見出しまで、表なら下の行も見る。コードの中の例は数えない。
function findVerified(text) {
  let table = false, section = false
  for (const { line: number, text: line } of proseLines(text)) {
    const row = line.trimStart().startsWith('|')
    const named = /動作を確認した版|確認済みの版|動作確認済み/.test(line)
    if (/^#{1,6}\s/.test(line)) section = named
    if ((named || section || (table && row)) && /\d+\.\d+/.test(line)) return number
    table = row && (table || named)
  }
  return null
}

function inspectCodex(manifest, files, where, report) {
  const extension = manifest?.extensions?.['com.openai']
  if (Object.keys(manifest?.extensions ?? {}).some(key => key !== 'com.openai')) report.add('LAYOUT_FORBIDDEN', where, 'com.openai のほかの名前空間')
  if (!extension) return
  if (extension.interface) {
    const derived = ['displayName', 'shortDescription', 'longDescription', 'developerName', 'category', ...(manifest.homepage ? ['websiteUrl'] : [])]
    for (const key of derived) if (typeof extension.interface[key] !== 'string' || !extension.interface[key].trim()) report.add('INTERFACE_FIELD', where, key)
  }
  const registered = files.has('com.openai/hooks/hooks.json')
  if (registered !== (extension.hooks === './com.openai/hooks/hooks.json') || (extension.hooks !== undefined && !registered)) report.add('HOOK_HANDLER', where, 'hooks の指定と、com.openai/hooks/hooks.json の有無が合わない')
}

function inspectMcp(target, files, root, report) {
  const path = outputRules[target].mcp
  if (!files.has(path)) return
  const where = `${root}/${path}`
  const value = parseJson(files.get(path))
  if (value === undefined) {
    if (target !== 'claude-code') report.add('MCP_SCHEMA', where, 'JSON として読めない')
    return report.add('SOURCE_JSON', where)
  }
  if (target === 'claude-code') {
    for (const [id, server] of Object.entries(value?.mcpServers ?? {})) {
      if (!['stdio', 'http'].includes(server?.type)) report.add('MCP_SSE', where, `${id} の type`)
      if (server?.cwd !== undefined) report.add('MCP_CLAUDE_CWD', where, id)
      const rest = JSON.stringify(server).replaceAll('${CLAUDE_PLUGIN_ROOT}', '').replaceAll('${CLAUDE_PLUGIN_DATA}', '')
      if (rest.includes('${')) report.add('MCP_CLAUDE_VARIABLE', where, id)
    }
    return
  }
  for (const problem of validateSchema(schemas.mcp, value)) report.add('MCP_SCHEMA', where, `${problem.path} ${problem.message}`)
  if (value?.$schema !== mcpSchemaUri) report.add('MCP_SCHEMA', where, 'manifest と違う版')
}

function inspectHooks(target, name, files, root, report) {
  const { hooks } = outputRules[target]
  if (!hooks || !files.has(`${hooks}/hooks.json`)) {
    for (const path of hooks ? [`${hooks}/run.mjs`, `${hooks}/${launchList}`] : []) if (files.has(path)) report.add('HOOK_HANDLER', `${root}/${path}`, '登録が無い')
    for (const path of files.keys()) if (/^scripts\/_shared\/launch\//.test(path) && !usesLauncher(files)) report.add('LAYOUT_FORBIDDEN', `${root}/${path}`, 'フックの無い配布先のランチャー')
    return
  }
  const where = `${root}/${hooks}/hooks.json`
  const value = parseJson(files.get(`${hooks}/hooks.json`))
  if (value === undefined) return report.add('SOURCE_JSON', where)
  const object = item => item !== null && typeof item === 'object' && !Array.isArray(item)
  if (!object(value) || !object(value.hooks) || !Object.values(value.hooks).every(groups => Array.isArray(groups) && groups.every(group => object(group) && (target === 'copilot' || (Array.isArray(group.hooks) && group.hooks.every(object)))))) return report.add('HOOK_HANDLER', where, '登録の形')
  const flat = Object.entries(value.hooks).flatMap(([event, groups]) => groups.flatMap(group => target === 'copilot' ? [{ event, group, item: group }] : group.hooks.map(item => ({ event, group, item }))))
  if (!flat.length) report.add('HOOK_HANDLER', where, '登録が空')
  const seen = []
  for (const { event, group, item } of flat) {
    const line = target === 'copilot' ? item.bash : item.command
    const shape = /^\/bin\/bash -p "([^"]+)\/scripts\/_shared\/launch\/launch\.sh" (advice|context|lifecycle|guard) "\1\/([^"]+)" ([a-z0-9-]+) ([A-Za-z]+)$/.exec(line ?? '')
    if (!shape || shape[3] !== `${hooks}/run.mjs` || shape[5] !== event) {
      report.add('HOOK_HANDLER', where, `${event} の起動の行`)
      continue
    }
    if (target !== 'copilot' && item.onFailure !== (shape[2] === 'guard' ? 'block' : 'continue')) report.add('HOOK_HANDLER', where, `${event} の onFailure`)
    if (target === 'claude-code' && item.shell !== 'bash') report.add('HOOK_HANDLER', where, `${event} の shell`)
    // 同じ判定が 1 回のイベントで 2 回出ないように、同じ機能の登録の matcher を重ねない。
    const matcher = (target === 'copilot' ? item.matcher : group.matcher) ?? ''
    const same = seen.filter(known => known.event === event && known.feature === shape[4]).map(known => overlaps(known.matcher, matcher))
    if (same.includes(true)) report.add('HOOK_HANDLER', where, `${event} の ${shape[4]} が、同じ対象で 2 回動く`)
    else if (same.includes(null)) report.add('HOOK_OVERLAP', where, `${event} の ${shape[4]}`)
    seen.push({ event, feature: shape[4], matcher })
  }
  for (const path of [`${hooks}/run.mjs`, `${hooks}/${launchList}`, ...['launch.sh', 'launch.ps1', 'entry.mjs', 'reasons.txt'].map(part => 'scripts/_shared/launch/' + part)]) if (!files.has(path)) report.add('FEATURE_FILE', `${root}/${path}`)
  const list = files.get(`${hooks}/${launchList}`)
  const wrong = list ? launchProblems(readable(list), name, new Set(seen.map(({ event, feature }) => `${feature} ${event}`))) : []
  if (wrong.length) report.add('HOOK_HANDLER', `${root}/${hooks}/${launchList}`, `一覧の形（${wrong.length} 行。例: ${wrong[0]}）`)
}

// 2 つの matcher が、同じ道具に当たり得るか。名前の並びでない正規表現は、相手の名前に当てて確かめる。両方とも正規表現なら、決められないので null。
function overlaps(a, b) {
  if (['', '*', '.*'].includes(a) || ['', '*', '.*'].includes(b) || a === b) return true
  const names = text => /^[\w-]+(?:\|[\w-]+)*$/.test(text) ? text.split('|') : null
  const hits = (pattern, list) => { try { return list.some(name => new RegExp(`^(?:${pattern})$`).test(name)) } catch { return false } }
  const [left, right] = [names(a), names(b)]
  return left || right ? Boolean((right && hits(a, right)) || (left && hits(b, left))) : null
}

// 正本の scripts/ は、全ての配布先に同じ内容で入れるので、フックの処理がランチャーの部品を読むプラグインと、材料として使うプラグイン
// （extension-toolkit）では、フックの無い配布先にも置く。どのスクリプトも使わないのに入っていれば、宣言の誤り。
function usesLauncher(files) {
  return [...files].some(([path, data]) => !path.startsWith('scripts/_shared/launch/') && isText(path, data) && data.includes('_shared/launch'))
}

// SKILL.md が直接リンクする資料を 1 段とする。分けたファイルどうしの、互いの参照は数えない。
function inspectDepth(files, root, report) {
  const targetsOf = path => files.has(path) ? links(readable(files.get(path))).filter(({ raw }) => !isExternal(raw)).map(({ raw }) => resolveLink(path, raw)).filter(found => found?.endsWith('.md') && files.has(found)) : []
  for (const path of files.keys()) {
    if (!/^skills\/[^/]+\/SKILL\.md$/.test(path)) continue
    const first = new Set(targetsOf(path))
    const deep = []
    for (const from of first) {
      if (/(^|\/)(SKILL|README)\.md$/.test(from)) continue
      for (const to of targetsOf(from)) {
        // 分けたファイルどうしの、互いの参照だけを数えない。片方向なら、深い参照として数える。
        const sibling = to.slice(0, to.lastIndexOf('/')) === from.slice(0, from.lastIndexOf('/')) && targetsOf(to).includes(from)
        if (!first.has(to) && to !== path && !sibling && !/(^|\/)(SKILL|README)\.md$/.test(to)) deep.push(`${from} から ${to}`)
      }
    }
    if (deep.length) report.add('REFERENCE_DEPTH', `${root}/${path}`, `${deep.length} 件。例: ${deep[0]}`)
  }
}

function inspectNotes(target, files, root, report, model) {
  const users = [...files.keys()].filter(path => /^skills\/[^/]+\/SKILL\.md$/.test(path) && links(readable(files.get(path))).some(({ raw }) => resolveLink(path, raw) === hostNotes))
  if (users.length && !files.has(hostNotes)) report.add('HOST_NOTES', `${root}/${hostNotes}`, `${users[0]} が参照している`)
  if (!model) return
  // 守りを出力しない配布先では、保護が無いことを補足に書く。
  const guards = model.selection.features.filter(id => model.features[id]?.kind === 'guard' && !model.classes[target].has('hook', id))
  const notes = files.has(hostNotes) ? readable(files.get(hostNotes)) : ''
  for (const id of guards) if (!notes.includes(`\`${id}\``) || !/保護(が|は)(無い|ない|ありません)/.test(notes)) report.add('HOST_NOTES', `${root}/${hostNotes}`, `守り ${id} が無いこと`)
}
