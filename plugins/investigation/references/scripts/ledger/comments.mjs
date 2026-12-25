// Which lines hold nothing but a comment, which ones lie inside a longer text, and what is left of a line without either. This reader knows no grammar. It knows how a comment begins and ends in each kind of file,
// and what only looks like one: a mark inside a string or a regular expression. A page may hold programs, and each has its own marks.
import { extname } from 'node:path'

const r = String.raw
// The rest of the line. A block or a text that may run over several lines. A text that ends on its line, which only matters where a mark inside it could open a block.
// Another kind of file inside this one.
const line = open => ({ type: 'line', open }), block = (open, close) => ({ type: 'block', open, close }), long = (open, close, more) => ({ type: 'long', open, close, ...more })
const quote = mark => ({ type: 'quote', open: mark, body: new RegExp(`(?:\\\\.|[^\\\\${mark}])*${mark}?`, 'y') }), zone = (open, kind, close) => ({ type: 'zone', open, kind, close })

// Behind an even number of backslashes, a quotation mark is one.
const unescaped = r`(?<=(?<!\\)(?:\\\\)*)`
const strings = [quote('"'), quote("'")], slashes = [line(r`(?<![:\\])\/\/`), block(r`\/\*`, r`\*\/`)], triple = long('"""', '"""')
// A text down to a line with its own name: <<EOF. What looks like a comment in it is a part of the text. "plain" is no mark at all, whatever it holds.
const here = open => ({ type: 'here', open }), link = { type: 'plain', open: r`\burl\(\s*[^"')\s][^)]*\)?` }
// A server reads "<!--#include file=…", Ruby "# frozen_string_literal: true", and Python "# coding: cp932".
const hash = line(r`(?<![^\s;{}(),|&])#(?!!)`), hashOrPart = line(r`(?<![^\s;{}(),|&])#(?![!{])`), page = block('<!--(?!#)', '-->'), magic = r`\s*(?:-\*-\s*)?(?:frozen_string_literal|warn_indent|shareable_constant_value|(?:en)?coding)\s*[:=]\s*[\w.-]+\s*(?:-\*-)?\s*$`, off = { type: 'off', open: r`^\s*#\s*if\s+(?:0|false)\b` }
// A server runs its program even where the page around it is a comment.
const served = inner => ({ ...page, close: `-->|${inner.open}`, inner })
const parts = [zone(r`<script\b[^>]*>`, 'js', r`<\/script`), zone(r`<style\b[^>]*>`, 'scss', r`<\/style`)], php = zone(r`<\?(?!xml)(?:php\b|=)?`, 'php', r`\?>`), java = zone('<%(?!--)[!=@]?', 'java', '%>'), net = zone('<%(?!--)[#=:@$]?', 'cs', '%>')
const kinds = {
  c: [...slashes, off, quote('"'), { ...quote("'"), open: r`(?<![0-9a-f])'` }], rs: [...slashes, long('r##"', '"##'), long('r#"', '"#'), long(r`\bb?r"`, r`[^"]*"`, { flags: 'y', within: 200 }), long('"', r`(?:\\.|[^"\\])*"`, { flags: 'y', within: 200 }), { ...quote("'"), body: /(?:\\[^']+|[^\\'])'|/y }], cs: [...slashes, off, triple, long(r`(?:@\$?|\$@)"`, r`(?:""|[^"])*"(?!")`, { flags: 'y' }), ...strings], java: [...slashes, triple, ...strings], groovy: [...slashes, triple, long("'''", "'''"), ...strings], dart: [...slashes, triple, long("'''", "'''"), ...strings],
  // Go reads "//go:embed" and "// +build", and MySQL reads "!includedir".
  go: [line(r`(?<![:\\])\/\/(?!go:|\s*\+build\b)`), slashes[1], long('`', '`'), ...strings], js: [{ ...block(r`\{\s*\/\*`, r`\*\/(?:\s*\})?`), braced: true }, ...slashes, { type: 'template', open: '`' }, { type: 'regex', open: r`\/` }, ...strings], css: [block(r`\/\*`, r`\*\/`), ...strings], scss: [link, ...slashes, ...strings], json: [...slashes, quote('"')],
  php: [here(r`<<<\s*["']?[A-Za-z_]\w*["']?`), ...slashes, line(r`#(?!\[)`), ...strings], tf: [here(r`<<-?\s*"?[A-Za-z_]\w*"?`), ...slashes, hash, quote('"')], // A text of SQL may hold a whole program. MySQL writes \'s in it, and in SQL Server a folder may end with a "\".
  sql: [block(r`\{#`, r`#\}`), line('--'), line(r`^\s*#(?=\s)`), block(r`\/\*(?![!+])`, r`\*\/`), quote('"'), long("'", r`(?:\\'(?=\w)|''|[^'])*'(?!')`, { flags: 'y', within: 2000 })], lua: [block(r`--\[\[`, r`\]\]`), line('--'), ...strings], hs: [block(r`\{-`, r`-\}`), line('--'), quote('"')],
  py: [line(`#(?!!|${magic})`), long(r`\b[rubft]{1,2}"""|"""`, unescaped + '"""', { explains: true }), long(r`\b[rubft]{1,2}'''|'''`, unescaped + "'''", { explains: true }), ...strings], rb: [here(r`<<[-~]?(?:["'\x60]\w+["'\x60]|[A-Z][A-Z0-9_]*)`), block(r`^=begin\b`, r`^=end\b.*`), line(r`(?<![^\s;{}(),|&])#(?![!{]|${magic})`), ...strings], pl: [block(r`^=(?:pod|head\d|over|item|begin|for|encoding)\b`, r`^=cut\b.*`), hash, ...strings],
  sh: [here(r`(?<!<)<<-?\s*["'\\]?[A-Za-z_]\w*["']?`), { type: 'plain', open: r`\\.|\$\{[^}]*\}` }, line(r`(?<![^\s;()|&])#(?!!)`), long('"', r`(?:\\.|[^"\\])*"`, { flags: 'y', within: 200 }), long(r`\$'`, r`(?:\\.|[^'\\])*'`, { flags: 'y', within: 200 }), long("'", r`[^']*'`, { flags: 'y', within: 200 })],
  // The words of a pattern or of an address may hold a "#".
  list: [line(r`^\s*[#;]`)], cmake: [block(r`#\[\[`, r`\]\]`), hash, quote('"')], yaml: [block(r`\{#`, r`#\}`), line(r`(?<!\S)#(?!!)`), ...strings], jl: [block('#=', '=#'), triple, hash, quote('"')], nim: [block(r`#\[`, r`\]#`), triple, hash, quote('"')], plain: [triple, long("'''", "'''"), hashOrPart, ...strings], ps1: [block('<#', '#>'), long(r`@"\s*$`, r`^"@`), long(r`@'\s*$`, r`^'@`), { type: 'plain', open: r`\$\{[^}]*\}|\x60.|^["']@` }, hash, long('"', r`(?:\x60.|""|[^"\x60])*"(?!")`, { flags: 'y', within: 60 }), long("'", r`(?:''|[^'])*'(?!')`, { flags: 'y', within: 60 })], ini: [line(r`^\s*[#;]`)], properties: [line(r`^\s*[#!]`)], bat: [line(r`^\s*@?(?:rem(?!\S)|::)`)], vb: [line(r`^\s*rem(?!\S)`), { ...quote('"'), body: /(?:""|[^"])*"?/y }, line("'")],
  lisp: [line(';'), block(r`#\|`, r`\|#`), quote('"')], ml: [block(r`\(\*(?!\))`, r`\*\)`), line(r`(?<![:\\])\/\/`), quote('"')], tex: [line(r`(?<!\\)%`)], pug: [line(r`^\s*(?:\/\/|-#|\/(?!\/))`)],
  markup: [page, block(r`\{#(?=.*#\})`, r`#\}`), ...parts], phtml: [served(php), ...parts, php], blade: [block(r`\{\{--`, r`--\}\}`), served(php), zone(r`@php\b(?!\s*\()`, 'php', '@endphp'), ...parts, php],
  asp: [zone('<%(?!--)[=@]?', 'vb', '%>'), page, ...parts], jsp: [block('<%--', '--%>'), served(java), java, ...parts], aspx: [block('<%--', '--%>'), served(net), line(r`^\s*\/\/`), net, ...parts], razor: [block(r`@\*`, r`\*@`), page, line(r`^\s*\/\/`), block(r`(?<![^\s;{}(),>])\/\*`, r`\*\/`), ...parts]
}
// Files that a program fills in before they are used. What is left keeps the marks of the kind it becomes: config.yml.erb, page.html.j2.
const fillers = { erb: [block('<%#', '%>'), zone('<%[-=]?', 'rb', '-?%>')], ejs: [block('<%#', '%>'), zone('<%[-=_]?', 'js', '[-_]?%>')], liquid: [block(r`\{%-?\s*comment\s*-?%\}`, r`\{%-?\s*endcomment\s*-?%\}`), block(r`\{%-?\s*#`, r`%\}`)],
  twig: [block(r`\{#`, r`#\}`)], hbs: [block(r`\{\{!--`, r`--\}\}`), block(r`\{\{!`, r`\}\}`)], tmpl: [block(r`\{\{-?\s*\/\*`, r`\*\/\s*-?\}\}`)] }
const names = {
  c: 'c cc cpp cxx h hpp hh m mm proto thrift sol zig', rs: 'rs', cs: 'cs csx', java: 'java kt kts scala swift', groovy: 'groovy gradle jenkinsfile', dart: 'dart', go: 'go', js: 'js mjs cjs jsx ts mts cts tsx', css: 'css', scss: 'scss less sass styl', json: 'json jsonc json5 prisma', phtml: 'php phtml inc',
  tf: 'tf tfvars hcl', sql: 'sql psql pls plsql prc', lua: 'lua', hs: 'hs elm', py: 'py pyi pyw bzl bazel', rb: 'rb rake gemfile rakefile vagrantfile podfile', pl: 'pl pm t', ps1: 'ps1 psm1 psd1', ini: 'ini conf cnf cfg service timer socket mount automount network netdev desktop hosts inventory htaccess', properties: 'properties', bat: 'bat cmd', vb: 'vb bas vbs cls', lisp: 'lisp el clj cljs scm',
  sh: 'sh bash zsh ksh fish mk makefile gnumakefile dockerfile containerfile envrc', list: 'gitignore dockerignore gitattributes editorconfig npmrc codeowners ssh_config sshd_config crontab feature', yaml: 'yml yaml', jl: 'jl', nim: 'nim', cmake: 'cmake cmakelists', plain: 'toml lock pipfile r ex exs graphql gql env robots requirements', ml: 'ml mli fs fsx fsi pas', tex: 'tex erl hrl', pug: 'pug jade haml slim',
  markup: 'html htm xhtml xml xaml axaml config csproj vbproj fsproj vcxproj sqlproj wixproj pubxml props targets ruleset runsettings settings edmx rdl rdlc wxs wxi storyboard xib svg plist resx resw nuspec wsdl xsd xsl xslt vue svelte astro', jsp: 'jsp jspx tag', aspx: 'aspx ascx master asax ashx', asp: 'asp', razor: 'cshtml vbhtml razor',
  erb: 'erb rhtml', ejs: 'ejs', liquid: 'liquid', twig: 'twig j2 jinja jinja2 njk', hbs: 'hbs handlebars mustache', tmpl: 'tmpl gotmpl gohtml tpl'
}
const byName = new Map(Object.entries(names).flatMap(([kind, list]) => list.split(' ').map(name => [name, kind])))

export const familyOf = ending => byName.get(ending)
// Tools read some texts, whatever their ending says.
const tooled = [[/^(?:cargo|poetry|uv|pdm)\.lock$|^pipfile$/, 'toml'], [/^cmakelists\.txt$/, 'cmake'], [/^robots\.txt$/, 'robots'], [/^(?:.*[-_.])?(?:requirements|constraints)(?:[-_.].*)?\.txt$|^requirements\/[^/]+\.txt$/, 'requirements']]
export const kindName = path => { const name = path.split('/').at(-1).toLowerCase(), last = path.split('/').slice(-2).join('/').toLowerCase(); return tooled.find(([sign]) => sign.test(name) || sign.test(last))?.[1] ?? (extname(name).slice(1) || name.replace(/^\./, '')) }
const compiled = new Map()
// All marks of a kind in one pattern, so that a long line is read once.
function reader(key, rules, close) {
  if (!compiled.has(key)) compiled.set(key, { rules, close, marks: new RegExp([...(close ? [`(?<shut>${close})`] : []), ...rules.map((rule, i) => `(?<m${i}>${rule.open})`)].join('|'), 'gi') })
  return compiled.get(key)
}
function kindOf(path) {
  // "Dockerfile.prod" is a Dockerfile, but "c.txt" has nothing to do with C.
  const endings = path.split('/').at(-1).toLowerCase().split('.').filter(Boolean), last = byName.get(endings.at(-1)) ?? (endings[0]?.length > 6 ? byName.get(endings[0]) : undefined)
  if (path.toLowerCase().endsWith('.blade.php')) return reader('blade', kinds.blade)
  if (!fillers[last]) return last && reader(last, kinds[last])
  const inner = byName.get(endings.at(-2)), base = endings.length > 2 && kinds[inner] ? inner : 'markup'
  return reader(last + ' ' + base, [...fillers[last], ...kinds[base]])
}

const pattern = /(?!\*|\/)(?:\\.|\[(?:\\.|[^\]\\])*\]|[^/\\[]){1,2000}\//y
// Behind a name, a number or a bracket a slash divides.
const divides = before => /[\w$)\]}]$/.test(before) && !/(?:^|[^\w$.])(?:return|typeof|case|in|of|delete|void|throw|new|else|do|await|yield)$/.test(before)

