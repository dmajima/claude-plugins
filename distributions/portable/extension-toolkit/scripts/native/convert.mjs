// 旧構成の plugins/<名前>/ を、新構成のファイルへ変換する。機械的に決まるものだけを作り、読めない書き方は人に知らせる。
// 同じ入力からは、いつも同じ結果になる。取り込み直しの比較の元になるので、環境や日時に依存させない。
import { posix } from 'node:path'
import { adapterOf, catalogs, coreOf, decode, json, sourceOf } from './files.mjs'
import { guideMarker, hostNotes, hosts, pluginSchemaUri, requirementsMarker, restrictionFields } from './rules.mjs'
import { isExternal, isText, links, parseFrontmatter } from './text.mjs'

const same = (a, b) => JSON.stringify(a) === JSON.stringify(b)
const manifests = { 'claude-code': '.claude-plugin/plugin.json', codex: '.codex-plugin/plugin.json' }
// 置き場だけを書いた manifest の項目。指す先のファイルは、別に変換しているか、人に知らせている。
const pointers = { skills: /^\.\/skills\/?$/, commands: /^\.\/(?:adapters\/claude-commands|commands)\/?$/, agents: /^\.\/agents\/?$/, hooks: /^\.\/(?:adapters\/(?:claude-code|codex)\.json|hooks\/hooks\.json)$/ }
const oneSkill = /^\.\/skills\/([a-z0-9-]+)\/?$/
const standardFields = ['name', 'description', 'license', 'compatibility', 'metadata']
const scriptFile = /\.(mjs|cjs|js|py|sh|ps1)$/
// 自分の位置からプラグインのルートを求める書き方。置き場が 1 段浅くなるので、人が確かめる。
const selfLocation = /parents\[\d+\]|\.parent\.parent|dirname\(dirname|dirname\s+(?:--\s+)?["']?\$(?:0|\{0)|\$\{0%|BASH_SOURCE|PSScriptRoot|import\.meta\.(url|dirname)|__dirname|__file__/
// 変数や命令の結果に続く相対の綴り。何を基準にするかを、機械では決められない。
const afterValue = /[\w}")\]]\/\.\.(?:\/|$)/

// 旧構成にしか無い置き場の綴り。変換した後に残っていれば、人が直す。
const oldPlaces = /references\/(?:scripts|hosts)\/|(?<![\w-])adapters\/(?:claude-code|codex|claude-commands)\b/

// 旧構成のパスが、配布物のどこに当たるか。null は、変換で別のものになるか、置かないもの。
export function placeInOutput(path) {
  if (/^references\/hosts\/(claude-code|codex)\.md$/.test(path)) return hostNotes
  if (/^(\.claude-plugin|\.codex-plugin|adapters|hooks)\//.test(path) && !path.startsWith('adapters/claude-commands/')) return null
  if (path === 'references/hosts/CLAUDE.md') return null
  return path.replace(/^adapters\/claude-commands\//, 'commands/').replace(/^references\/scripts\//, 'scripts/').replace(/^(skills\/[^/]+)\/references\/scripts\//, '$1/scripts/')
}

function placeInSource(path, name) {
  if (path === 'references/hosts/claude-code.md') return `${adapterOf('claude-code', name)}/host.md`
  if (path === 'references/hosts/codex.md') return `${adapterOf('codex', name)}/host.md`
  const output = placeInOutput(path)
  if (output === null) return null
  return output.startsWith('commands/') ? `${adapterOf('claude-code', name)}/${output}` : `${coreOf(name)}/${output}`
}

export function normalizeText(data) {
  return decode(data).replace(/^\uFEFF/, '').replace(/\r\n?/g, '\n')
}

const relativeTo = (from, target) => posix.relative(posix.dirname(from), target) || '.'
const parseJson = (files, path) => files.has(path) ? JSON.parse(normalizeText(files.get(path))) : null

// { files, review, left }。left は、変換しなかったもの [{ path, key（manifest の項目）, value }]。取り込み直すときに、前回から変わったものを知らせるために使う。
export function convertLegacy(name, files, entries = {}) {
  const out = new Map()
  const review = []
  const left = []
  const origins = new Map()
  const note = (path, line, reason) => review.push({ path, ...(line && { line }), reason })
  const folders = new Set([''])
  for (const path of files.keys()) for (let at = path.lastIndexOf('/'); at > 0; at = path.lastIndexOf('/', at - 1)) folders.add(path.slice(0, at))
  const folderInOutput = path => path === '' ? '' : placeInOutput(path + '/x')?.slice(0, -2)

  // 旧構成での相対の綴りを、新しい置き場どうしの相対に書き換える。実在しないものは null。
  function moved(from, spelled, folderToo = true) {
    const [path, tail = ''] = spelled.split(/(?=#)/)
    let target
    try { target = posix.normalize(posix.join(posix.dirname(from), decodeURIComponent(path))).replace(/\/$/, '') } catch { return null }
    if (target === '.') target = ''
    if (target.startsWith('..')) return null
    const place = files.has(target) ? placeInOutput(target) : folderToo && folders.has(target) ? folderInOutput(target) : undefined
    if (place === undefined || place === null) return null
    const slash = path.endsWith('/') ? '/' : ''
    const result = relativeTo(placeInOutput(from) ?? from, place) + slash
    return (/^\.\.?\//.test(path) && !result.startsWith('.') ? './' + result : result) + tail
  }

  function convertMarkdown(path, text) {
    let lines = text.split('\n')
    const wanted = new Map()
    for (const { line, raw } of links(text)) {
      if (isExternal(raw)) continue
      const next = moved(path, raw)
      if (next === null) note(path, line, `リンク先を決められない: ${raw}`)
      else if (/^(?:skills\/[^/]+\/)?evals(?:\/|$)/.test(posix.normalize(posix.join(posix.dirname(path), raw.split('#')[0]))) && !/(?:^|\/)evals\//.test(path)) note(path, line, `評価（evals/）は配布しないので、配布物ではリンクが切れる。消すか、本文に書く: ${raw}`)
      else if (next !== raw) wanted.set(line, [...(wanted.get(line) ?? []), [raw, next]])
    }
    for (const [line, pairs] of wanted) for (const [raw, next] of pairs) lines[line - 1] = lines[line - 1].replaceAll(`](${raw})`, `](${next})`)
    return mention(lines.join('\n'))
  }

  // リポジトリのルートからの綴り。旧構成に実在するものだけを、正本の場所に書き換える。作業領域（.agent/.local/plugins/<名前>/）などの、続きの綴りには当てない。
  const own = `(?<=(?<![\\w./\\\\~%}-])(?:\\./)?)plugins/${name}/`
  const ownPath = new RegExp(own + '([\\w.@-]+(?:/[\\w.@-]+)*/?)', 'g')
  // 書き換えずに残ったもの。前に何か付いた綴り（<リポジトリ>/plugins/… や URL）も、切り替えると無くなるので知らせる。
  const ownLeft = new RegExp(`(?<!\\.local/)(?<![\\w-])plugins/${name}(?![\\w-])`)
  const rooted = (all, spelled) => {
    const path = spelled.replace(/\.+$/, ''), target = path.replace(/\/$/, '')
    const place = files.has(target) ? placeInSource(target, name) : folders.has(target) ? placeInSource(target + '/x', name)?.slice(0, -2) : null
    return place ? place + (path.endsWith('/') ? '/' : '') + spelled.slice(path.length) : all
  }

  // 本文に書かれた置き場の名前。リンクの書き換えと重ならない綴りだけを直す。ほかのプラグインの置き場と、決められなかった綴りは、そのまま残す。
  const mention = text => text.replace(ownPath, rooted).replace(/(?<!plugins\/[\w-]+\/)references\/scripts\//g, 'scripts/').replace(/(?<!plugins\/[\w-]+\/)references\/hosts\/(claude-code|codex)\.md/g, hostNotes).replace(/adapters\/claude-commands\//g, 'commands/')

  function convertScript(path, text) {
    const result = text.split('\n').map((line, i) => {
      // ディレクトリだけの綴り（../.. など）は、自分の位置を基準にしている行でだけ直す。ほかの値に対する相対かもしれない。
      const located = selfLocation.test(line)
      const changed = line.replace(/(?<![\w./\\$}])(\.\.?\/[^\s'"`()<>|;,$*?]*)/g, spelled => {
        const next = moved(path, spelled, located)
        if (next === null && spelled.startsWith('../')) note(path, i + 1, `相対パスを確かめる: ${spelled}`)
        return next ?? spelled
      })
      if (!located && afterValue.test(line) && placeInOutput(path) !== path) note(path, i + 1, `値に続く相対パスを確かめる: ${line.trim().slice(0, 120)}`)
      if (located && placeInOutput(path) !== path) note(path, i + 1, `置き場が変わる。自分の位置からの数え方を確かめる: ${line.trim().slice(0, 120)}`)
      return changed
    }).join('\n')
    return mention(result)
  }

  const claude = parseJson(files, manifests['claude-code'])
  const codex = parseJson(files, manifests.codex)
  const overlays = {}
  const restrictions = {}
  const skills = [...new Set([...files.keys()].map(path => /^skills\/([^/]+)\/SKILL\.md$/.exec(path)?.[1]).filter(Boolean))].sort()

  for (const [path, data] of files) {
    const place = placeInSource(path, name)
    if (place === null) {
      if (Object.values(manifests).includes(path)) continue
      let content
      try { content = normalizeText(data) } catch { content = data.toString('latin1') }
      left.push({ path, value: content })
      note(path, 0, /^(adapters|hooks)\//.test(path) ? 'フックの登録は変換しない。features.json・hooks.json・run.mjs を書き、targets.json に機能を足す'
        : path === 'references/hosts/CLAUDE.md' ? '索引は変換しない。要る説明は、host.md か references/ へ移す' : '変換しない。要るなら、新構成の置き場へ移す')
      continue
    }
    // 旧構成の 2 つの置き場が、新構成では 1 つになる。どちらかを黙って捨てない。
    if (origins.has(place)) throw Error(`変換すると、${origins.get(place)} と ${path} が同じ場所（${place}）になる。旧構成の側で、どちらかの名前を変えてから取り込む`)
    origins.set(place, path)
    if (!isText(path, data)) {
      out.set(place, data)
      continue
    }
    let text
    try { text = normalizeText(data) } catch {
      note(path, 0, 'UTF-8 として読めない。文字コードを直す')
      out.set(place, data)
      continue
    }
    if (path.endsWith('.md')) text = convertMarkdown(path, text)
    else if (scriptFile.test(path)) text = convertScript(path, text)
    for (const [i, line] of text.split('\n').entries()) if (oldPlaces.test(line) || ownLeft.test(line)) note(path, i + 1, `旧構成の置き場が書かれている: ${line.trim().slice(0, 120)}`)
    const skill = /^skills\/([^/]+)\/SKILL\.md$/.exec(path)?.[1]
    const role = /^agents\/([^/]+)\.md$/.exec(path)?.[1]
    if (skill || role) {
      try {
        const { fields, body } = parseFrontmatter(text)
        const keep = role ? ['name', 'description'] : standardFields
        const extra = Object.fromEntries(Object.entries(fields).filter(([key]) => !keep.includes(key)).map(([key, value]) => [key, value === 'true' ? true : value === 'false' ? false : value]))
        if (Object.keys(extra).length) {
          text = `---\n${frontmatterLines(text, keep)}\n---\n${body}`
          if (role) out.set(`${adapterOf('claude-code', name)}/agents/${role}.json`, Buffer.from(json({ formatVersion: 1, frontmatter: extra })))
          else overlays[skill] = extra
        }
        for (const [kind, by] of Object.entries(restrictionFields)) {
          const [key, holds] = by['claude-code']
          if (skill && Object.hasOwn(extra, key) && holds(extra[key])) (restrictions[skill] ??= []).push(kind)
        }
      } catch (error) { note(path, 1, `frontmatter を読めない: ${error.message}`) }
    }
    if (path === 'README.md') text = markReadme(text, note)
    out.set(place, Buffer.from(text.endsWith('\n') ? text : text + '\n'))
  }

  // --- 設定 ---
  const put = (path, value) => out.set(path, Buffer.from(typeof value === 'string' ? value : json(value)))
  const base = codex ?? claude
  const description = codex?.description ?? claude?.description
  const from = key => claude?.[key] ?? codex?.[key] ?? entries.claude?.[key]
  put(`${coreOf(name)}/plugin.json`, {
    $schema: pluginSchemaUri, name, version: base.version, description,
    ...Object.fromEntries(['author', 'homepage', 'repository', 'license', 'keywords'].filter(key => from(key) !== undefined).map(key => [key, from(key)]))
  })

  // 共通の値に選ばれなかった値と、対応する所の無い項目。
  const skip = (path, key, value, reason) => { left.push({ path, key, value }); note(path, 0, `${key} は変換しない。${reason}`) }
  for (const [target, data] of [['claude-code', claude], ['codex', codex]]) {
    for (const [key, value] of Object.entries(data ?? {})) {
      if (['name', 'version', 'description'].includes(key) || (target === 'codex' ? ['interface'] : ['category', 'dependencies']).includes(key)) continue
      if (['author', 'homepage', 'repository', 'license', 'keywords'].includes(key)) {
        if (!same(value, from(key))) skip(manifests[target], key, value, 'Claude Code 版の値を、共通の値にした')
      } else if (!(typeof value === 'string' && (pointers[key]?.test(value) || (target === 'codex' && key === 'skills' && oneSkill.test(value))))) skip(manifests[target], key, value, '要るなら、adapter.json の manifest など、新構成の対応する所に書く')
    }
  }
  for (const [key, used] of [['description', claude?.description], ['author', from('author')], ['keywords', from('keywords')]]) {
    if (claude && entries.claude?.[key] !== undefined && !same(entries.claude[key], used)) skip(catalogs['claude-code'], key, entries.claude[key], 'manifest の値を使う。切り替えると、カタログの値も変わる')
  }
  // 分類は、カタログの値を使う。
  for (const [path, value, used] of [[manifests['claude-code'], claude?.category, entries.claude?.category], [manifests.codex, codex?.interface?.category, entries.codex?.category]]) {
    if (value !== undefined && used !== undefined && value !== used) skip(path, 'category', value, 'カタログの値を使う')
  }

  if (new RegExp(`/plugins/${name}(?:[/#?]|$)`).test(from('homepage') ?? '')) note(claude ? manifests['claude-code'] : manifests.codex, 0, `homepage が、切り替えると無くなる plugins/${name} を指している。リポジトリのルートか、新しい説明の場所に直す`)

  const only = oneSkill.exec(codex?.skills)?.[1]
  const usesNotes = [...out].some(([path, data]) => path.endsWith('/SKILL.md') && data.includes(hostNotes))
  const classes = {}
  for (const target of ['portable', 'codex', 'copilot', 'claude-code']) {
    const required = [], unsupported = {}
    for (const skill of skills) {
      const blocked = (restrictions[skill] ?? []).filter(kind => !restrictionFields[kind][target])
      if (blocked.length) unsupported[`skill:${skill}`] = `制限（${blocked.join('・')}）を表す項目が無い`
      else if (target === 'codex' && only && only !== skill) unsupported[`skill:${skill}`] = '旧構成の Codex 版で公開していない'
      else required.push(`skill:${skill}`)
    }
    if (target === 'claude-code' ? !claude : target === 'codex' ? !codex : false) continue
    classes[target] = { required, ...(Object.keys(unsupported).length && { unsupported }) }

    const listed = { 'claude-code': entries.claude, codex: entries.codex }[target]
    const display = {}
    if (target === 'claude-code' && claude.description !== description) display.description = claude.description
    if (target === 'claude-code') display.category = listed?.category ?? claude.category ?? 'developer-tools'
    if (target === 'codex') {
      const { displayName, shortDescription, longDescription, category, ...rest } = codex.interface ?? {}
      if (displayName && displayName !== name) display.displayName = displayName
      display.category = listed?.category ?? category ?? 'Productivity'
      const texts = { ...(shortDescription && shortDescription !== description && { shortDescription }), ...(longDescription && longDescription !== description && { longDescription }) }
      if (Object.keys({ ...texts, ...rest }).length) display.interface = { ...texts, ...rest }
    }
    const folder = adapterOf(target, name)
    put(`${folder}/adapter.json`, {
      formatVersion: 1, target, os: ['windows', 'linux'], host: hosts[target], runtimes: [],
      ...(catalogs[target] && { catalog: { file: catalogs[target], id: marketOf(entries, target) } }), ...(Object.keys(display).length && { display })
    })
    put(`${folder}/readme.md`, installGuide(target, name, marketOf(entries, target), entries.place))
    if (usesNotes && !out.has(`${folder}/host.md`)) put(`${folder}/host.md`, genericNotes(target))
    for (const [skill, extra] of Object.entries(overlays)) {
      const fields = target === 'claude-code' ? extra : target === 'copilot' ? Object.fromEntries((restrictions[skill] ?? []).filter(kind => restrictionFields[kind].copilot).map(kind => [restrictionFields[kind].copilot[0], extra[restrictionFields[kind].copilot[0]]])) : {}
      if (Object.keys(fields).length && classes[target].required.includes(`skill:${skill}`)) put(`${folder}/skills/${skill}.json`, { formatVersion: 1, frontmatter: fields })
    }
  }
  put(`${sourceOf(name)}/targets.json`, {
    formatVersion: 1, name, skills, mcpServers: [], features: [], shared: [], ...(Object.keys(restrictions).length && { restrictions }),
    dependencies: claude?.dependencies ?? [], targets: classes
  })
  for (const path of files.keys()) {
    if (/^references\/scripts\/.*\.py$|^skills\/.*\.py$/.test(path)) note(path, 0, 'Python のスクリプト。実行環境の置き場（scripts/setup/）と、ルートの求め方を確かめる')
  }
  return { files: new Map([...out].sort(([a], [b]) => a < b ? -1 : 1)), review, left }
}

// 残す項目の行だけを、元の書き方のまま取り出す。
function frontmatterLines(text, keep) {
  const { raw } = parseFrontmatter(text)
  const kept = []
  let on = false
  for (const line of raw.split('\n')) {
    const key = /^([A-Za-z][\w-]*):/.exec(line)?.[1]
    if (key) on = keep.includes(key)
    if (on) kept.push(line)
  }
  return kept.join('\n')
}

// 差し込み位置を足す。元の文は消さないので、重なる説明は人が整理する。
function markReadme(text, note) {
  let result = text
  const insert = (heading, marker, title) => {
    const at = result.search(heading)
    if (at >= 0) {
      const end = result.indexOf('\n', at)
      result = `${result.slice(0, end + 1)}\n${marker}\n${result.slice(end + 1)}`
    } else {
      const license = result.search(/^## ライセンス/m)
      const block = `## ${title}\n\n${marker}\n\n`
      result = license >= 0 ? result.slice(0, license) + block + result.slice(license) : `${result.trimEnd()}\n\n${block.trimEnd()}\n`
    }
  }
  insert(/^## 導入(手順|方法)?.*$/m, guideMarker, '導入手順')
  insert(/^## (動作要件|必要な環境|前提条件?).*$/m, requirementsMarker, '動作要件')
  note('README.md', 0, '導入手順と動作要件に差し込み位置を足した。ホスト別の説明は client-adapters/<対象>/<名前>/readme.md へ移し、重なりを整理する')
  return result
}

// カタログの名前。Copilot CLI 用は旧構成に無いので、ほかのホスト用の名前にそろえる。
function marketOf({ markets = {} }, target) {
  if (markets[target]) return markets[target]
  const [claude, codex] = [markets['claude-code'], markets.codex]
  return /claude/.test(claude) ? claude.replace('claude', target) : /codex/.test(codex) ? codex.replace('codex', target) : `${claude ?? codex ?? 'local'}-${target}`
}

// place は、カタログを登録するときの場所（GitHub の <所有者>/<名前> など）。
export function installGuide(target, name, market, place = '<このカタログの場所>') {
  if (target === 'portable') return 'このディレクトリを、Agent Plugins v1.0.0 に対応したクライアントに指定して読み込む。カタログには載せていない。\n'
  if (target === 'codex') return `\`\`\`sh\ncodex plugin marketplace add ${place}\ncodex plugin add ${name}@${market}\n\`\`\`\n`
  if (target === 'copilot') return `\`\`\`sh\ncopilot plugin marketplace add ${place}\ncopilot plugin install ${name}@${market}\n\`\`\`\n`
  return `\`\`\`text\n/plugin marketplace add ${place}\n/plugin install ${name}@${market}\n\`\`\`\n`
}

export function genericNotes(target) {
  return `# ホスト別の補足（${{ portable: '標準版', codex: 'Codex', copilot: 'Copilot CLI', 'claude-code': 'Claude Code' }[target]}）\n\nこの配布物に、ホスト固有の手順は無い。共通の手順だけで進める。\n`
}
