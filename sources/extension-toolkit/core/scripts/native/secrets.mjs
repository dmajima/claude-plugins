// 機密の検査。形の決まった秘密値と、証跡に残してはいけない個人の値を見つける。見つけた値は返さない。
// 規則は生成器の一部なので、版は生成器と同じコミットで固定される。規則を変えたら、全てのプラグインを検査し直す。
import { decode, exists, gitBlobs, gitBytes, isDirectory, listFiles, readBytes } from './files.mjs'

const patterns = [
  ['クラウドの鍵', /\b(?:AKIA|ASIA|ABIA|ACCA)([0-9A-Z]{16})\b/g],
  ['GitHub のトークン', /\b(?:gh[pousr]_|github_pat_)([A-Za-z0-9_]{22,})/g],
  ['GitLab のトークン', /\bgl(?:pat|dt|rt|cbt|ptt|ft|soat)-([A-Za-z0-9_-]{20,})/g],
  ['Slack のトークン', /(?:\bxox[abeoprs]-|\bxapp-\d-|hooks\.slack\.com\/(?:services|workflows)\/)([A-Za-z0-9/-]{10,})/g],
  ['Google の鍵', /\b(?:AIza|GOCSPX-|ya29\.)([0-9A-Za-z_-]{20,})/g],
  ['モデルの API の鍵', /\bsk-((?:[a-z]+-)?[A-Za-z0-9_-]{20,})/g],
  ['パッケージ管理のトークン', /\b(?:npm_|pypi-|dckr_pat_)([A-Za-z0-9_-]{27,})/g],
  ['決済の鍵', /\b(?:[sr]k_live_|whsec_)([A-Za-z0-9+/=]{20,})/g],
  ['ストレージの鍵', /\b(?:AccountKey|SharedAccessKey)=([A-Za-z0-9+/]{40,}={0,2})/g],
  ['秘密鍵', /-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----(?:(?:\\[nr]|[\s"'`,+\\])*([A-Za-z0-9+/=]{16,})|[\s\S]{0,400}?([A-Za-z0-9+/]{40,}))/g],
  ['署名つきトークン', /\beyJ[A-Za-z0-9_-]{10,}\.(eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,})/g]
]
// 値の中身も見る規則。文章や、名前だけの代入に当たらないようにする。
const valued = [
  ['認証のヘッダー', /\b(?:Bearer|Basic)\s+([A-Za-z0-9._~+/-]{20,}=*)/g],
  ['パスワードなどの代入', /(?:password|passwd|passphrase|pwd|secret|(?:api|access|private|account)[_-]?key|(?:access|auth|refresh|bearer)[_-]?token|connection[_-]?string)["'`]?\s*[:=]\s*(?:"([^"\s]{8,200})"|'([^'\s]{8,200})'|`([^`\s]{8,200})`)/gi],
  ['環境変数の代入', /^(?:export\s+)?[A-Z0-9_]*(?:PASSWORD|PASSWD|SECRET|TOKEN|API_?KEY|ACCESS_?KEY)[A-Z0-9_]*=([^\s"'`]{8,200})\s*$/gm]
]
const inUrl = /\b[a-z][a-z0-9+.-]*:\/\/[^\s/:@'"`<>{}$|\\]+:([^\s/@'"`<>{}$|\\]+)@([^\s/:'"`<>?#\\]+)/gi

// 伏せ字（同じ文字の繰り返し）と、置き換える箇所の表記は、値ではない。
const masked = value => new Set(value.replace(/^[a-z]+-/, '')).size <= 2 || /\.{3}|\*{3}|x{6}/i.test(value)
const placeholder = value => masked(value) || /[<>{}$%()]|[^\x21-\x7e]/.test(value)
const mixed = value => [/[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9._/:-]/].filter(kind => kind.test(value)).length > 1
// 例示と試験のために予約された名前（RFC 2606・6761）と、この端末を指すアドレスは、実在の相手にならない。
const reserved = host => /(^|\.)(example|invalid|test|localhost)$|(^|\.)example\.(com|net|org)$|^127\.|^\[?::1\]?$/i.test(host)

const lineOf = (text, index) => { let line = 1; for (let at = text.indexOf('\n'); at !== -1 && at < index; at = text.indexOf('\n', at + 1)) line++; return line }

// 秘密値の形をした文字列。値は返さず、行と種類だけを返す。key は、前からあった値かどうかの照合に使う。
export function findSecrets(text) {
  const found = []
  const add = (rule, match) => found.push({ line: lineOf(text, match.index), rule, key: match[0] })
  const value = match => match.slice(1).find(part => part !== undefined)
  for (const [rule, pattern] of patterns) for (const match of text.matchAll(pattern)) if (!masked(value(match))) add(rule, match)
  for (const [rule, pattern] of valued) for (const match of text.matchAll(pattern)) if (!placeholder(value(match)) && mixed(value(match))) add(rule, match)
  for (const match of text.matchAll(inUrl)) if (!placeholder(match[1]) && !reserved(match[2])) add('URL の中のパスワード', match)
  return found
}

// 証跡（台帳、取り込みの記録、基準）に残さない、個人の値。
const roles = /^(?:users?|username|name|foo|bar|someone|you|me|tester|runner|root|public|default|example|[a-z]|\.+|[^A-Za-z0-9].*)$/i
export function findPersonal(text) {
  const found = []
  for (const match of text.matchAll(/(?:[A-Za-z]:[\\/]+Users[\\/]+|\/home\/|\/Users\/|\/[a-z]\/Users\/)([^\\/\s"'`<>:|?*,)]+)/g)) if (!roles.test(match[1])) found.push({ line: lineOf(text, match.index), rule: '利用者のホームのパス', key: match[0] })
  for (const match of text.matchAll(/\b[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})\b/g)) if (!reserved(match[1]) && !/^(?:git|noreply|no-reply)@/i.test(match[0])) found.push({ line: lineOf(text, match.index), rule: 'メールアドレス', key: match[0] })
  return found
}

export const evidencePath = path => /^(?:docs\/(?:releases|imports|maps)|tests\/baseline)\//.test(path)

const readable = data => { if (data.length > 8 << 20 || data.subarray(0, 8000).includes(0)) return null; try { return decode(data) } catch { return data.toString('latin1') } }

function checkText(path, text, before, report) {
  const known = before === null ? new Set() : new Set([...findSecrets(before), ...findPersonal(before)].map(item => item.key))
  for (const { line, rule, key } of findSecrets(text)) if (!known.has(key)) report.add('SECRET_VALUE', path, `${line} 行目の${rule}`)
  for (const { line, rule, key } of findPersonal(text)) if (!known.has(key)) report.add(evidencePath(path) ? 'PERSONAL_DATA' : 'PERSONAL_LIKELY', path, `${line} 行目の${rule}`)
}

// プラグインの正本・アダプター・記録の全て。配布物は、ここから作られる。
export function checkSecrets(root, places, report) {
  for (const place of places) {
    const files = isDirectory(root, place) ? listFiles(root, place, []).map(({ path }) => `${place}/${path}`) : exists(root, place) ? [place] : []
    for (const path of files) {
      const text = readable(readBytes(root, path))
      if (text !== null) checkText(path, text, null, report)
    }
  }
}

// 基準からの差分。前からある値は数えない。配布物は、正本の側で見る。
export function checkChangedSecrets(root, base, report) {
  const list = (...command) => gitBytes(root, ...command).toString('utf8').split('\0').filter(Boolean)
  const changed = [...new Set([...list('diff', '--name-only', '--relative', '--no-renames', '--no-ext-diff', '--diff-filter=d', '-z', base, '--'), ...list('ls-files', '--others', '--exclude-standard', '-z')])]
    .filter(path => { try { return !path.startsWith('distributions/') && exists(root, path) && !isDirectory(root, path) } catch { return false /* リンク。中身は、指す先で見る */ } })
  const oids = new Map(list('ls-tree', '-r', '-z', base).map(line => /^\d+ blob ([0-9a-f]+)\t([\s\S]+)$/.exec(line)).filter(Boolean).map(([, oid, path]) => [path, oid]))
  const blobs = gitBlobs(root, changed.filter(path => oids.has(path)).map(path => oids.get(path)))
  for (const path of changed) {
    const text = readable(readBytes(root, path))
    if (text !== null) checkText(path, text, oids.has(path) ? readable(blobs.get(oids.get(path))) : null, report)
  }
}
