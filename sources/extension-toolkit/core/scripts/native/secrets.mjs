// 機密の検査。秘密値の形をした文字列と、証跡に残してはいけない個人の値を見つける。見つけた値は、出力に出さない。
// 規則は生成器の一部なので、版は生成器と同じコミットで固定される。規則を変えたら、全てのプラグインを検査し直す。
// 開いたリポジトリの内容に当てるので、どの式も、長さに上限を置いて、入力の長さに比例する時間で終わるようにする。
import { changedPaths, decode, exists, gitBlobs, gitBytes, ignoredFiles, isDirectory, listFiles, readBytes } from './files.mjs'

// 発行元が形を決めている値。かっこの中が、値の部分。
const shaped = [
  ['クラウドの鍵', /\b(?:AKIA|ASIA|ABIA|ACCA)([0-9A-Z]{16})\b/g],
  ['GitHub のトークン', /\b(?:gh[pousr]_|github_pat_)([A-Za-z0-9_]{22,255})/g],
  ['GitLab のトークン', /\bgl(?:pat|dt|rt|cbt|ptt|ft|soat)-([A-Za-z0-9_-]{20,255})/g],
  ['Slack のトークン', /(?:\bxox[abeoprs]-|\bxapp-\d-|hooks\.slack\.com\/(?:services|workflows)\/)([A-Za-z0-9/-]{10,255})/g],
  ['Google の鍵', /\b(?:AIza|GOCSPX-|ya29\.)([0-9A-Za-z_-]{20,255})/g],
  ['モデルの API の鍵', /\bsk-((?:[a-z]{2,12}-)?[A-Za-z0-9_-]{20,255})/g],
  ['パッケージ管理のトークン', /\b(?:npm_(?=[A-Za-z0-9]{36}(?![A-Za-z0-9_]))|pypi-AgE|dckr_[po]at_)([A-Za-z0-9_-]{27,255})/g],
  ['決済の鍵', /\b(?:[sr]k_(?:live|test)_|whsec_)([A-Za-z0-9+/=]{20,255})/g],
  ['ストレージの鍵', /\b(?:AccountKey|SharedAccessKey)=([A-Za-z0-9+/]{40,255}={0,2})/g],
  ['秘密鍵', /-----BEGIN (?:[A-Z0-9]{1,12} ){0,3}PRIVATE KEY(?: BLOCK)?-----(?:(?:\\[nr]|[\s"'`,+\\]){0,40}([A-Za-z0-9+/=]{16,})|[\s\S]{0,400}?([A-Za-z0-9+/]{40,}))/g],
  ['署名つきトークン', /\beyJ[A-Za-z0-9_-]{10,2000}\.(eyJ[A-Za-z0-9_-]{10,8000}\.[A-Za-z0-9_-]{10,2000})/g]
]

// 置く場所の名前から分かる値。形が決まっていないので、値の中身も見る。
const secretName = '(?:password|passwd|passphrase|pwd|secret)'
const keyName = '(?:(?:api|access|private|account|secret|signing|encryption)[_-]?key|token|credentials?|connection[_-]?string)'
const quoted = '["\'`]?\\s{0,20}[:=]\\s{0,20}(?:"([^"\\s]{8,400})"|\'([^\'\\s]{8,400})\'|`([^`\\s]{8,400})`)'
// 行の全体が 1 つの代入である場合。値の後ろの注釈（空白に続く # か //）は認める。
const bare = (name, least) => new RegExp(`^[ \\t]{0,40}(?:export[ \\t]{1,4}|set[ \\t]{1,4}|-[ \\t]{1,4})?[\\w.-]{0,80}${name}[ \\t]{0,20}[:=][ \\t]{0,20}([^\\s"'\`,;<>{}()\\[\\]|\\\\]{${least},400})(?:[ \\t]{1,40}(?:#|//)[^\\n]{0,400})?[ \\t]*\\r?$`, 'gim')
// / で区切ったパスは、値とみなさない。無作為な値は、大小文字と数字が細かく入れ替わる。
const scrambled = text => (text.match(/[a-z](?=[A-Z0-9])|[A-Z](?=[0-9])|[0-9](?=[A-Za-z])/g) ?? []).length
const isPath = value => value.includes('/') && value.split('/').every(part => scrambled(part) < 4)
// Basic の値は、「利用者名:パスワード」を Base64 にしたもの。鍵を利用者名に置いてパスワードを空にする形と、ASCII でない文字もある。
const isPair = value => {
  const data = Buffer.from(value, 'base64')
  const text = data.toString('utf8')
  const plain = text.includes('\ufffd') ? data.toString('latin1') : text
  return plain.includes(':') && !/[\x00-\x1f\x7f-\x9f]/.test(plain)
}
// [種類, 式, 値の最小の長さ, 値だけに当てる条件]
const placed = [
  ['認証のヘッダー', /\bBearer\s{1,4}([A-Za-z0-9._~+/-]{20,2000}=*)/g, 20, value => !isPath(value)],
  ['認証のヘッダー', /\bBasic\s{1,4}([A-Za-z0-9+/]{16,2000}={0,2})/g, 0, isPair], // 長さは式で見る。数字を含まない値もある
  ['接続文字列のパスワード', /\b(?:server|data source|host|user id|uid|user|database|initial catalog)\s{0,3}=[^;"'\n]{1,200};[^"'\n]{0,300}?\b(?:password|pwd)\s{0,3}=\s{0,3}([^;"'\s]{6,200})/gi, 6],
  ['パスワードなどの代入', new RegExp(secretName + quoted, 'gi'), 8],
  ['鍵やトークンの代入', new RegExp(keyName + quoted, 'gi'), 16],
  ['引用符の無いパスワードの代入', bare(secretName, 10), 10],
  ['引用符の無い代入', bare(keyName, 16), 16],
  ['URL の問い合わせの鍵', /[?&](?:api[_-]?key|(?:access|auth|refresh|id)[_-]?token|token|key|secret|password|sig|signature)=([A-Za-z0-9%._~+/-]{16,400})/gi, 16]
]
const inUrl = /\b[a-z][a-z0-9+.-]{0,20}:\/\/[^\s/:@'"`<>{}|\\]{0,100}:([^\s/@'"`<>{}|\\]{1,400})@([^\s/:'"`<>?#\\]{1,253})/gi

// 伏せ字（同じ文字の繰り返しか、途中を省いたもの）と、置き換える箇所の表記は、値ではない。
const masked = value => new Set(value.replace(/^[a-z]{1,12}-/, '')).size <= 2 || /\.{3}|\*{3}|x{6}/i.test(value)
const placeholder = value => masked(value) || /<[^>]*>|\$\{|\{\{|\$\(|^\$\w+$|^%\w+%$|[^\x21-\x7e]/.test(value)
// ふつうの語、コードの中の名前（process.env.TOKEN など）、パスのようなものは、値とみなさない。
const reference = value => /^[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)+$/.test(value) && !value.split('.').some(part => part.length >= 16 && /\d[A-Za-z]+\d/.test(part))
const mixed = value => [/[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9._/:-]/].filter(kind => kind.test(value)).length > 1
// 例示と試験のために予約された名前（RFC 2606・6761）と、この端末を指すアドレスは、実在の相手にならない。
const reserved = host => /(^|\.)(example|invalid|test|localhost)$|(^|\.)example\.(com|net|org)$|^127\.|^\[?::1\]?$/i.test(host)

// 1 つのファイルで数える上限。超えたら、残りを確かめていないことを知らせる。
const findingLimit = 1000
const lineOf = (text, index) => { let line = 1; for (let at = text.indexOf('\n'); at !== -1 && at < index; at = text.indexOf('\n', at + 1)) line++; return line }
// 秘密鍵は、先頭の行がどの鍵でも同じになり得る。終わりの行までを、1 つの値とする。
function whole(text, match) {
  if (!match[0].startsWith('-----BEGIN')) return match[0]
  const end = text.indexOf('-----END', match.index)
  return text.slice(match.index, end < 0 || end - match.index > 16000 ? match.index + match[0].length : end)
}

// 秘密値の形をした文字列。{ line, rule, key }。key は照合と伏せ字のためのもので、出力に出さない。
// binary なら、形の決まった値だけを見る。
export function findSecrets(text, { binary = false } = {}) {
  const found = []
  const add = (rule, match) => found.push({ get line() { return lineOf(text, match.index) }, rule, key: whole(text, match) })
  const value = match => match.slice(1).find(part => part !== undefined)
  const scan = (rule, pattern, accept) => { for (const match of text.matchAll(pattern)) { if (found.length >= findingLimit) return; if (accept(match)) add(rule, match) } }
  for (const [rule, pattern] of shaped) scan(rule, pattern, match => !masked(value(match)))
  if (binary) return found
  for (const [rule, pattern, least, accept] of placed) {
    scan(rule, pattern, match => { const text = value(match); return text.length >= least && (!accept || accept(text)) && !placeholder(text) && !reference(text) && mixed(text) && (least < 16 || /\d/.test(text)) })
  }
  scan('URL の中のパスワード', inUrl, match => !placeholder(match[1]) && !reserved(match[2]))
  return found
}

// 画面と JSON に出す文から、秘密値を伏せる。ほかの指摘の説明に、値が写ることがある。
export function redact(text) {
  let rest = String(text)
  for (const { key } of findSecrets(rest)) rest = rest.replaceAll(key, '***')
  return rest
}

// 証跡（台帳、取り込みの記録、基準）に残さない、個人の値。人の名前でない語と、置き換える箇所の表記は除く。
const roles = /^(?:users?|username|name|foo|bar|someone|you|me|tester|runner|root|public|default|example|利用者(?:名)?|ユーザー?(?:名)?|名前|test|[a-z]|[.$%{*~[(].*)$/i
const homes = /(?:\b[A-Za-z]:[\\/]{1,4}users[\\/]{1,4}|\/home\/|\/users\/)([^\\/\s"'`<>:|?*,)]{1,100})/gi
const mails = /\b[A-Za-z0-9._%+-]{1,64}@((?:[A-Za-z0-9-]{1,63}\.){1,8}[A-Za-z]{2,24})\b/g
export function findPersonal(text) {
  const found = []
  for (const match of text.matchAll(homes)) if (found.length < findingLimit && !roles.test(match[1])) found.push({ get line() { return lineOf(text, match.index) }, rule: '利用者のホームのパス', key: match[0] })
  for (const match of text.matchAll(mails)) if (found.length < findingLimit && !reserved(match[1]) && !/^(?:git|noreply|no-reply)@/i.test(match[0])) found.push({ get line() { return lineOf(text, match.index) }, rule: 'メールアドレス', key: match[0] })
  return found
}

const evidencePath = path => /^(?:docs\/(?:releases|imports|maps)|tests\/baseline)\//.test(path)

// { text, binary }。文字として読めないものは、1 バイトを 1 文字として読む。大きすぎれば null。
function readable(data) {
  if (data.length > 64 << 20) return null
  if (data[0] === 0xff && data[1] === 0xfe) return { text: data.toString('utf16le') }
  if (data[0] === 0xfe && data[1] === 0xff) return { text: Buffer.from(data.subarray(0, data.length & ~1)).swap16().toString('utf16le') }
  if (data.subarray(0, 8000).includes(0)) return { text: data.toString('latin1'), binary: true }
  try { return { text: decode(data) } } catch { return { text: data.toString('latin1') } }
}

function checkData(path, data, before, report) {
  const now = readable(data)
  if (!now) return report.add('SECRET_UNCHECKED', path)
  const then = before && readable(before)
  const known = new Set(then ? [...findSecrets(then.text, then), ...findPersonal(then.text)].map(item => item.key) : [])
  const secrets = findSecrets(now.text, now), personal = now.binary ? [] : findPersonal(now.text)
  for (const item of secrets) if (!known.has(item.key)) report.add('SECRET_VALUE', path, `${item.line} 行目の${item.rule}`)
  for (const item of personal) if (!known.has(item.key)) report.add(evidencePath(path) ? 'PERSONAL_DATA' : 'PERSONAL_LIKELY', path, `${item.line} 行目の${item.rule}`)
  if (secrets.length >= findingLimit || personal.length >= findingLimit) report.add('SECRET_UNCHECKED', path, `${findingLimit} 件で数えるのを止めた`)
}

// プラグインの正本・アダプター・共有の正本・記録の全て。配布物は、ここから作られる。Git が無視するファイルは、公開されないので見ない。
export function checkSecrets(root, places, report) {
  const ignored = ignoredFiles(root, places)
  for (const place of places) {
    const files = isDirectory(root, place) ? listFiles(root, place, []).map(({ path }) => `${place}/${path}`) : exists(root, place) ? [place] : []
    for (const path of files) if (!ignored.has(path)) checkData(path, readBytes(root, path), null, report)
  }
}

// 基準からの差分。同じファイルに前からある値は数えない。配布物は、正本の側で見る。
export function checkChangedSecrets(root, base, report) {
  const list = (...command) => gitBytes(root, ...command).toString('utf8').split('\0').filter(Boolean)
  const changed = [...new Set([...changedPaths(root, base, ['--diff-filter=d']), ...list('ls-files', '--others', '--exclude-standard', '-z')])]
    .filter(path => { try { return !path.startsWith('distributions/') && exists(root, path) && !isDirectory(root, path) } catch { return false /* リンク。中身は、指す先で見る */ } })
  const oids = new Map(list('ls-tree', '-r', '-z', base).map(line => /^\d+ blob ([0-9a-f]+)\t([\s\S]+)$/.exec(line)).filter(Boolean).map(([, oid, path]) => [path, oid]))
  const blobs = gitBlobs(root, changed.filter(path => oids.has(path)).map(path => oids.get(path)))
  for (const path of changed) checkData(path, readBytes(root, path), oids.has(path) ? blobs.get(oids.get(path)) : null, report)
}