const seen = new WeakMap()
// `silent`, `inside` and `served` are numbers of lines, counted from 0. The last ones begin inside a program that a page holds. `bare` are the lines without comments, and with "" in the place of every text. `asides` tells where on a line its comments stand.
export function partsOf(path, lines) {
  if (!seen.has(lines)) seen.set(lines, new Map())
  const known = seen.get(lines)
  if (!known.has(path)) known.set(path, read(kindOf(path), lines))
  return known.get(path)
}
export const commentsIn = (path, lines) => partsOf(path, lines).silent
// A line without its comments, read once, however many there are.
export function strip(line, asides = [], gap = '') {
  const parts = []
  let at = 0
  for (const [from, to] of asides) { parts.push(line.slice(at, from)); at = to }
  return parts.join(gap) + (parts.length ? gap : '') + line.slice(at)
}

function read(base, lines) {
  const found = new Set(), inside = new Set(), served = new Set(), bare = [], asides = new Map()
  if (!base) return { silent: found, inside, served, bare: lines, asides }
  // What is open at the moment: a program inside a page, a comment, or a text.
  const stack = [{ reader: base }]
  // `open`: how many brackets are open. Between brackets a text in Python is always used.
  let previous = '', open = 0
  // The sign of a beginning that nothing ends is no beginning, such as "*/*" in a text that this reader does not know. The last line with an end is looked for once.
  const lasts = new Map(), isEnded = (rule, i, at) => {
    const end = new RegExp(rule.close, 'i')
    if (!lasts.has(rule)) lasts.set(rule, lines.findLastIndex(line => end.test(line)))
    return i < lasts.get(rule) || (i === lasts.get(rule) && end.test(lines[i].slice(at)))
  }
  lines.forEach((text, i) => {
    let at = 0, note = false, live = false, next = null, code = ''
    const say = words => { live ||= Boolean(words.trim()); code += words }, pass = (from, to) => { if (to > from) { if (!asides.has(i)) asides.set(i, []); asides.get(i).push([from, to]) } }
    if (stack.at(-1).until && !stack.at(-1).note) inside.add(i)
    if (stack.some(part => part.program)) served.add(i)
    while (at < text.length) {
      const top = stack.at(-1)
      if (top.off) {
        // "#if false" ends at its own "#else" or "#endif".
        const [, word] = /^\s*#\s*(if|elif|else|endif)/.exec(text) ?? []
        if (word === 'if') top.off++
        else if (word === 'endif' ? !--top.off : word && top.off === 1) stack.pop()
        note = true
        break
      }
      if (top.until) {
        top.until.lastIndex = at
        const end = top.until.exec(text), stop = end ? end.index + end[0].length : text.length
        if (top.note) { note ||= Boolean(text.slice(at, stop).trim()); pass(at, stop) } else say('""')
        at = stop
        if (!end) break
        // The brackets around a comment in JSX belong to it. They still count where brackets are counted.
        if (end[0].endsWith('}') && stack.at(-2).depth) stack.at(-2).depth--
        if (top.inner && end[0] !== '-->') { say(' '); live = true; stack.push({ program: true, reader: reader(top.inner.kind + ' ' + top.inner.close, kinds[top.inner.kind], top.inner.close) }) }
        else if (end[0] === '${') stack.push({ reader: top.outer, depth: 0 })
        else if (end[0] === '\\') at++
        else stack.pop()
        continue
      }
      const { rules, marks } = top.reader
      marks.lastIndex = at
      const match = marks.exec(text)
      if (!match) { if (top.depth !== undefined) at = braces(text, at, text.length, stack, say); else { say(text.slice(at)); break } continue }
      if (top.depth !== undefined) {
        const reached = braces(text, at, match.index, stack, say)
        if (stack.at(-1) !== top) { at = reached; continue }
      }
      const word = match[0]
      // Inside "${ }" the walk over the brackets has said it.
      if (top.depth === undefined) say(text.slice(at, match.index))
      at = match.index + word.length
      if (match.groups.shut !== undefined) { stack.pop(); say(word); continue }
      const rule = rules[rules.findIndex((_, k) => match.groups['m' + k] !== undefined)]
      if (rule.type === 'plain') say(word)
      else if (rule.type === 'here') {
        say('""')
        const end = new RegExp(`^\\s*${/(\w+)["'\x60]?$/.exec(word)[1]}\\b`, 'g')
        if (lines.slice(i + 1, i + 2001).some(line => { end.lastIndex = 0; return end.test(line) })) next = { until: end }
      } else if (rule.type === 'line') {
        note = true
        // A program inside a page ends where the page says so, even behind a comment.
        const close = top.reader.close && new RegExp(top.reader.close, 'gi')
        if (close) close.lastIndex = at
        at = close?.exec(text)?.index ?? text.length
        pass(match.index, at)
      } else if (rule.type === 'off') { note = true; stack.push({ off: 1 }); break }
      else if (rule.braced && !isWrapped(lines, i, at)) { code += '{'; if (top.depth !== undefined) top.depth++; at = match.index + 1 }
      else if (rule.type === 'block' && !isEnded(rule, i, at)) say(word)
      else if (rule.type === 'block') {
        note = true
        pass(match.index, at)
        if (rule.braced && top.depth !== undefined) top.depth++
        stack.push({ note: true, inner: rule.inner, until: new RegExp(rule.close, 'gi') })
      }
      // A text that never seems to end was no text, or it was misread. Then only its line is lost, and not the rest of the file.
      else if (rule.type === 'long' && !(rule.within ? ends(rule, lines, i, at) : isEnded(rule, i, at))) { say('""'); at = text.length }
      else if (rule.type === 'long') {
        // In Python a text that stands alone explains. One that is assigned or handed over is used.
        const alone = rule.explains && !live && !open && !previous.endsWith('\\')
        if (alone) { note = true; pass(match.index, at) } else say('""')
        stack.push({ note: alone, until: new RegExp(rule.close, rule.flags ?? 'g') })
      } else if (rule.type === 'template') { say('""'); stack.push({ until: /\\|`|\$\{/g, outer: top.reader }) }
      else if (rule.type === 'zone') { say(word); stack.push({ program: rule.kind !== 'scss', reader: reader(rule.kind + ' ' + rule.close, kinds[rule.kind], rule.close) }) }
      else if (rule.type === 'quote') {
        rule.body.lastIndex = at
        at += rule.body.exec(text)[0].length
        // The first words under "def" or "class" explain it, whatever quotation marks they have, as long as nothing else stands on their line.
        if (top.reader.rules === kinds.py && !live && /^\s*(?:#|$)/.test(text.slice(at)) && /^(?:async\s+def|def|class)\b.*:$|^\)(?:\s*->.*)?:$/.test(previous)) { note = true; pass(match.index, at) }
        else say('""')
      } else {
        say('x')
        pattern.lastIndex = at
        const all = text.slice(0, match.index).trimEnd()
        if (!divides(all || previous)) at += pattern.exec(text)?.[0].length ?? 0
      }
    }
    if (note && !live) found.add(i)
    bare.push(code)
    if (next) stack.push(next)
    for (const c of code) if ('([{'.includes(c)) open++; else if (')]}'.includes(c)) open = Math.max(0, open - 1)
    // Behind a text that explains, another one is a statement of its own.
    if (code.trim()) previous = code.trim(); else if (note && base.rules === kinds.py) previous = '""'
  })
  return { silent: found, inside, served, bare, asides }
}

const ends = ({ close, flags, within }, lines, i, at) => lines.slice(i, i + within).some((line, k) => new RegExp(close, flags).test(k ? line : line.slice(at)))

// In JSX a comment stands between its own brackets. Anywhere else the bracket before a comment begins a block.
function isWrapped(lines, i, at) {
  let k = i, end = lines[i].indexOf('*/', at)
  while (end < 0 && ++k < lines.length) end = lines[k].indexOf('*/')
  return end >= 0 && /^\s*\}/.test(lines[k].slice(end + 2))
}

// Inside "${ }" of a template: walk to the end of the part without marks, or to the bracket that closes the expression.
function braces(text, from, to, stack, say) {
  const top = stack.at(-1)
  for (let i = from; i < to; i++) {
    if (text[i] === '{') top.depth++
    else if (text[i] === '}' && !top.depth--) { say(text.slice(from, i)); stack.pop(); return i + 1 }
  }
  say(text.slice(from, to))
  return to
}
