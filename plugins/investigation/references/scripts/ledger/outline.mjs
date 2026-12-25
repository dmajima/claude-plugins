// What stands around a line: the conditions that hold it, and the rest of its function, its statement, its section or its entry. The same words in another
// place can mean something else. This reader knows no grammar. It goes by indentation, by brackets and by the marks of each kind of file.
// Only digests leave it, and of the masked lines, so nothing of them gets into the ledger.
import { kindName, partsOf, strip } from './comments.mjs'
import { digest, hideValues, isEnvFile, settle } from './files.mjs'
import { HIDDEN, mask } from './mask.mjs'

// Which lines count is a decision of this file. When it changes, this number grows, and digests of the old kind are not compared any more.
export const READING = 46
const stamp = READING + ':'
export const isComparable = (a, b) => [a, b].every(seal => seal?.startsWith(stamp))
// Where a block begins like its neighbour, what stands in it tells the two apart. A block without such a neighbour keeps its words in reserve, because one may come: "<name>/<words>,<words>/<numbers of those that count>".
// So among several places the words count as soon as they count in one of them.
export function homesIn(homes) {
  const counting = new Map()
  for (const home of homes) if (home) { const [name, , counts] = home.split('/'); if (!counting.has(name)) counting.set(name, new Set()); for (const k of counts ? counts.split(',') : []) counting.get(name).add(k) }
  const keyOf = home => { const [name, words = ''] = home.split('/'), all = words.split(','); return [name, ...[...counting.get(name)].sort().map(k => all[k] ?? '')].join() }, known = new Map()
  return home => { if (!home) return home; if (!known.has(home)) known.set(home, keyOf(home)); return known.get(home) }
}
export const isSameHome = (a, b) => { if (a === b) return true; const keyOf = homesIn([a, b]); return keyOf(a) === keyOf(b) }

// Blanks inside a text are a part of it, and a wide blank is a character like any other.
export const squeeze = text => text.replace(/(["'`])(?:\\.|(?!\1)[^\\\r\n])*\1|[ \t\r\n]+/g, part => /^[ \t\r\n]/.test(part) ? ' ' : part).replace(/^ | $/g, '')
export const letters = text => (text.match(/[\p{L}\p{N}]/gu) ?? []).length
// "&&" or '*' on a line of its own says something, a bracket does not. An empty pair of brackets calls something or hands something over, and ";" alone is a statement that does nothing.
const bears = text => /[^\s()[\]{};,]/.test(text), counts = text => bears(text) || /\(\s*\)|\[\s*\]|\{\s*\}|^\s*;\s*$/.test(text)
const words = text => new Set(text.split(' ')), R = String.raw

const markup = words('xml xaml axaml config csproj vbproj fsproj vcxproj sqlproj wixproj pubxml props targets ruleset runsettings settings edmx rdl rdlc wxs wxi storyboard xib svg plist resx resw nuspec wsdl xsd'), sectioned = words('ini toml conf cnf cfg service timer socket mount automount network netdev desktop hosts inventory editorconfig')
const settings = new Set([...markup, ...sectioned, ...words('json json5 jsonc yaml yml properties')])
export const isSetting = path => settings.has(kindName(path))
const pages = words('html htm xhtml vue svelte astro cshtml vbhtml razor aspx ascx master jsp tag erb rhtml ejs phtml liquid twig j2 jinja jinja2 njk hbs handlebars mustache asp')
const statements = words('sql psql pls plsql prc pkb pks')
const braced = words('cs csx c cc cpp cxx h hpp hh m mm java kt kts scala swift groovy gradle dart go js mjs cjs jsx ts mts cts tsx php rs css scss less')
const papers = words('md markdown mdx adoc asciidoc org rst txt text')

// These only hold others: a type, a namespace, a page, the wrapper of a module, a list of jobs or packages. A method that returns an "object" or a "struct" is none of them, nor is a function that a module exports.
const NAMED = R`\s+[\p{L}\p{N}_$][\p{L}\p{N}_$.<>, ]*`
const types = [
  R`^(?:(?:@[\w.]+(?:\([^)]*\))?|#?\[[^\]]*\])\s*)*(?:(?:export|default|public|private|protected|internal|static|abstract|(?:non-)?sealed|partial|final|readonly|open|inner|data|value|enum|const|annotation|case|implicit|lazy|indirect|ref|unsafe|external|expect|actual|fileprivate|friend|shared|mustinherit|notinheritable|declare|companion|pub(?:\([^)]*\))?)\s+)*` +
    R`(?:(?:namespace|class|interface|trait|impl|mixin|record|extension|actor|contract|library|defmodule|defprotocol|defimpl)(?:[\s<{]|$)|(?:package|struct(?:ure)?|enum|module|mod|object|protocol)(?:${NAMED}\s*(?:$|[:{;(])|\s*(?:$|\{))|module${NAMED}\s*=)`,
  R`^(?:(?:export|const|let|var)\s+)*[\w.$]+\s*=\s*class\b`,
  R`^(?:export\s+default|(?:module\.)?exports(?:\.\w+)?\s*=)(?!.*(?:\bfunction\b|\basync\b|=>))(?=.*[{[]\s*$)|^(?:(?:const|var|import|type|require|replace|exclude|retract)\s*\(\s*$|type\s+\w+\s+(?:struct|interface)|extern\s+"[^"]*"\s*\{?$|(?:describe|context|suite)\s*[(.]|define\()`,
  R`^(?:\$|jQuery)\(\s*(?:(?:async\s+)?function\b|\(|document\s*\)\s*\.\s*(?:ready\b|on\(\s*["'](?:ready|turbo|page)))|^(?:window|document)\.addEventListener\(\s*["'](?:DOMContentLoaded|load)["']|^window\.onload\s*=`,
  R`^[;!+~]*\(\s*(?:async\s+)?(?:function\b|\([^)]*\)\s*=>)|^[;!+~]+function\b`,
  R`^@(?:media|supports|layer|container)\b|^(?:methods|computed|watch|actions|getters|mutations|filters)\s*:\s*\{?$`,
  R`^(?:locals|dependencies|plugins|repositories|allprojects|subprojects|buildscript|configurations|sourceSets|constraints|pipeline|stages|parallel)\s*\{|^[A-Z][\w:]*(?:\.\w+)*\.(?:configure|setup|describe|shared_\w+)\b.*\bdo\b|\.routes\.draw\b|\bActiveRecord::Schema\b|^Route::.*->group\(`, R`^@(?:code|functions)\s*\{?$`].join('|'), holder = new RegExp(types, 'u'), holderInBasic = new RegExp(types, 'iu')
const returning = /^(?:[\w.<>[\]?]+\s+)*(?:object|struct|enum)\s*(?:\s[\w<>*&]+)?\s+[*&]*[\p{L}\p{N}_]+\s*\(/iu
// The beginning of an object or of a list. What stands beside a line in there is another entry. "=> {" and ") {" begin a program.
// In languages without such objects a brace always begins a program, also behind "=" or "||".
const list = /(?:^|[=:(,?[|&>]|\bvec!|\b(?:return|default|yield))\s*\[$|\barray\s*\($|\b(?:\w*(?:[lL]ist|[sS]et|[mM]ap|[aA]rray)Of|(?:List|Set|Map|ImmutableList|ImmutableSet|ImmutableMap)\.of|Arrays\.asList|(?<!\.|\w)(?:(?:mutable|immutable|collection)\.)*(?:List|Seq|Vector|Set|Map|Array))\s*(?:<[^()]*>|\[[^\]]*\])?\s*\($|^\$[\w-]+\s*:\s*\($/, object = /(?:(?:^|[=:(,?[|&]|\b(?:return|default|yield))\s*|(?<!\b(?:public|private|protected|internal|static|virtual|abstract|sealed|async)\s)\bnew\b[^;{}()]*(?:\([^()]*\))?\s*)\{$/, plainBraces = words('swift kt kts scala rs groovy gradle rb')
// A function that hands back one object or one list: "const options = (total) => ({". One that another function gets, such as "create((set) => ({", often holds a whole module.
const returns = /^(?:export\s+)?(?:const|let|var)\s+[\w$]+\s*(?::[^=]*)?=\s*(?:async\s+)?(?:\([^()]*\)|[\w$]+)\s*(?::[^=]*)?=>\s*(?:[\w.$]+\()?(?:\(?\{|\[)$/
const onward = /^\}?\s*(?:else|elif|elsif|elseif|catch|except|finally|rescue|ensure|case(?!\b.*\sin\s*$)|default|when\b(?!.*\{$))\b|^\{\{-?\s*else\b|^\}?\s*@(?:else|elseif|case|default|empty)\b|\bv-else(?:-if)?\b|^\{%-?\s*(?:else|elif|elsif|elseif|when)\b|^\{(?:\{\s*\^?|:)else\b|^<%[-=]?\s*\}?\s*(?:else|elsif|elseif|when|case)\b|^<\?(?:php)?\s*\}?\s*(?:else|elseif|case|default)\b|^<(?:[\w.-]+:)?(?:otherwise|when)\b/i
// A mark on a method or a class, also one that goes on over several lines: [Authorize(  or  @app.get(  But "@media (…) {" and "@if (…) {" begin a block.
const badge = /^(?!@\w+\s*\((?:[^()]|\([^()]*\))*\)\s*\{$)(?:(?:\[.*\]|@[\w.]+(?:\(.*\))?|#\[.*\])$|(?:@[\w.]+|\[[A-Z][\w.]*|#!?\[\w+)\s*\((?!.*[)\]]$))/
const condition = /^-?\s*(?:<|["']?)(?:if|when|unless|only|except|rules|conditions?|enabled?|disabled?|active|suspend(?:ed)?|paused?|trigger|state|profiles?|on|needs|environment)["']?\s*[:=>]|^<\w[^<>]*\b(?:key|name)\s*=\s*["']\w*(?:enabled?|disabled?|active)["']|^(?:server_?name|serveralias|listen)\s/i
// Whoever stands in one of these is a part of the condition, and what stands beside belongs to it as well. A list called "rules" holds many of them.
const ruling = /^(?:-\s+)?["']?(?:if|when|unless|only|except|conditions?)["']?\s*[:=]/i, defining = /^["']?Conditions["']?\s*:/, isCondition = text => condition.test(text) && !defining.test(text)
// Of these, the ones that decide whether a line counts at all. In JSON "rules" and "state" are data like any other.
const deciding = { yaml: /^-?\s*["']?(?:if|when|unless|only|except|rules|conditions?|on|profiles?|enabled?|disabled?|active|suspend(?:ed)?|paused?|trigger)["']?\s*:/i, other: /^(?:["']?\w*(?:enabled?|disabled?|active)["']?\s*[:=]\s*["']?\w|<\w*(?:enabled?|disabled?|active)>|["']?(?:if|when|unless)["']?\s*[:=]\s*\S)/i }
const guarding = /^["']?(?:path|route|prefix|host|version|scope|\w*guards?|roles?|auth\w*|can[a-z]+)["']?\s*:/i
// What tells one entry of a list from the others
const identity = /^(?:-\s+)?["']?(?:\w*name|\w*id|\w*key|\w*code|type|kind|namespace|region|stage|host)["']?\s*[:=]\s*\S|^<(?:\w*name|\w*id|\w*key|\w*code|type|kind|region|stage|host)>/i
// "jobName", "order_id" and "path" name the entry in which they stand, and so do <name>…</name> and name="…".
const naming = new Set(['name', 'id', 'key', 'code', 'title', 'label', 'alert', 'path', 'route', 'slug', 'url', 'uri', 'href', 'email', 'host', 'hostname']), lastWord = word => word.split(/[_.:-]|(?<=[a-z\d])(?=[A-Z])/).at(-1).toLowerCase(), isNaming = word => naming.has(lastWord(word))
// In a file of settings an element is also known by what it speaks of: <PackageReference Include="…">, <bean class="…">
const speaking = new Set(['include', 'update', 'remove', 'ref', 'for', 'class', 'src', 'type'])
const isName = text => { const [, field, tag] = /^(?:-\s+)?["']?([\w.:-]+)["']?\s*(?::|=>?)\s*[^\s=]|^<([\w.:-]+)>\s*[^\s<]/.exec(text) ?? []; return isNaming(field ?? tag ?? '') }
// On a page a caption stands on a line of its own before what it names. A <label> that goes on over several lines names what is in it. A field is also known by what it is bound to.
const caption = /^<(?:label|dt|legend|summary|th|caption|figcaption|strong|b|h[1-6])\b[^<>]*(?:\/>|>.*\S)|^<%=?\s*\w+\.label\b|^@Html\.(?:Label|DisplayName)/i, isBound = name => /(?:^|[-:])(?:model|for)$|^htmlFor$/i.test(name)
// .Property(o => o.Note)  and on the next line  .HasMaxLength(20): the earlier step says what the later one speaks of.
const step = /^\??\.[\w$]+(?:<[^()]*>)?\(.*(?:["'`]|=>\s*\w+\.\w+\s*[,)])/
// Of a head only the name that it gives: a function without its parameters, a class without what it extends, a test with what it is called, a heading without its number. A head may be a whole program in one line, and its name stands at its beginning.
const nameIn = head => nameAt(head.slice(0, 400)), nameAt = text => /^[^"'`()]*\(\s*(["'`])(?:\\.|(?!\1).)+\1/.exec(text)?.[0]
  ?? /\b(?:class|interface|struct|record|enum|namespace|module|trait|object|protocol|extension|package|function\*?|func|fun|fn|def|sub)\s+(?:\([^()]*\)\s*)?([\p{L}\p{N}_$.:~-]+)/iu.exec(text)?.[1]
  ?? /^(?:(?:export|default|const|let|var|static|public|private|protected|internal|readonly|async|local|my|our)\s+)*["']?([\p{L}\p{N}_$.@-]+)["']?(?:\s*(?::[^=]*)?=(?!=)|:(?!:))/u.exec(text)?.[1]
  ?? [...text.matchAll(/([\p{L}_$~][\p{L}\p{N}_$.:~]*)\s*(?:<[^<>()]*>)?\s*\(/gu)].map(([, name]) => name).find(name => !/^(?:async|func|function)$/.test(name)) ?? text
const unnumbered = text => text.replace(/^[=#*\s]+/, '').replace(/^(?:\d{1,2}\.\d{1,2}\.?\s+|\d{1,2}[.)]\s*(?!\d)|第\s*\d+\s*[章節項]\s*|[（(]\d{1,2}[)）]\s*)/, '')
const leave = /^@?(?:if|unless|exit|return|goto|throw|raise|die|abort|(?:sys|os|process|Environment)\.\w*exit)\b/i, fork = /^\}?\s*(?:if|else|for|foreach|while|until|switch|try|with|do|case)\b/i
// Comments in files of a kind that nobody here knows, and lines that are never indented.
const aside = /^(?:#(?:region|endregion|\s|$)|\/\/|\/?\*|<!--|--|;)/, label = /^(?!default\b)[A-Za-z_]\w*(?:\s+slots)?\s*:$/, gate = /^\s*#\s*(if|elif|else|endif)/, making = /^\s*(?:(if)n?(?:eq|def)|(else|endif))\b/, compiled = /\.(?:cs|c|cc|cpp|cxx|h|hpp|m|mm|swift|vb)$/i
// Blocks of a template hold what stands between their two ends, whether it is indented or not.
const blocks = /(?<open>\{%-?\s*(?:if|unless|case|for|block|ifchanged|switch|with|macro)\b|\{\{[#^]\s*\w|\{#(?:if|each|await|key|snippet)\b|\{\{-?\s*(?:if|range|with|define|block)\s|<%-?\s*(?:if|unless|case|while|for|foreach|switch|begin)\b|<%[^%]*\bdo\b(?:\s*\|[^|]*\|)?\s*-?%>|<\?(?:php)?\s*(?:if|foreach|for|while|switch)\b(?=[^?]*[:{]\s*\?>)|<c:(?:if|when|otherwise|forEach)\b)|(?<turn>\{%-?\s*(?:else|elif|elsif|elseif|when)\b|\{(?:\{-?\s*\^?|:)else\b|<%-?\s*\}?\s*(?:else|elsif|elseif|when)\b|<\?(?:php)?\s*\}?\s*(?:else|elseif|case|default)\b)|(?<shut>\{%-?\s*end\w+|\{\{?\s*\/\w|\{\{-?\s*end\b|<%-?\s*(?:end\b|\}\s*-?%>|next\b|loop\b|wend\b)|<\?(?:php)?\s*(?:end(?:if|foreach|for|while|switch)|\}\s*\?>)|<\/c:(?:if|when|otherwise|forEach)>)/gi
// In SQL a routine reaches to the next one, also inside a package. A line that ends with a semicolon only announces it.
const routine = /^\s*(?:(?:create|alter)\s+(?:or\s+\w+\s+)?(?:definer\s*=\s*\S+\s+)?(?:\w+\s+)?(?:proc(?:edure)?|function|trigger|view|package|event)\b|(?:(?:member|static|constructor|overriding|final|map|order)\s+)*(?:procedure|function)\s+[\w."[\]$#]+(?!.*;\s*(?:--.*)?$))/i

// So many heads around a line count, and so many conditions before an "else".
const MOST = 100

const outlines = new WeakMap()
function outlineOf(lines, path) {
  if (!outlines.has(lines)) outlines.set(lines, new Map())
  const known = outlines.get(lines)
  if (!known.has(path)) known.set(path, outline(lines, path))
  return known.get(path)
}

function outline(lines, path) {
  const kind = path.toLowerCase().endsWith('.blade.php') ? 'phtml' : kindName(path), size = lines.length, isCompiled = compiled.test(path), isMake = /^(?:mk|(?:gnu)?makefile)$/.test(kind)
  const { silent, inside, served, bare, asides } = partsOf(path, lines), all = lines.map((_, i) => i), depth = lines.map(line => line.replaceAll('\t', '    ').search(/\S/))
  // A remark in front of a tag says nothing about the tag.
  const plain = lines.map(line => line.trim().replace(/^(?:<!--(?:(?!-->).)*-->\s*)+(?=<)/, ''))
  // Without any indentation the tags tell how deep a line stands, as long as every one of them is closed.
  if ((markup.has(kind) || pages.has(kind)) && depth.every(at => at <= 0)) {
    const found = [...depth]
    let level = 0, least = 0
    for (let i = 0; i < size; i++) {
      if (depth[i] < 0) continue
      const tags = [...bare[i].matchAll(/<(\/?)([a-z][\w:.-]*)[^<>]*?(\/?)>/gi)], leading = /^(?:<\/[^<>]*>\s*)*/.exec(bare[i].trim())[0].split('</').length - 1
      found[i] = level - leading
      for (const [, close, name, alone] of tags) if (close) level--; else if (!alone && !/^(?:area|base|br|col|embed|hr|img|input|link|meta|source|track|wbr)$/i.test(name)) level++
      least = Math.min(least, level, found[i])
    }
    if (!level && !least) found.forEach((at, i) => { depth[i] = at })
  }
  const says = i => bears(code()[i])
  // A line that shows by its place what it belongs to. The lines of a longer text, "#if", "{{- if … }}" between settings and a label such as "public:" stand where they like.
  const isStyle = /^(?:css|scss|sass|less)$/.test(kind), isKnown = bare !== lines, solid = i => depth[i] >= 0 && !silent.has(i) && !inside.has(i) && (isKnown || !aside.test(plain[i])) && !(isCompiled && (plain[i][0] === '#' || label.test(plain[i]))) && !(settings.has(kind) && /^(?:\{\{.*\}\}|\{%.*%\}|<%.*%>)$/.test(plain[i]))
  // One item of a list of YAML. The list may stand just as deep as its key.
  const isYaml = /^ya?ml$/.test(kind), isItem = i => isYaml && /^-(?:\s|$)/.test(plain[i] ?? '')
  // Every migration of Rails gives its schema another number, and how a page looks decides nothing, as long as it neither hides something nor comes out of a program.
  const looks = (all, name, value) => { const parts = /\{\{|[{<][%?]|\$\{|@/.test(value) ? [value] : value.slice(1, -1).split(/[\s;]+/).filter(part => /hid|none|invisible|collaps|disabl|show|visib/i.test(part)); return parts.length ? ` ${name}=${parts.join(' ')}` : '' }
  // In a program, "style = 'currency'" is a value, a component gets it as a word, and a tag such as <jsp:useBean> names a class that runs.
  const dress = pages.has(kind) || kind === 'php' ? /(?:^|\s+)(class|style)=("[^"]*"|'[^']*')/g : /^(?:jsx|tsx)$/.test(kind) ? /(?:^|\s+)(className|class)=("[^"]*"|'[^']*')/g : null
  const wordsOf = text => { const words = squeeze(text).replace(/(?<=\bSchema\b.*\bversion:\s*)[\d_]+/, ''); return dress && !/<\w+:\w/.test(words) ? words.replace(dress, looks) : words }
  const once = work => { let made; return () => made ??= work() }, memo = work => { const known = new Map(); return key => { if (!known.has(key)) known.set(key, work(key)); return known.get(key) } }
  // What a program does stands outside its remarks.
  // A blank behind the last "\" ends the line there, so it stays.
  const code = once(() => lines.map((line, i) => { const text = strip(line, asides.get(i)); return /\\[ \t]+$/.test(text) ? text.trimEnd() + ' |' : settle(path, text.trimEnd()) }))
  // A head may hold the parameters of a function, or a whole other function before "}, function () {". Then only its two ends count.
  const rowsOf = ({ from, to }) => to - from <= 20 ? Array.from({ length: to - from + 1 }, (_, k) => from + k) : [from, to], textAt = memo(key => { const [from, to] = key.split(' ').map(Number); return wordsOf(rowsOf({ from, to }).map(i => code()[i]).join(' ')) }), textOf = ({ from, to }) => textAt(`${from} ${to}`)
  const isHolder = head => { const text = textOf(head); return /^xslt?$/.test(kind) ? /^<xsl:(?:stylesheet|transform)\b/.test(text) : kind === 'feature' ? /^(?:Feature|Rule|機能|ルール)\s*[:：]/.test(text) : (/^(?:vb|bas|vbs|cls)$/.test(kind) ? holderInBasic : holder).test(text) && !returning.test(text) && !beginsRoutine(head) }
  const isLiteral = head => {
    const text = squeeze(bare.slice(head.from, head.to + 1).join(' '))
    // The blocks of a build script are settings, as long as they do nothing in an order.
    if (/^(?:gradle|kts)$/.test(kind) && /^(?!do(?:First|Last)?\b|\w*(?:[eE]valuate|[eE]ach)\b|(?:exec|copy|delete|task|tasks|try|finally|else|repeat|synchronized)\b)[a-z]\w*\s*\{$/.test(text) && !(kind === 'kts' && /^(?:run|let|also|with|lazy|buildString|runBlocking|launch|async)\b/.test(text))) return true
    return (list.test(text) || (!plainBraces.has(kind) && object.test(text)) || (kind === 'rb' && /=\s*\{$/.test(text)) || (kind === 'go' && /\S\{$/.test(text)) || (/^ps[md]?1$/.test(kind) && /@[({]$/.test(text))) && !returns.test(text) && !beginsRoutine(head)
  }
  // "function Fee({", "= ({" and "fee({" begin a function when the brace that takes its parameters apart ends in "}) {" or "}) => {". The bracket of the parameters has to close there, so "}, () => {" is none.
  function beginsRoutine({ from, to }) {
    let end = to + 1
    while (end < size && end < to + 200 && (depth[end] > depth[from] || !solid(end))) end++
    const text = bare[end]?.trim() ?? ''
    if (depth[end] !== depth[from] || !/^[}\]]/.test(text)) return false
    let open = 0, k = 1
    for (; k < text.length && open >= 0; k++) if ('([{'.includes(text[k])) open++; else if (')]}'.includes(text[k])) open--
    const rest = text.slice(k).replace(/^[)\]]+/, '')
    return open < 0 && (/^(?::\s*\S.*?)?\s*(?:=>|\{)/.test(rest) || (!rest && /^\s*\{$/.test(bare[end + 1] ?? '')))
  }

  // ".RequireAuthorization();" below "})" goes on with the statement above it. In a style sheet, in a list such as .gitignore and in the text of a page such a word begins something else.
  const isChained = pages.has(kind) || (braced.has(kind) && !isStyle) || /^(?:rb|py|pyi|ex|exs|vb)$/.test(kind), isStep = i => isChained && /^(?:\??\.|->)[\p{L}_$]/u.test(plain[i]) && (!pages.has(kind) || served.has(i))
  // "): number {", ") -> int:" and "}) => {" end a head that began further up.
  const isTail = i => { const text = bare[i].trim(); return /^[)\]]/.test(text) || isStep(i) || (/^\}\s*[^\s;]/.test(text) && !onward.test(text)) || begun()[i] >= 0 }
  // "options = {}) {" ends a head as well: it closes a bracket that a line further up, just as deep, left open. For such a line, that one.
  const begun = once(() => {
    const open = [], found = []
    for (let i = 0; i < size; i++) {
      let from = -1
      for (const c of bare[i]) if ('([{'.includes(c)) open.push(i); else if (')]}'.includes(c)) { const line = open.pop() ?? -1; if (line < i) from = line }
      found.push(from >= 0 && depth[from] === depth[i] && !/^[)\]}]/.test(bare[i].trim()) ? from : -1)
    }
    return found
  })
  // For each line: the nearest one above it that stands less deep, and the nearest that stands no deeper. For the end of a head, its beginning. For a line in a longer text, the line where that begins.
  const above = once(() => {
    const lower = [], level = [], openers = [], begins = [], open = []
    for (let i = 0; i < size; i++) {
      let k = open.length - 1
      while (depth[open[k]] > depth[i]) k--
      const near = open[k], isLevel = depth[near] === depth[i]
      if (isLevel) k--
      level.push(near)
      lower.push(!isLevel || !isItem(i) ? open[k] : isItem(near) ? lower[near] : near)
      // The statement before such a step may end with a bracket on a line of its own. It begins further up.
      let prior = near
      while (/^(?:[)\]}]+|end)$/.test(bare[prior]?.trim()) && depth[level[prior]] === depth[i]) prior = level[prior]
      openers.push(begun()[i] >= 0 ? begun()[i] : !isLevel ? -1 : isTail(prior) ? openers[prior] : prior)
      begins.push(inside.has(i) ? begins[i - 1] : i)
      // Whatever stands no less deep than this line is out of sight from now on.
      if (solid(i)) { open.length = k + 1; open.push(i) }
    }
    return { lower, level, openers, begins }
  })
  const opener = tail => above().openers[tail], begin = at => above().begins[at]
  // "}, {" ends one entry of a list and begins the next, and ") : (" ends one branch and begins the other.
  const isBetween = i => /^[}\])]+\s*,\s*[[{(]+$/.test(bare[i].trim()), isTurn = i => /^[}\])]+\s*:\s*[[{(]+$/.test(bare[i].trim())
  // A brace on a line of its own belongs to the line above it, and so do ">" of a tag, "then", "do", and in SQL "BEGIN".
  const isLone = i => !bears(plain[i]) || /^(?:then|do|\/?>)$/.test(plain[i]) || (statements.has(kind) && /^begin$/i.test(plain[i]))
  // For each line, the line where the last bracket that it leaves open is closed.
  const closes = once(() => {
    const open = [], found = new Array(size).fill(size)
    for (let i = 0; i < size; i++) for (const c of bare[i]) if ('([{'.includes(c)) open.push(i); else if (')]}'.includes(c)) { const from = open.pop(); if (from < i) found[from] = Math.min(found[from], i) }
    return found
  })
  // A head goes on until its brackets are closed or its block begins. Whoever stands inside those brackets stands under the first line only, and not under a block that was closed before. With the end of the file as `at`, the first block counts.
  function headEnd(from, at) {
    if (/^<[\w:.-]/.test(plain[from])) return tagEnd(from, at)
    const open = []
    for (let i = from; i < at && i < from + 80; i++) {
      for (const c of bare[i]) if ('([{'.includes(c)) open.push({ c, i }); else if (')]}'.includes(c)) open.pop()
      const last = open.at(-1)
      // "if a &&" and "case 1," go on in the next line, also without a bracket.
      if ((!last || (last.c === '{' && (at === size || closes()[last.i] >= at))) && !/(?:\\|&&|\|\||\b(?:and|or|not|andalso|orelse))$|^\s*(?:case|when)\b.*,$/i.test(bare[i])) return i
    }
    return from
  }
  // The line on which a tag ends, unless that is no line above `at`. A tag may hold a whole picture.
  const tagEnd = (from, at) => { const end = closingOf(from); return end < at ? end : from }, closingOf = memo(from => {
    let quote = '', braces = 0
    for (let i = from; i < size && i < from + 80; i++) for (const c of plain[i]) {
      if (quote) { if (c === quote) quote = '' }
      else if (c === '"' || c === "'") quote = c
      else if (c === '{') braces++
      else if (c === '}') braces--
      else if (c === '>' && braces <= 0) return i
    }
    return size
  })

  // For each line, the line whose bracket holds it. Only for programs with braces, and only when all of their brackets fit together.
  let holders
  function holderOf(at) {
    if (!holders) {
      const open = [], found = []
      let whole = braced.has(kind)
      for (let i = 0; i < size && whole; i++) {
        const lead = /^[\s)\]}]*/.exec(bare[i])[0].length
        for (let k = 0; k <= bare[i].length; k++) {
          if (k === lead) found.push(open.at(-1)?.i ?? -1)
          const c = bare[i][k]
          if ('([{'.includes(c ?? ' ')) open.push({ c, i }); else if (')]}'.includes(c ?? ' ') && '([{'.indexOf(open.pop()?.c) !== ')]}'.indexOf(c)) whole = false
        }
      }
      holders = whole && !open.length ? found : []
    }
    return holders[at] ?? -1
  }
  const written = i => { while (i >= 0 && !solid(i)) i--; return i }
  const firstOf = i => i >= 0 && isTail(i) && opener(i) >= 0 ? opener(i) : i

  // The heads that a line stands under, from the nearest to the outermost.
  function chainOf(at) {
    const heads = [], start = begin(at)
    if (start !== at) heads.push({ from: start, to: start })
    let top = start, brace = null
    const isShort = i => isBetween(i) || isTurn(i)
    if (isTail(start) && opener(start) >= 0) { top = opener(start); heads.push({ from: top, to: isShort(start) ? top : start }) }
    let child = top
    for (let i = above().lower[top]; i >= 0 && heads.length < MOST;) {
      const first = isTail(i) ? opener(i) : -1
      if (first < 0 && isLone(i)) {
        const near = above().level[i]
        // Behind a comma a bracket begins the next entry of a list, and the entry before it says nothing about this one. The first line of a long head may end with a comma as well. Deeper than another bracket it begins the first entry.
        child = i
        if (/^[[({]+$/.test(plain[i]) && ((/,$/.test(bare[near]?.trim()) && closes()[near] > i) || (depth[near] < depth[i] && /[[({]$/.test(bare[near].trim())))) { brace = null; i = above().lower[i] } else { brace ??= i; i = near }
        continue
      }
      if (isTurn(i)) heads.push({ from: i, to: i })
      heads.push(first >= 0 ? { from: first, to: isShort(i) ? first : brace ?? i } : { from: i, to: brace ?? headEnd(i, child) })
      child = first >= 0 ? first : i
      i = above().lower[i]
      brace = null
    }
    // A line that somebody forgot to indent, or a program without any indentation: here the brackets know better.
    for (let i = heads.at(-1)?.from ?? top, hold; heads.length < MOST && (hold = holderOf(i)) >= 0;) {
      const from = firstOf(isLone(hold) ? written(hold - 1) : hold)
      if (from < 0) break
      heads.push({ from, to: hold })
      i = from
    }
    return heads
  }
  const beside = (from, way) => {
    let i = from + way
    while (i >= 0 && i < size && (depth[i] > depth[from] || !solid(i) || (isLone(i) && depth[i] === depth[from]) || (isItem(i) && !isItem(from) && depth[i] === depth[from]))) i += way
    if (depth[i] !== depth[from]) return -1
    return way < 0 && isTail(i) && opener(i) >= 0 ? opener(i) : i
  }
  // An "else" says nothing without what stands before it. "case" and "when" are one of many, so only what they are chosen by counts.
  function branches({ from }) {
    // <choose> … <otherwise>, also in the settings of a program
    if (settings.has(kind) && !/^<(?:[\w.-]+:)?(?:otherwise|when)\b/i.test(plain[from])) return []
    const found = [], wordOf = i => /^(?:<(?:[\w.-]+:)?)?(\w*)/.exec(plain[i])[1].toLowerCase(), single = /^(?:case|when)$/.test(wordOf(from)) && wordOf(from)
    const isElse = i => onward.test(plain[i]) || (/^<\w/.test(plain[i]) && /\bv-else(?:-if)?\b/.test(textOf({ from: i, to: tagEnd(i, size) })))
    for (let i = from; found.length < MOST && isElse(i);) {
      let k = beside(i, -1)
      while (k >= 0 && (/^<\/|^(?:end\w*|fi|done|esac)\b/i.test(plain[k]) || wordOf(k) === single)) k = beside(k, -1)
      if (k < 0) break
      // Only what the other branch depends on counts, and not what is done there.
      found.push({ from: k, to: headEnd(k, size) })
      // "case x" of Ruby begins what "when" goes on with.
      if (wordOf(i) === 'when' && wordOf(k) === 'case') break
      i = k
    }
    return found
  }
  // "case 1:" right above "case 2:", and ".a," above ".b {": each of them leads to what follows.
  const stacked = from => {
    const found = []
    for (let i = from - 1; i >= 0; i--) if (solid(i)) { if (depth[i] !== depth[from] || !(isStyle ? /,$/ : /^(?:case\b.*|default\s*):$/).test(bare[i].trim())) break; found.push(i) }
    return found
  }
  const isBadge = i => badge.test(plain[i]) || (kind === 'vb' && /^<[A-Z][\w.]*(?:\(.*\))?>\s*_?$/i.test(plain[i]))
  // What a mark stands above, for the mark and for the lines in it
  const ownerOf = at => { const mark = [begin(at), ...chainOf(at).map(head => head.from)].find(isBadge); if (mark === undefined) return -1; let i = mark; while (isBadge(i) && beside(i, 1) >= 0) i = beside(i, 1); return i }
  const badges = from => { const found = []; for (let last = from, i = beside(from, -1); i >= 0 && isBadge(i); last = i, i = beside(i, -1)) found.push({ from: i, to: last - 1 }); return found }

  // Tags stand in pages and in the components of a program.
  const isTagged = pages.has(kind) || /^(?:php|jsx|tsx|js|dart)$/.test(kind)
  // Between its programs, a file of PHP is a page as well.
  const isPage = at => (pages.has(kind) || kind === 'php') && !served.has(at), holding = at => !braced.has(kind) || isPage(at) ? blocksAround(at) : []

  // Everything that has to be read again when it changes, as numbers of lines.
  function around(at) {
    const found = new Set([at]), add = ({ from, to }) => { for (let i = from; i <= to; i++) found.add(i) }
    if (papers.has(kind)) add(sectionAt(at, add))
    else if (statements.has(kind)) { if (!routineAt(at, add)) statementAt(at, add) }
    else {
      const heads = chainOf(at), start = begin(at)
      // The other attributes of a tag that goes on over several lines
      if (heads.length && /^<[\w:.-]/.test(plain[heads[0].from]) && tagEnd(heads[0].from, size) >= at) add({ from: heads[0].from, to: tagEnd(heads[0].from, size) })
      if (/^(?:csv|tsv|tab)$/.test(kind)) add({ from: Math.max(0, plain.findIndex(Boolean)), to: Math.max(0, plain.findIndex(Boolean)) })
      const table = pages.has(kind) ? heads.find(({ from }) => /^<table\b/i.test(plain[from])) : undefined
      if (table) add(topOfTable(table.from))
      if (settings.has(kind)) inSettings(at, [start, ...heads.map(head => head.from)], add)
      else if (isPage(at) && !heads.some(isRoutine)) branches({ from: start }).forEach(add)
      // The tags around a program are no part of it.
      else inProgram(at, start, served.has(at) ? heads.filter(head => !/^<[a-z]/i.test(plain[head.from])) : heads, add)
      for (const i of [...pieceOf(at), ...blockOfServer(heads)]) found.add(i)
      // What every scenario begins with
      if (kind === 'feature') { let i = start; while (i >= 0 && !/^(?:Background|背景)\s*[:：]/i.test(plain[i])) i--; if (i >= 0) entryAt(i).body.forEach(row => found.add(row)) }
      if (kind === 'dockerfile' && titled()[at] >= 0) found.add(titled()[at])
    }
    for (const block of holding(at)) block.forEach(i => found.add(i))
    return found
  }
  // One statement, one value or one paragraph may go on over several lines that stand equally deep: behind "\", "|" or "&&", in a long text of YAML or TOML, up to the semicolon of nginx, between two tags of a page.
  // A RewriteCond decides about the rule below it.
  const isNginx = once(() => kind === 'conf' && bare.some(line => /[^\s;];\s*$/.test(line)))
  const joins = i => {
    if (!plain[i] || !plain[i + 1]) return false
    if (scalars().has(i + 1) || inside.has(i + 1)) return true
    if (/(?:(?:^|[^\\])\\|\||&&|\^)\s*$/.test(bare[i]) || (/^psm?1$/.test(kind) && /`$/.test(lines[i])) || /^rewritecond\b/i.test(plain[i])) return true
    if (isNginx() && !/[;{}]\s*$/.test(bare[i])) return true
    // A paragraph of a page goes on behind <br>, and in small letters. Two links side by side are none, and neither are the rules of a <style>.
    const isBare = k => /^[^<{@%]/.test(plain[k]), isWords = k => isBare(k) || /^<(?:a|b|br|code|em|i|small|span|strong|u)\b/i.test(plain[k])
    return pages.has(kind) && isPage(i) && !styled()[i] && isWords(i + 1) && ((isWords(i) && depth[i] === depth[i + 1] && (isBare(i) || isBare(i + 1))) || (/^<(p|li|td|th|dd|dt|blockquote|figcaption)\b[^<>]*>\s*\S/i.test(plain[i]) && !new RegExp(`</${/^<(\w+)/.exec(plain[i])[1]}>`, 'i').test(plain[i])))
  }
  // The first row of a table on a page names its columns.
  const topOfTable = memo(from => { let i = from; while (i < size && i < from + 20 && !/<(?:thead|tr)\b/i.test(plain[i])) i++; let end = i; while (end < size && end < i + 40 && !/<\/(?:thead|tr)>/i.test(plain[end])) end++; return end < size && end < i + 40 && plain.slice(i, end + 1).some(text => /<th\b/i.test(text)) ? { from: i, to: end } : { from, to: from } })
  const styled = once(() => { let isOpen = false; return plain.map(text => { if (/<style\b/i.test(text)) isOpen = true; if (/<\/style/i.test(text)) isOpen = false; return isOpen }) })
  function pieceOf(at) {
    let from = at, to = at
    while (at - from < 60 && joins(from - 1)) from--
    while (to - at < 60 && joins(to)) to++
    // The remarks of a script in YAML do nothing.
    const found = Array.from({ length: to - from + 1 }, (_, k) => from + k).filter(i => !(scalars().has(i) && plain[i][0] === '#'))
    // Whoever quotes the name of a list or of a longer text speaks about all of it.
    if (settings.has(kind) && /[:=]\s*(?:[|>][+-]?\d?[+-]?|[[{])?$/.test(bare[at].trimEnd())) { let end = at + 1; while (end < size && end - at <= 41 && (!plain[end] || depth[end] > depth[at] || (depth[end] === depth[at] && isItem(end) && !isItem(at)))) end++; if (end - at <= 41) for (let i = at + 1; i < end; i++) found.push(i) }
    return found
  }
  // "location / {" of nginx and <Directory …> of Apache are entries: what stands in them belongs together.
  function blockOfServer(heads) {
    const head = heads.find(({ from }) => /^(?:location|upstream|if|map|geo|limit_except)\b.*\{$|^<(?:Directory|Location|Files|If|Limit)\w*\b/i.test(plain[from])), found = []
    if (kind !== 'conf' || !head) return found
    for (let i = head.from; i < size && i - head.from <= 40 && (i === head.from || !plain[i] || depth[i] > depth[head.from]); i++) found.push(i)
    return found
  }
  // A function in a page, and in Razor a block of code. "@if (…) {" and a tag are none.
  const isRoutine = head => { const text = squeeze(bare.slice(head.from, head.to + 1).join(' ')); return /^@(?:code|functions)?\s*\{?$/.test(text) || (!/^(?:<|[@}]?\s*(?:if|for|foreach|while|switch|else|using|lock|await)\b)/i.test(text) && (/\)\s*(?::[^{]*)?\{$|=>\s*\{$/.test(text) || /^(?:(?:public|private|protected|static|async|export|default)\s+)*(?:function|def|sub)\b/i.test(text))) }

  // "create(" on one line and "persist(" on the next one only lead to the object that they get, also when it is their second one.
  // The parameters of a function stand in such brackets as well, and there the program follows.
  const isCall = head => /[\w$\])>]\s*\($/.test(textOf(head)) && !fork.test(plain[head.from]) && !/^[)\]}]+\s*(?::\s*\S.*|->.*)?\s*(?:=>|\{|:$|throws\b|where\b)/.test(bare[closes()[head.from]]?.trim())
  function literalsOf(heads, start) {
    const literal = new Set(), beginsAlone = child => /^[[{]+$/.test(plain[above().lower[child]])
    for (const [k, head] of heads.entries()) if (isLiteral(head) || ((k ? literal.has(heads[k - 1]) || beginsAlone(heads[k - 1].from) : beginsAlone(start)) && isCall(head))) literal.add(head)
    return literal
  }

  function inProgram(at, start, heads, add) {
    // Whoever quotes the first line of a function, or a mark above it, speaks about the function.
    const marked = from => { while (isBadge(from) && beside(from, 1) >= 0) from = beside(from, 1); return { from, to: headEnd(from, size) } }
    // A variable of a style sheet says nothing about the next one, unless a function works with it.
    const isAlone = isStyle && /^(?:--|[$@])[\w-]+\s*:/.test(plain[at]) && !heads.some(head => /^(?:@(?:function|mixin)\b|=[\w-]|[.#][\w-]+\s*\([^()]*\)\s*(?:when\b.*)?\{?$)/.test(textOf(head)))
    const literal = literalsOf(heads, start)
    let outer = isAlone ? undefined : heads.findLast(head => !isHolder(head) && !literal.has(head))
    if (outer) outer = marked(outer.from)
    else {
      const own = marked(start)
      if (isHolder(own)) [own, ...badges(own.from)].forEach(add); else outer = own
      if (literal.size) inList(at, [start, ...[...literal].map(head => head.from)], add)
    }
    // What a framework gets to know about a class, such as its page and its parts, says nothing about one of its methods. Its address and its guards do.
    for (const head of heads) for (const { from, to } of badges(head.from)) if (isHolder(head) && /\(\s*\{$/.test(bare[from].trimEnd())) { for (let i = from; i <= to; i++) if (i === from || guarding.test(plain[i]) || condition.test(plain[i])) add({ from: i, to: i > from && /[[({]$/.test(bare[i].trimEnd()) ? Math.min(closes()[i], to) : i }) } else add({ from, to })
    if (outer) {
      const from = branches(outer).at(-1)?.from ?? outer.from
      badges(from).forEach(add)
      add({ from, to: endOf(outer, at) })
    }
    // At the top of a script, an earlier way out decides whether this line runs at all.
    if ((!outer || outer.from === start || fork.test(plain[outer.from])) && depth[outer?.from ?? start] === 0) for (let i = 0; i < start; i++) if (depth[i] === 0 && solid(i) && leave.test(plain[i])) add({ from: i, to: Math.min(headEnd(i, size), start) })
  }
  function endOf({ from, to }, at) {
    let i = Math.max(to, at) + 1
    while (i < size && !(solid(i) && says(i) && depth[i] <= depth[from] && !/^[)\]}]/.test(plain[i]) && !onward.test(plain[i]) && !isStep(i))) i++
    return i - 1
  }

  // The section of a file such as "[Fees]", as the lines before and behind it
  function reachOf(at) {
    const isHead = i => /^\s*\[.+\]/.test(lines[i])
    let top = -1, end = size
    if (sectioned.has(kind)) {
      top = at
      while (top >= 0 && !isHead(top)) top--
      for (end = Math.max(top, at) + 1; end < size && !isHead(end);) end++
    }
    return [top, end]
  }
  // The conditions of a unit of systemd stand in another section and decide about all of it. In a file of properties "mail.enabled" switches everything that begins with "mail.".
  const gates = once(() => {
    const units = [], switches = new Map()
    if (/^(?:service|timer|socket|mount|automount|network|netdev)$/.test(kind)) units.push(...all.filter(i => /^(?:condition|assert)\w+\s*=/i.test(plain[i])))
    if (kind === 'properties') for (const i of all) { const name = /^([\w.-]+)\.(?:enabled?|disabled?|active)\s*[:=]/i.exec(plain[i])?.[1]; if (name) switches.set(name, [...(switches.get(name) ?? []), i]) }
    return { units, switches }
  })
  function gatesOf(at) {
    const { units, switches } = gates(), parts = switches.size ? /^[\w.-]+(?=\s*[:=])/.exec(plain[at])?.[0].split('.') ?? [] : []
    return [...units, ...parts.flatMap((_, n) => switches.get(parts.slice(0, n + 1).join('.')) ?? [])].filter(i => i !== at)
  }
  function inSettings(at, nodes, add) {
    const [top, end] = reachOf(at)
    gatesOf(at).forEach(i => add({ from: i, to: i }))
    // [[rules]] begins one entry of a list.
    if (top >= 0) add({ from: top, to: /^\s*\[\[/.test(lines[top]) && end - top <= 40 ? end - 1 : top })
    inList(at, nodes, add, i => i > top && i < end)
    if (markup.has(kind)) { inElement(at, nodes.slice(1), add); for (const from of nodes) branches({ from }).forEach(add) }
    rulesBefore(nodes).forEach(i => add({ from: i, to: i }))
  }
  // GitLab takes the first of the rules that fits, so those before an entry decide about it. Elsewhere nobody knows what the order means.
  function rulesBefore(nodes) {
    const found = [], own = nodes.find(i => isYaml && /^(?:-\s+)?["']?rules["']?\s*:$/.test(plain[above().lower[i]]))
    if (own === undefined) return found
    const entries = [own]; for (const way of [-1, 1]) for (let i = beside(own, way); isItem(i); i = beside(i, way)) entries.push(i)
    if (entries.some(from => entryAt(from).body.some(i => /^(?:-\s+)?when\s*:\s*(?:never|always|manual|on_success|on_failure|delayed)\b/.test(plain[i])))) for (const from of entries) if (from < own) found.push(...entryAt(from).body)
    return found
  }
  // The next line that switches something on or off, among those that stand beside this one under the same head. Each step is made only once, however many lines ask.
  const steps = new Map()
  function nextSwitch(node, way) {
    const passed = [], key = i => way * (i + 1)
    let i = node, found
    while (found === undefined) {
      if (steps.has(key(i))) { found = steps.get(key(i)); break }
      passed.push(i)
      const next = beside(i, way)
      if (!(next >= 0) || above().lower[next] !== above().lower[node] || (isYaml && /^---/.test(lines[next]))) found = -1
      else if (isCondition(plain[next]) && !isItem(next)) found = next
      else i = next
    }
    for (const one of passed) steps.set(key(one), found)
    return found
  }
  // Of the settings beside a line, and beside each of its heads, only those count that switch something on or off. Those of the next object stand just as deep and belong to another one.
  // An entry may begin with its condition: "- when: …". That of the next entry has nothing to do with this one, and a list called "rules" is no condition for what stands in it.
  function switchesOf(nodes, reaches, isMeant = () => true) {
    const found = nodes.filter(i => isItem(i) && condition.test(plain[i]) && isMeant(i))
    // The first line of an entry stands less deep than its other fields.
    if (isItem(nodes[0])) { const [first] = nodes, inner = depth[first] + /^-\s*/.exec(plain[first])[0].length; for (let i = first + 1; i < size && i <= first + 60 && (!plain[i] || depth[i] > depth[first]); i++) if (depth[i] === inner && isCondition(plain[i]) && isMeant(i)) found.push(...below(i)) }
    for (const node of nodes.slice(1)) if (ruling.test(plain[node]) && !defining.test(plain[node])) found.push(...below(node))
    for (const node of nodes) for (const way of [-1, 1]) for (let i = nextSwitch(node, way); i >= 0 && reaches(i); i = nextSwitch(i, way)) if (isMeant(i)) found.push(...below(i))
    return found
  }
  function inList(at, nodes, add, reaches = () => true) {
    switchesOf(nodes, reaches).forEach(i => add({ from: i, to: i }))
    entriesAround(at).forEach(i => add({ from: i, to: i }))
    commandsAround(at).forEach(i => add({ from: i, to: i }))
  }
  // script:  with one command in each entry. The earlier ones prepare the later ones.
  function commandsAround(at) {
    let first = at
    while (plain[beside(first, -1)]?.startsWith('- ')) first = beside(first, -1)
    // The key stands less deep than its list, or just as deep.
    const near = beside(first, -1), key = near < 0 ? above().lower[first] : near
    return plain[at].startsWith('- ') && /(?:script|run|commands?|cmd|exec)["']?\s*:$/i.test(bare[key]?.trimEnd()) ? below(key) : []
  }
  // A key with all that stands under it. In YAML a list may begin right below its key.
  function below(key) {
    const found = [key], begins = !isItem(key), few = /^["']?environment\b/i.test(plain[key])
    for (let i = key + 1; i < size && i <= key + 60; i++) {
      if (!plain[i]) continue
      if (!(depth[i] > depth[key] || (begins && depth[i] === depth[key] && /^-(?:\s|$)/.test(plain[i])))) break
      if (!few || identity.test(plain[i])) found.push(i)
    }
    return found
  }
  // The entries of the lists around a line, from the nearest to the outermost: a step of a job, a record of data. A "[" behind a comma or another bracket begins one, and below a key it opens the list. `isDirect` tells which of their lines stand in no smaller part.
  // The brace below "fees = new()" opens the list itself.
  const opensList = i => { const near = written(i - 1); return /^@?\{$/.test(plain[i]) && depth[near] === depth[i] && /=\s*(?:new\b.*[^,;])?$/.test(bare[near].trimEnd()) }
  const beginsEntry = i => (/^(?:\s*-(?:\s|$)|\s+@?\{\s*$)/.test(lines[i]) && !opensList(i)) || (/^\s+(?:\[|\(|array\()\s*$/.test(lines[i]) && /[[(,]$/.test(bare[written(i - 1)]?.trim())) || isBetween(i) || /\[\s*\{$/.test(bare[i].trim())
  function entriesOf(at) {
    const found = []
    for (let i = at, level = Infinity; i >= 0 && level > 0; i--) if (depth[i] < level && (i === at || solid(i))) { level = depth[i]; if (beginsEntry(i)) found.push(entryAt(i)) }
    // "- delete" is no entry that could tell where the line stands. The one around it does.
    return found.filter(({ from, body }) => from !== at || body.length > 1)
  }
  const entryAt = memo(from => {
    let end = from + 1
    while (end < size && (!solid(end) || depth[end] > depth[from])) end++
    // A long text in quotation marks belongs to whoever gets it.
    while (end > from + 1 && !solid(end - 1) && !(inside.has(end - 1) && begin(end - 1) >= from)) end--
    // "jobs": [{  belongs to the list, and not to its first entry.
    const body = Array.from({ length: end - from }, (_, k) => from + k).filter(i => says(i) && !(i === from && /\[\s*\{$/.test(bare[i].trim()))), direct = body.reduce((least, k) => k > from ? Math.min(least, depth[k]) : least, Infinity), isDirect = k => k === from || (depth[k] === direct && !isItem(k))
    return { from, body, isShort: end - from <= 40, isDirect, named: once(() => namedIn(body, isDirect)) }
  })
  // An entry belongs together. Of the entries around it, and of a whole document of Kubernetes, only what names them.
  function entriesAround(at) {
    const found = new Set(), heads = new Set(chainOf(at).map(({ from }) => from))
    for (const [n, { body, isShort, isDirect }] of entriesOf(at).entries()) for (const k of body) if ((!n && isShort) || (isDirect(k) && (!n || identity.test(plain[k])))) found.add(k)
      // An entry may carry the condition of all that it holds, also behind it.
      else if (isDirect(k) && !heads.has(k) && isCondition(plain[k].replace(/^-\s+/, ''))) below(k).forEach(row => found.add(row))
    if (!/^ya?ml$/.test(kind)) return found
    for (const i of documents()[at]) found.add(i)
    return found
  }
  // For every line, the lines that say what its document of YAML is.
  const documents = once(() => {
    const all = []
    for (let top = 0, last; top < size; top = last + 1) {
      for (last = top; last < size - 1 && !/^---/.test(lines[last + 1]);) last++
      const rows = Array.from({ length: last - top + 1 }, (_, k) => top + k), sort = rows.find(i => /^kind:\s*\S/.test(lines[i])), about = rows.find(i => /^metadata:\s*$/.test(lines[i]))
      // Spring keeps the settings of several profiles in one file.
      const told = rows.filter(i => /^\s*(?:on-profile|on-cloud-platform)\s*:/.test(lines[i]))
      if (sort !== undefined && about !== undefined) { told.push(sort); for (let k = about + 1; k <= last && !(plain[k] && depth[k] === 0); k++) if (/^\s{1,4}(?:name|namespace):/.test(lines[k])) told.push(k) }
      for (const i of rows) all[i] = told
    }
    return all
  })
  // What stands between the two tags of an element. `isTwin` tells whether it stands beside others of its name. Many lines stand in the same one.
  // The name of an object of Kubernetes stands below "metadata".
  const namedIn = (rows, isDirect) => rows.filter(i => isName(plain[i]) && (isDirect(i) || (/^(?:-\s+)?metadata\s*:$/.test(plain[above().lower[i]] ?? '') && isDirect(above().lower[i])))).slice(0, 8), elementOf = memo(from => {
    const tag = /^<([\w:.-]+)/.exec(plain[from])[1], start = tagEnd(from, size)
    let end = start + 1
    while (end < size && (!plain[end] || depth[end] > depth[from])) end++
    const body = Array.from({ length: end - start - 1 }, (_, k) => start + 1 + k).filter(says), direct = body.reduce((least, i) => Math.min(least, depth[i]), Infinity)
    const stands = way => { let i = beside(from, way); while (i >= 0 && plain[i].startsWith('</')) i = beside(i, way); return i >= 0 && new RegExp(`^<${tag.replace(/\./g, '\\.')}[\\s>/]`).test(plain[i]) }
    const isDirect = i => depth[i] === direct
    return { tag, start, body, isDirect, named: once(() => namedIn(body, isDirect)), isTwin: once(() => stands(-1) || stands(1)) }
  })
  // An element that stands beside others of its name is one entry. One that holds words between its tags, such as a statement of SQL, belongs together as well.
  function inElement(at, nodes, add) {
    const from = nodes.find(i => /^<[\w:.-]/.test(plain[i])), { tag, start, body, isDirect, isTwin } = from === undefined ? {} : elementOf(from)
    if (!tag || /group$/i.test(tag) || start >= at) return
    const whole = body.length <= 60 && (body.some(i => isDirect(i) && !plain[i].startsWith('<')) || isTwin())
    for (const i of body) if (whole || (isDirect(i) && identity.test(plain[i]))) add({ from: i, to: i })
  }
  // Each block that is open here, with its first line and every "else" up to this one. The file is read once for all of its lines.
  const blocksBy = marks => {
    let opened
    return at => {
      if (!opened) {
        let open
        opened = lines.map((line, i) => {
          const before = open
          for (const { open: opens, turn } of marks(line)) open = opens ? { rows: [i], up: open } : turn ? open && { rows: [...open.rows, i], up: open.up } : open?.up
          return before
        })
      }
      const found = []
      for (let block = opened[at]; block; block = block.up) found.unshift(block.rows)
      return found
    }
  }
  const blocksAround = blocksBy(line => [...line.matchAll(blocks)].map(({ groups }) => groups))
  // In C#, C and a makefile, "#if"
  const gatesAround = blocksBy(line => { const word = isCompiled || isMake ? (isMake ? making : gate).exec(line)?.slice(1).find(Boolean) : null; return word ? [{ open: word === 'if', turn: /^el/.test(word) }] : [] })

  // 「第1章 …」, "[Fees]", "2.1 Fees" and 「3 送料」 above a text. In a list of steps another number or an indented line follows, and "2 errors found" is no heading.
  const numbered = /^\d{1,2}(?:((?:\.\d{1,2})+)[.)]?\s+\S|[.)]\s+\S|\s+[^\x00-\x7f])/, signOf = i => /^第\s*[\d０-９一二三四五六七八九十]+\s*([章節項条部編])/.exec(plain[i])?.[1] ?? (/^\[[^\]]{1,60}\]$/.test(plain[i]) ? '[' : numbered.test(plain[i]) && !/[。.;；]$/.test(plain[i]) && [i + 1, i + 2].every(k => !numbered.test(plain[k]) && !(depth[k] > 0)) ? 'number' + (numbered.exec(plain[i])[1] ?? '').split('.').length : null)
  // The headings of a document: "## Fees", a line that is underlined, and in plain text one that begins with a mark such as "■".
  const titles = once(() => {
    const found = [], seen = [], rankOf = mark => { if (!seen.includes(mark)) seen.push(mark); return seen.indexOf(mark) + 1 }, marked = { org: /^(\*+)\s+\S/, adoc: /^(=+|#+)\s+\S/, asciidoc: /^(=+|#+)\s+\S/ }[kind] ?? (['rst', 'txt', 'text'].includes(kind) ? /^(?!)()/ : /^(#{1,6})\s+\S/), isPlain = ['rst', 'txt', 'text'].includes(kind)
    let fenced = false
    for (let i = 0; i < size; i++) {
      if (/^(?:```|~~~)/.test(plain[i])) { fenced = !fenced; continue }
      if (fenced || !plain[i]) continue
      const mark = marked.exec(lines[i])?.[1], under = /^([=~^"'*+#.:_`-])\1{2,}$/.exec(plain[i + 1] ?? '')?.[1]
      if (mark) found.push({ at: i, rank: mark.length })
      else if (under && letters(plain[i]) && !(plain[i - 1] ?? '') && (isPlain || '=-'.includes(under))) found.push({ at: i, rank: isPlain ? rankOf(under) : '=-'.indexOf(under) + 1 })
      else if (isPlain && /^[■□◆◇●○▼▽★☆【]/.test(plain[i])) found.push({ at: i, rank: rankOf(plain[i][0]) })
      else if (isPlain && !plain[i - 1]) { const sign = signOf(i); if (sign) found.push({ at: i, rank: rankOf(sign) }) }
    }
    return found
  })
  const headings = once(() => { const all = titles(), least = all.reduce((least, title) => Math.min(least, title.rank), Infinity); return { least, isSingle: all.filter(title => title.rank === least).length === 1, places: new Set(all.map(title => title.at)) } })
  function sectionAt(at, add) {
    const all = titles(), mine = all.findLast(title => title.at <= at), end = all.find(title => title.at > at && (!mine || title.rank <= mine.rank))?.at ?? size, from = mine?.at ?? 0
    for (let level = mine?.rank ?? 0, k = all.indexOf(mine) - 1; k >= 0 && level > 1; k--) if (all[k].rank < level) { add({ from: all[k].at, to: all[k].at }); level = all[k].rank }
    // One row of a table says nothing about another. The first row names the columns.
    const isRow = i => plain[i]?.startsWith('|')
    if (isRow(at)) {
      let first = at, last = at
      while (isRow(first - 1)) first--
      while (isRow(last + 1)) last++
      add({ from: first, to: first })
      if (end - from <= 80) { add({ from, to: first - 1 }); add({ from: last + 1, to: end - 1 }) } else if (mine) add({ from, to: from })
      return { from: at, to: at }
    }
    if (end - from <= 80) return { from, to: end - 1 }
    // Of a long section, the paragraph
    if (mine) add({ from, to: from })
    let first = at, last = at
    while (first > from && plain[first - 1]) first--
    while (last < end - 1 && plain[last + 1]) last++
    return { from: first, to: last }
  }

  const isBatch = i => /^\s*(?:go|\/)\s*$/i.test(lines[i]), isClosed = i => /;\s*$/.test(bare[i]), isMarked = once(() => lines.some((_, i) => isClosed(i))), starts = once(statementsIn)
  const over = i => /^\s*(?:go|\/|delimiter\s+;)\s*$/i.test(lines[i]), routines = once(() => ({ begun: lastAbove(i => routine.test(lines[i]), true), parted: lastAbove(over), batched: lines.some((_, i) => over(i)) }))
  const routineEnd = memo(top => {
    // Where nothing parts the batches, the body tells its own end: BEGIN … END, $$ … $$, and for a view the first semicolon.
    const { batched } = routines(), count = (i, words) => bare[i].match(words)?.length ?? 0
    let end = top, blocks = 0, quotes = 0, begun = /\bview\b/i.test(lines[top]), done = false
    for (; end < size && !over(end) && (end === top || !routine.test(lines[end])); end++) {
      if (done && !batched) break
      blocks += count(end, /\b(?:begin|case)\b/gi) - count(end, /\bend\b(?!\s+(?:if|loop|while|repeat)\b)/gi)
      quotes += count(end, /\$\w*\$/g)
      begun ||= quotes > 0 || /\bbegin\b/i.test(bare[end])
      done = begun && blocks <= 0 && quotes % 2 === 0 && isClosed(end)
    }
    return end
  })
  function routineAt(at, add) {
    const top = routines().begun[at], end = top < 0 || routines().parted[at] > top ? -1 : routineEnd(top)
    if (at >= end) return false
    add({ from: top, to: end - 1 })
    // The package around it
    if (!/^\s*(?:create|alter)\b/i.test(lines[top])) for (let i = top - 1; i >= 0 && !over(i); i--) if (/^\s*(?:create|alter)\b/i.test(lines[i])) { add({ from: i, to: i }); break }
    return true
  }
  // A statement of SQL reaches from the end of the one before to its own end. Where nobody writes a semicolon, a blank line parts them.
  // The other rows that an "insert" brings in say nothing about this one, but the variables of a script do.
  const parts = i => isBatch(i) || (isMarked() ? isClosed(i) : starts().has(i)), isValues = i => /^\s*,?\s*\(/.test(lines[i])
  // For every line, where its statement begins and ends
  const reaches = once(() => {
    const from = [], to = []
    for (let i = 0; i < size; i++) from[i] = i && !parts(i - 1) ? from[i - 1] : i
    for (let i = size - 1; i >= 0; i--) to[i] = i < size - 1 && !(isMarked() && isClosed(i)) && !(isMarked() ? isBatch(i + 1) : parts(i + 1)) ? to[i + 1] : i
    return { from, to }
  })
  const rowsBetween = memo(key => { const [from, to] = key.split(' ').map(Number), filled = /^\s*insert\b/i.test(lines[from]); return { filled, rows: Array.from({ length: to - from + 1 }, (_, k) => from + k).filter(i => says(i) && (!filled || !isValues(i))) } })
  function statementOf(at) {
    const to = reaches().to[at]
    let from = reaches().from[at]
    while (from < at && !says(from)) from++
    const { filled, rows } = rowsBetween(`${from} ${to}`)
    return { from, to, rows: filled && isValues(at) ? [...rows, at].sort((a, b) => a - b) : rows }
  }
  function statementAt(at, add) {
    const { from, to, rows } = statementOf(at), names = new Set(lines.slice(from, to + 1).join('\n').match(/@\w+/g))
    for (const i of rows) add({ from: i, to: i })
    // IF … BEGIN holds it, however many statements stand between them. For ELSE … BEGIN the block before it counts as well.
    let ended = 0, wanted = false
    for (let i = from - 1; i >= 0 && !isBatch(i); i--) {
      if ((lines[i].match(/@\w+/g) ?? []).some(name => names.has(name))) add({ from: i, to: i })
      const text = bare[i].trim()
      if (/^end\b/i.test(text)) ended++
      else if (/\bbegin$/i.test(text)) {
        let first = i
        while (first > 0 && i - first < 20 && !/^(?:if|while|else)\b/i.test(plain[first]) && !parts(first - 1) && !/^end\b/i.test(plain[first - 1])) first--
        if (!ended || (wanted && ended === 1)) { add({ from: first, to: i }); wanted = /^else\b/i.test(plain[first]) }
        if (ended) ended--
      }
    }
  }

  // Blocks that begin with the same words, one beside the other: two "ingress {" of one resource, two calls of $.ajax({. What stands in them tells which is which.
  // Of a tag only the first word and of a statement over several lines only the first of them, because the rest may be all that tells them from their neighbours. Two functions of one name below "#if" and "#else" are told apart by those.
  const beginningAt = memo(from => /^<[\w:.-]+(?=[^>]*$)/.exec(plain[from])?.[0] ?? textOf({ from, to: from })), gateOf = memo(i => isCompiled ? gatesAround(i).flat().map(k => plain[k]).join('\n') : ''), isTwinOf = from => i => beginningAt(i) === beginningAt(from) && gateOf(i) === gateOf(from)
  const twinsOf = memo(from => [-1, 1].flatMap(way => { const found = []; for (let i = beside(from, way), n = 0; i >= 0 && n < 50; i = beside(i, way), n++) if (isTwinOf(from)(i)) found.push(i); return found })), hasTwin = memo(from => [-1, 1].some(way => { for (let i = beside(from, way), n = 0; i >= 0 && n < 50; i = beside(i, way), n++) if (isTwinOf(from)(i)) return true; return false }))
  const lastBeside = (from, isIt, goesOn = () => true) => { for (let i = beside(from, -1), n = 0; i >= 0 && n < 20 && goesOn(i); i = beside(i, -1), n++) if (isIt(i)) return i; return -1 }
  // A heading and a caption may have their words on lines of their own.
  const captionEnd = memo(from => {
    const tag = /^<(?:dt|legend|summary|th|caption|figcaption|h[1-6])\b/i.exec(plain[from])?.[0].slice(1)
    for (let i = tagEnd(from, size) + 1; tag && i < size && i < from + 9; i++) { if (plain[i].startsWith('</' + tag)) return i; if (/^<\/?(?!(?:a|b|br|code|em|i|small|span|strong|u)\b)[a-z]/i.test(plain[i])) break }
    return from
  // The label above a button belongs to the field before it.
  }), isCaption = i => caption.test(plain[i]) || captionEnd(i) > i, isButton = i => /^<(?:[\w.-]*button\b|input\b[^<>]*\btype\s*=\s*["'](?:submit|button|reset|image)|%=?\s*\w+\.(?:submit|button)\b)/i.test(plain[i]), isLabel = i => /^<label\b|^<%=?\s*\w+\.label\b|^@Html\.(?:Label|DisplayName)/i.test(plain[i])
  const captionOf = memo(from => lastBeside(from, i => isCaption(i) && !(isLabel(i) && isButton(from)))), captionAt = from => textOf({ from, to: captionEnd(from) })
  // What stands in a block, or in a tag and between its two ends. Its brace may stand on the next line, `to`.
  const blockOfTag = memo(from => { const { start, body, isDirect } = elementOf(from), all = [...rowsOf({ from, to: start }), ...body]; return { body: all, isShort: all.length <= 40, named: once(() => namedIn(body, isDirect)) } })
  const blockOfLines = memo(from => {
    const { body, isShort, named } = entryAt(from)
    // Button(  …  ) {  …  }
    let next = (body.at(-1) ?? from) + 1
    while (next < size && !solid(next)) next++
    return depth[next] === depth[from] && /^[)\]}]+.*[[({]$/.test(bare[next].trim()) && !isBetween(next) && !isTurn(next) && !onward.test(plain[next]) ? { body: [...body, ...entryAt(next).body], isShort, named } : { body, isShort, named }
  })
  const blockAt = (from, to = from + 1) => /^<[\w:.-]/.test(plain[from]) ? blockOfTag(from) : blockOfLines(to > from && to < size && isLone(to) && depth[to] === depth[from] ? to : from)
  // Two methods of one name differ by the mark above them: @GetMapping("/fee")
  const marksOf = from => badges(from).filter(mark => /["'`]/.test(plain[mark.from])).flatMap(rowsOf)
  // A block with its head, and an "if" with all of its branches
  const wholeOf = memo(from => {
    const end = headEnd(from, size), own = blockAt(from, [end, end + 1].find(i => i > from && i < size && /^(?:[[({]+|then|do|begin)$/i.test(plain[i]) && depth[i] === depth[from]) ?? from), all = new Set([...rowsOf({ from, to: end }).filter(says), ...own.body])
    if (fork.test(plain[from])) for (let i = beside(from, 1), n = 0; i >= 0 && n < 20 && onward.test(plain[i]); i = beside(i, 1), n++) for (const row of [i, ...blockAt(i, i + 1).body]) all.add(row)
    return { body: [...all].sort((a, b) => a - b), isShort: all.size <= 40, named: own.named }
  })
  // What may tell a block from one that begins alike: the marks above it, the names in it, the first words of a long part of a page, and at last all of its words. The first of these counts that its neighbours do not have as well.
  const saying = rows => ({ rows, words: rows.map(i => plain[i]).join('\n') }), called = /^\??\.(?:with|set)?(?:name|id|key|code|title|path|url|label)\w*\(\s*["'`]/i
  // Which of the lines that only this block has does not matter, as long as it is the same one next time, and as an edit seldom meets it.
  const rank = memo(i => { let sum = 7; for (const c of plain[i]) sum = (Math.imul(sum, 31) + c.codePointAt(0)) | 0; return Math.imul(sum ^ (sum >>> 15), 0x2c1b3c6d) >>> 0 }), rareIn = (from, body) => { const others = new Set(twinsOf(from).flatMap(i => wholeOf(i).body.map(k => plain[k]))), own = body.filter(i => letters(plain[i]) > 2 && !others.has(plain[i])); return own.length ? [own.reduce((least, i) => rank(i) < rank(least) ? i : least)] : [] }
  const choicesOf = memo(from => { const { body, isShort, named } = wholeOf(from), isLong = !isShort || (/^<[\w:.-]/.test(plain[from]) && body.length > 12); return [marksOf(from), named(), body.filter(i => called.test(plain[i])), isLong ? rareIn(from, body) : [], isShort ? body : beginningOf(body)].filter(rows => rows.length).map(saying) })
  const tellingOf = memo(from => { const own = choicesOf(from); return own.find(({ words }) => twinsOf(from).every(i => !choicesOf(i).some(other => other.words === words))) ?? own.at(-1) ?? saying([]) })
  // A caption in a block names it, as long as its neighbours have other ones.
  const titleOf = memo(from => { const own = wholeOf(from).body.find(isCaption); return own === undefined ? '' : captionAt(own) }), isTitled = memo(from => titleOf(from) !== '' && twinsOf(from).every(i => titleOf(i) !== titleOf(from)))
  // Does no other block of the file begin and speak like this one? Otherwise what stands around it has to tell them apart.
  const alike = once(() => Map.groupBy(all.filter(solid), beginningAt)), numbers = memo(beginning => Map.groupBy(alike().get(beginning) ?? [], i => tellingOf(i).words)), isOnly = from => (numbers(beginningAt(from)).get(tellingOf(from).words)?.length ?? 1) < 2
  const wordsOfEntry = memo(from => { const { body, isShort } = entryAt(from); return saying(isShort ? body : beginningOf(body)) }), entries = once(() => Map.groupBy(all.filter(beginsEntry), i => wordsOfEntry(i).words)), isOnlyEntry = from => entries().get(wordsOfEntry(from).words).length < 2
  // The names of an entry and of all that stands around it
  const pathOf = memo(from => [...chainOf(from).map(textOf).filter(text => !/^-(?:\s|$)/.test(text)), ...entriesOf(from).flatMap(({ named }) => named().map(i => plain[i])), ...(isYaml ? documents()[from].map(i => plain[i]) : [])].join('\n')), paths = once(() => Map.groupBy(all.filter(i => beginsEntry(i) && entryAt(i).named().length), pathOf)), isOnlyPath = from => paths().get(pathOf(from)).length < 2
  // What a line belongs to, by its name: the function, the section or the entry of a list. An entry without a name is known by all of its words.
  // Conditions, loops and the looks of a page name nothing. A call that gets a block does only when it is given a name: it("sends the bill", () => {
  function homeOf(at) {
    let byWords = false
    const told = [], reserve = [], counts = [], say = i => told.push(wordsOf(code()[i])), bareOf = head => rowsOf(head).map(i => bare[i]).join(' ')
    // The line itself may be the name.
    const names = found => { found.filter(i => i !== at).forEach(say); return found.length > 0 }
    const words = (rows, isShort) => { byWords = true; (isShort ? rows : beginningOf(rows)).forEach(say) }
    // What tells a block from a neighbour that begins alike, whether there is one or not
    const either = (isTwin, rows) => { if (isTwin) { byWords = true; counts.push(reserve.length) } if (isTwin || reserve.length < 3) reserve.push(digest(rows.map(i => wordsOf(hiddenCode()[i])).join('\n')).slice(0, 8)) }
    // Only of the nearest entry all words count, and only when no function stands between it and the line.
    // Where another entry says the same, the ones around them tell which is which.
    const inEntries = (list, isNear = () => true) => {
      let isOpen = true
      for (const [n, { from, body, isShort, named }] of list.entries()) {
        // Two entries of one name, as two alerts for two limits, are told apart by what they say.
        if (names(named())) either(isOpen && !isOnlyPath(from), wordsOfEntry(from).rows); else if (n) either(isOpen, wordsOfEntry(from).rows); else if (isNear(from)) words(body, isShort)
        isOpen &&= !(named().length > 0 && isOnlyPath(from)) && !isOnlyEntry(from)
      }
    }
    const nameOfTag = from => {
      const text = textOf({ from, to: tagEnd(from, size) }).slice(0, 2000)
      // <Directory "/srv/shop"> and <match shop.**> are named by what stands behind the word.
      const bare = settings.has(kind) && /^<\w+\s+(?![\w:.-]+\s*=)([^<>]+)>/.exec(text)?.[1].trim()
      return bare || [...text.matchAll(/(?<![\w:.-])([\w:.-]{1,80})\s*=\s*("[^"]*"|'[^']*')/g)].filter(([, name]) => isNaming(name) || isBound(name) || (markup.has(kind) && speaking.has(lastWord(name))) || (/^xslt?$/.test(kind) && /^(?:match|mode)$/.test(name))).map(([part]) => part).join(' ')
    }
    const openIn = text => [...text].reduce((open, c) => open + (c === '(') - (c === ')'), 0)
    // The first line of a block stands for the block. Like any other line in it, it belongs to another one as soon as other things stand in there.
    if (!papers.has(kind) && !statements.has(kind) && begin(at) === at) {
      const own = isBadge(at) ? ownerOf(at) : branches({ from: at }).at(-1)?.from ?? at
      if (wholeOf(own).body.length > 1) either(hasTwin(own), tellingOf(own).rows)
    }
    if (papers.has(kind)) {
      const all = titles(), { least, isSingle, places } = headings()
      let k = all.findLastIndex(title => title.at <= at), rank = Infinity
      if (all[k]?.at === at) rank = all[k--].rank
      // The title of the whole document says nothing about one of its parts.
      for (; k >= 0 && rank > least; k--) if (all[k].rank < rank) { rank = all[k].rank; if (rank > least || !isSingle) told.push(unnumbered(plain[all[k].at])) }
      // A point below another point of a list
      for (let i = at, level = depth[at]; level > 0 && i >= 0 && !(i < at && places.has(i)); i--) if (plain[i] && depth[i] < level) { level = depth[i]; if (/^(?:[-*+・]|\d{1,2}[.)])\s/.test(plain[i])) told.push(plain[i].replace(/^\S+\s+/, '')) }
      // Some people write a heading as a line of bold words.
      const bold = bolds()[at]
      if (bold >= 0 && bold > (all[all.findLastIndex(title => title.at <= at)]?.at ?? -1)) told.push(plain[bold])
      // "Fees:" above the lines that it speaks of, a word above its definition ": …", and the title of <details>
      let lead = at
      while (plain[lead - 1] && !places.has(lead - 1)) lead--
      // The settings at the top of a document are no paragraph.
      if (lead < at && at > (plain[0] === '---' ? plain.indexOf('---', 1) : -1) && depth[lead] <= depth[at] && (/[:：]$/.test(plain[lead]) || /^:\s/.test(plain[lead + 1]))) told.push(plain[lead])
      const fold = folds()[at]
      if (fold >= 0 && !/^<\/details/i.test(plain[fold])) told.push(plain[fold])
    } else if (statements.has(kind)) {
      const isIn = routineAt(at, ({ from }) => told.push(/\b(?:proc(?:edure)?|function|trigger|view|package(?:\s+body)?|event)\s+([^\s(]+)/i.exec(bare[from])?.[1] ?? plain[from])), rows = isIn ? [] : statementOf(at).rows, made = /^\s*create\s+(?:\w+\s+){0,4}?(?:table|index|sequence|schema|type|synonym|role|user|database)\s+(?:if\s+not\s+exists\s+)?([^\s(]+)/i.exec(lines[rows[0]] ?? '')
      if (made) told.push(made[1]); else if (rows.length) words(rows, rows.length <= 40)
    } else if (settings.has(kind)) {
      const heads = chainOf(at)
      let isOpen = true
      for (const head of heads) {
        const text = textOf(head)
        if (!/^<[\w:.-]/.test(text)) { if (!/^-(?:\s|$)/.test(text) && !fork.test(text)) told.push(text.replace(/[\s{[(:]+$/, '')); if (kind === 'conf' && /\{$/.test(text)) names(serversIn(head.from)); continue }
        const name = nameOfTag(head.from), { tag, named, isTwin } = elementOf(head.from)
        if (names(serversIn(head.from))) continue
        // The parts of an <ItemGroup> have nothing to do with each other.
        if (name) told.push(name)
        if (name ? twinsOf(head.from).some(i => nameOfTag(i) === name) : !names(named()) && !/group$/i.test(tag)) either(isOpen && (isTwin() || hasTwin(head.from)), tellingOf(head.from).rows)
        isOpen &&= !isOnly(head.from)
      }
      const top = sectioned.has(kind) ? tops()[at] : -1
      if (top >= 0) {
        const { body, named, outer } = blockOf(top)
        say(top)
        const isListed = /^\s*\[\[/.test(lines[top]), known = named()
        const rows = body.length <= 40 ? body : beginningOf(body)
        if (isListed && names(known)) either(isShared(top), rows); else either(sections().get(plain[top]) > 1, known.length ? known.filter(i => i !== at) : rows)
        // [jobs.mail] below [[jobs]] belongs to the last one of these.
        if (outer >= 0) names(blockOf(outer).named())
      }
      inEntries(entriesOf(at))
      if (/^ya?ml$/.test(kind)) documents()[at].forEach(say)
    } else {
      // What a page is called, and the words beside its fields, say nothing about its program. A caption names what comes behind it, and not the next caption.
      const heads = chainOf(at), isRun = served.has(at) || (pages.has(kind) && heads.some(isRoutine)), nodes = isTagged && !isRun ? [begin(at), ...heads.map(head => head.from)] : []
      const captions = [...nodes.filter(i => !isCaption(i)).map(captionOf).filter(i => i >= 0 && !isTitleOfAll(i)), ...nodes.slice(1).filter(from => /^<label\b/i.test(plain[from])).flatMap(from => entryAt(from).body.filter(i => !/^[<{@]/.test(plain[i])))]
      let isOpen = true
      told.push(...captions.filter(i => i !== at).map(captionAt))
      const literal = literalsOf(heads, begin(at)), holds = head => literal.has(head) || isCall(head) || /[[{(,]\s*\{$/.test(textOf(head)), outer = heads.find(head => !holds(head)), own = []
      for (const head of heads) {
        const text = textOf(head), isTag = /^<[\w:.-]/.test(text), name = isTag ? nameOfTag(head.from) : ''
        if (isTag ? name : /[\p{L}\p{N}]/u.test(text) && !fork.test(text) && !onward.test(text) && !/^(?:return|yield|await|throw|new|using|lock|synchronized|unless)\b/.test(text) && (openIn(bareOf(head)) <= 0 || /["'`]|^[^()=]+=(?![=>])/.test(text))) { told.push(isTag ? name : isStyle ? text : nameIn(text.replace(/[\s{[(:]+$/, ''))); own.push(head) }
        // A row of a table is known by its cells.
        if (/^<tr\b/i.test(text) && head === heads.find(one => /^</.test(plain[one.from]))) { const { body } = elementOf(head.from); words(body, body.length <= 40) }
        // router.route("/fee").get(…) with each step on its own line
        if (text.startsWith('.') && !/["'`]/.test(text)) { let i = beside(head.from, -1); while (i >= 0 && plain[i].startsWith('.') && !/["'`]/.test(plain[i])) i = beside(i, -1); if (plain[i]?.startsWith('.')) told.push(nameIn(plain[i])) }
        // Job(name="weekly", …) over several lines, and register({ name: "weekly", … })
        if (isCall(head) && (!outer || head.from > outer.from)) names(argumentsOf(`${head.from} ${head.to}`))
        // A condition names nothing. But where the same one stands twice, what it leads to tells which is which, also for its "else" and its "catch".
        const isFork = fork.test(text) || onward.test(text), root = isFork ? branches(head).at(-1)?.from ?? head.from : head.from
        if (isStyle || (isFork && !hasTwin(root))) continue
        const isObject = /^(?:await\s+)?[\w$.]+\(\s*\{$/.test(text)
        if (isObject && names(entryAt(head.from).named())) continue
        const { rows } = tellingOf(root)
        either(isOpen && hasTwin(root), captions.length && isTitled(root) ? [] : rows.filter(i => i !== at))
        if (hasTwin(root)) isOpen &&= !isOnly(root)
      }
      if (/^\??\./.test(plain[begin(at)])) names([lastBeside(begin(at), i => step.test(plain[i]), i => /^\??\./.test(plain[i]))].filter(i => i >= 0))
      // A mark above a method belongs to that method: [Authorize("…")]
      const owned = ownerOf(at)
      if (owned >= 0) told.push(nameIn(textOf({ from: owned, to: headEnd(owned, size) }).replace(/[\s{[(:]+$/, '')))
      // A routine of Basic that nobody has indented
      if (/^(?:vb|bas|vbs|cls)$/.test(kind) && !heads.length) { const top = routinesInBasic()[at]; if (top >= 0 && !/^end\b/i.test(plain[top])) told.push(nameIn(plain[top])) }
      // On a page the last heading, in a Dockerfile the stage, and in a batch file the label
      const title = isRun ? -1 : titled()[at]
      if (title >= 0) told.push(kind === 'dockerfile' ? stageOf(plain[title]) : captionAt(title))
      // The brace below "jobs = new List<Job>", below a method or a condition opens that, and no entry.
      const isOpened = from => heads.some(head => head.from < from && from <= head.to && !/[[({]$/.test(bare[head.from].trimEnd()) && (own.includes(head) || !holds(head)))
      if (heads.some(holds)) inEntries(entriesOf(at).filter(({ from }) => !isOpened(from)), from => !outer || from > outer.to)
    }
    return { told, byWords, reserve, counts }
  }
  // Of something long that has no name, only how it begins, and the first name in it
  const beginningOf = memo(rows => { const [first, second] = rows.filter(i => letters(plain[i])); return [...new Set([first, second, rows.find(i => isName(plain[i]))])].filter(i => i !== undefined) })
  // For every line, the last one above it that fits
  const lastAbove = (isIt, isOwn = false) => { const found = []; let last = -1; for (let i = 0; i < size; i++) { if (isOwn && isIt(i)) last = i; found.push(last); if (!isOwn && isIt(i)) last = i } return found }
  const bolds = once(() => lastAbove(i => /^(?:\*\*[^*]+\*\*|__[^_]+__)\s*[:：]?$/.test(plain[i]))), tops = once(() => lastAbove(i => /^\s*\[.+\]/.test(lines[i]), true))
  const folds = once(() => lastAbove(i => /^(?:<details\b[^>]*>\s*)?<summary\b|^<\/details>/i.test(plain[i]))), routinesInBasic = once(() => lastAbove(i => /^(?:(?:public|private|friend|static|shared)\s+)*(?:sub|function|property\s+\w+)\s+\w|^end\s+(?:sub|function|property)\b/i.test(plain[i])))
  // A heading holds up to the next one. The only <h1> is the title of the whole page and says nothing about one of its parts, and neither does a heading in a section that has ended.
  const rankOf = i => served.has(i) ? 0 : Number(/<h([1-6])\b/i.exec(lines[i])?.[1]), isSole = once(() => lines.filter((_, i) => rankOf(i) === 1).length === 1), isTitleOfAll = i => rankOf(i) === 1 && isSole()
  const titled = once(() => {
    if (!pages.has(kind)) { const isIt = i => kind === 'dockerfile' ? /^\s*from\s/i.test(lines[i]) : /^(?:bat|cmd)$/.test(kind) && /^:[A-Za-z]/.test(plain[i]); return lastAbove(isIt).map((title, i) => isIt(i) ? -1 : title) }
    const found = []
    let title = -1
    for (let i = 0; i < size; i++) {
      // The element around the heading has ended, and it held more than the heading.
      if (solid(i) && depth[i] <= depth[above().lower[title]] && isFilled(title)) title = -1
      const own = rankOf(i)
      found.push(own ? -1 : title)
      if (own) title = isTitleOfAll(i) ? -1 : i
    }
    return found
  })
  const isFilled = memo(title => { let count = 0; for (let i = captionEnd(title) + 1; i < size && (!solid(i) || depth[i] >= depth[title]); i++) if (says(i) && !plain[i].startsWith('</')) count++; return count > 0 })
  // "FROM node:20 AS build" begins the stage "build". Another version of the image is no other stage.
  const stageOf = line => /\sas\s+(\S+)/i.exec(line)?.[1] ?? /^from\s+(?:--\S+\s+)*([^\s:@]+(?::\d+\/[^\s:@]+)?)/i.exec(line)?.[1]
  // How often each heading of a section stands in the file
  const sections = once(() => { const found = new Map(); for (const line of plain) if (line[0] === '[') found.set(line, (found.get(line) ?? 0) + 1); return found })
  const blockOf = memo(top => {
    let end = top + 1
    while (end < size && !/^\s*\[.+\]/.test(lines[end])) end++
    const body = Array.from({ length: end - top - 1 }, (_, k) => top + 1 + k).filter(says), list = /^\s*\[([\w"'-]+(?:\.[\w"'-]+)*)\.[\w"'-]+\]/.exec(lines[top])?.[1]
    return { body, named: once(() => namedIn(body, () => true)), outer: list ? lines.findLastIndex((line, i) => i < top && line.trim().startsWith(`[[${list}]]`)) : -1 }
  })
  // Does another section of the same heading have the same names?
  const labelOf = top => [top, ...blockOf(top).named()].map(i => plain[i]).join('\n'), labels = once(() => Map.groupBy(all.filter(i => /^\[\[.+\]/.test(plain[i])), labelOf)), isShared = top => labels().get(labelOf(top)).length > 1
  const argumentsOf = memo(key => { const [from, to] = key.split(' ').map(Number), body = Array.from({ length: Math.max(0, Math.min(closes()[from], size) - to - 1) }, (_, k) => to + 1 + k).filter(says), direct = body.reduce((least, i) => Math.min(least, depth[i]), Infinity); const found = namedIn(body, i => depth[i] === direct); return found.length || !/^(["'`])[^"'`]*\1,?$/.test(plain[body[0]] ?? '') ? found : [body[0]] })
  const serversIn = memo(from => { const found = []; for (let i = from + 1; i < size && (!plain[i] || depth[i] > depth[from]); i++) if (/^(?:server_?name|serveralias|listen)\s/i.test(plain[i]) && above().lower[i] === from) found.push(i); return found })

  // Without semicolons, a blank line parts two statements where the next words begin one. "with … select" and "insert into … select" are one, and so are the parts of a "union".
  function statementsIn() {
    const found = new Set()
    let open = 0, waits = false, joined = false, blank = -1
    for (let i = 0; i < size; i++) {
      if (!plain[i]) blank = i
      if (!bare[i].trim()) continue
      const word = /^\w*/.exec(plain[i])[0].toLowerCase(), isFilled = /\b(?:values|select)\b/i.test(plain[i])
      if (!open && waits && /^(?:select|insert|update|delete|merge|values)$/.test(word)) waits = word === 'insert' && !isFilled
      else if (!open && !joined && /^(?:select|insert|update|delete|merge|create|alter|drop|truncate|exec|execute|declare|set|if|while|begin|with|use|print|grant|return)$/.test(word)) { found.add(blank); waits = word === 'with' || (word === 'insert' && !isFilled) }
      for (const c of bare[i]) if (c === '(') open++; else if (c === ')' && open) open--
      joined = /\b(?:union(?:\s+all)?|except|intersect|minus)\s*$/i.test(bare[i])
      blank = -1
    }
    return found
  }

  // The words of a secret stay hidden, except where two versions are compared in memory.
  // In a text of YAML, "#" is a sign like any other. For the program that gets the text it may be a remark, and nobody here can tell.
  const scalars = once(() => {
    const found = new Set()
    if (/^ya?ml$/.test(kind)) for (let i = 0; i < size; i++) if (!found.has(i) && /(?:^|[:\s-])[|>][+-]?\d?[+-]?$/.test(bare[i].trimEnd())) for (let k = i + 1; k < size && (!plain[k] || depth[k] > depth[i]); k++) if (plain[k]) found.add(k)
    return found
  })
  const isColumns = /^(?:tsv|tab)$/.test(kind), isTuple = (text, open) => /^pyi?$/.test(kind) && /^[)\]}]+,$/.test(text) && open === 0
  const isEnv = isEnvFile(path), hide = rows => mask(isEnv ? hideValues(rows.join('\n')) : rows.join('\n'), { path }).split('\n'), hiddenCode = once(() => hide(code())), hidden = once(() => hide(lines))
  // How deep a line stands is a part of its meaning: by indentation, whatever its width, and by brackets. In a longer text every blank is one of its signs.
  function seal(picked, { raw = false, isWhole = false } = {}) {
    const open = [], rows = [], shown = raw ? code() : hiddenCode()
    let brackets = 0
    for (const i of picked) {
      const isText = inside.has(i) && !silent.has(i), isScalar = scalars().has(i), text = isText || isColumns ? shown[i] : wordsOf(isScalar ? (raw ? lines : hidden())[i] : shown[i]), first = /^[)\]}]+/.exec(bare[i].trim())?.[0].length ?? 0, before = brackets - first
      for (const c of bare[i]) if ('([{'.includes(c)) brackets++; else if (')]}'.includes(c)) brackets--
      // Every line of a longer text belongs to it, also a blank one.
      if (isText) rows.push('" ' + text)
      else if ((counts(text) || isTuple(text, brackets)) && (!silent.has(i) || isScalar) && !(isCompiled && /^#\s*(?:(?:end)?region\b|pragma\s+(?:warning|mark)\b)/.test(plain[i]))) {
        while (open.length && open.at(-1) >= depth[i]) open.pop()
        open.push(depth[i])
        // A makefile tells its commands by the tab in front of them.
        rows.push(`${isMake && lines[i][0] === '\t' ? '>' : ''}${open.length} ${before} ${text}`)
      }
    }
    // A bracket that is left open or closed twice breaks the program, also where it stands alone. Which of them belong to one function, only its grammar tells.
    if (isWhole && isKnown && brackets) rows.push('= ' + brackets)
    return rows.length ? digest(rows.join('\n')).slice(0, 12) : ''
  }

  // Many lines stand in the same function, and it is sealed only once.
  const units = new Map(), unitOf = (rows, options) => {
    let sum = 0
    for (const i of rows) sum = (Math.imul(sum, 31) + i) | 0
    const key = [rows.length, rows[0], rows.at(-1), sum, Boolean(options?.raw)].join()
    if (!units.has(key)) units.set(key, seal(rows, options))
    return units.get(key)
  }
  // Many lines of a file stand under the same ones.
  const seals = new Map(), sealed = text => { if (!seals.has(text)) seals.set(text, text && digest(mask(text, { path })).slice(0, 12)); return seals.get(text) }
  return {
    isAlone: ([from, to]) => [from, to].every(at => [...around(at)].every(i => i >= from && i <= to)),
    unit: (ats, options) => unitOf([...new Set(ats.flatMap(at => [...around(at)]))].sort((a, b) => a - b), options),
    rest: once(() => seal(all, { isWhole: true })), whole: once(() => digest(hidden().join('\n')).slice(0, 12)), isVeiled: once(() => hidden().some((line, i) => line !== lines[i] || (isEnv && line.includes(HIDDEN)))),
    heads(at) {
      if (!papers.has(kind)) return chainOf(at).map(({ from }) => from)
      const found = []
      for (const title of titles().filter(title => title.at <= at).reverse()) if (title.rank < (found.at(-1)?.rank ?? Infinity)) found.push(title)
      return found.map(title => title.at)
    },
    home(at) { const { told, reserve, counts } = homeOf(at); return sealed(told.join('\n')) + (reserve.length ? `/${reserve.join()}${counts.length ? '/' + counts.join() : ''}` : '') },
    // The same, but nothing where only its words tell what a line belongs to
    name: at => { const { told, byWords } = homeOf(at); return byWords ? null : sealed(told.join('\n')) },
    // What a line stands under, in words. In C#, C and a makefile also the "#if" around it.
    under(at) {
      const rows = gatesAround(at).flat().map(i => squeeze(code()[i]))
      for (const head of chainOf(at)) {
        // The first field of an entry stands above the others only because it comes first.
        rows.push(settings.has(kind) && /^-\s+["']?[\w.-]+["']?\s*:\s*\S/.test(plain[head.from]) && !identity.test(plain[head.from]) ? '-' : (papers.has(kind) ? unnumbered(textOf(head)) : textOf(head)).replace(/[\s{[(:]+$/, ''))
        for (const before of branches(head)) rows.push(textOf(before))
        for (const i of stacked(head.from)) rows.push(wordsOf(code()[i]))
      }
      // A mark belongs to the function below it, with its parameters: [Authorize]
      const owned = ownerOf(at)
      if (owned >= 0) rows.push(textOf({ from: owned, to: headEnd(owned, size) }).replace(/[\s{[(:]+$/, ''))
      // The line itself may be the "else".
      for (const before of branches({ from: begin(at) })) rows.push(textOf(before))
      // In settings a condition stands beside what it decides about.
      if (settings.has(kind)) { const [top, end] = reachOf(at); for (const i of switchesOf([begin(at), ...chainOf(at).map(head => head.from)], i => i > top && i < end, i => deciding[isYaml ? 'yaml' : 'other'].test(plain[i]))) rows.push(squeeze(code()[i])); for (const i of gatesOf(at)) rows.push(squeeze(code()[i])) }
      for (let i = at - 1; /^rewritecond\b/i.test(plain[i]); i--) rows.push(squeeze(code()[i]))
      for (const block of holding(at)) rows.push(...block.map(i => squeeze(code()[i])))
      return sealed(rows.join('\n'))
    }
  }
}

// The first and the last line of a range that say something. A bracket alone tells nothing about what stands around it.
const written = (lines, [from, to]) => { const all = Array.from({ length: to - from + 1 }, (_, k) => from - 1 + k), rows = [i => bears(lines[i] ?? ''), i => lines[i]?.trim()].map(isIt => all.filter(isIt)).find(found => found.length) ?? all; return [rows[0], rows.at(-1)] }
export const firstWritten = (lines, range) => written(lines, range)[0] + 1
// The lines that a line stands under, from the nearest to the outermost: a condition, a function, a key, a heading.
export const headsOf = (lines, from, path) => outlineOf(lines, path).heads(from - 1).map(i => i + 1)
export const scopeOf = (lines, from, path) => stamp + outlineOf(lines, path).under(from - 1)
// What a line belongs to, by its name. It stays the same however much is edited in there.
export const homeOf = (lines, from, path) => stamp + outlineOf(lines, path).home(from - 1)
export const nameOf = (lines, from, path) => outlineOf(lines, path).name(from - 1)
// `unit` tells that something changed which this place relies on, `rest` that anything else in the program did, and `whole` that any sign in the file is another one.
export function contextOf(lines, range, path) {
  const file = outlineOf(lines, path)
  return { unit: stamp + file.unit(written(lines, range)), rest: stamp + file.rest(), whole: stamp + file.whole() }
}
// Does nothing around these lines belong to them?
export const isAlone = (lines, range, path) => outlineOf(lines, path).isAlone(written(lines, range))
// The same with every secret in it. Only for two versions of a file that are compared in memory.
export const bareUnit = (lines, range, path) => outlineOf(lines, path).unit(written(lines, range), { raw: true })
export const fileOf = (lines, path) => { const file = outlineOf(lines, path); return { rest: stamp + file.rest(), whole: stamp + file.whole() } }
// Does the file hold values that are hidden? Then nobody can tell from the digests whether one of them changed.
export const isVeiled = (lines, path) => outlineOf(lines, path).isVeiled()
// What stands around a place, in one word, together with the name of its file. As long as nothing there changes, it stays the same.
export const NOWHERE = stamp + 'gone'
export const aroundOf = (path, lines, range) => stamp + digest([path, scopeOf(lines, written(lines, range)[0] + 1, path), contextOf(lines, range, path).unit].join('\n')).slice(0, 12)
