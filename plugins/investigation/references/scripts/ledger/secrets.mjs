// Which names speak of a secret, and which values look like one. Unknown shapes remain, so nobody may claim that a text is clean.

const set = words => new Set(words.split(' '))
export const keyword = /pass|pwd|pw(?![a-z])|(?<![\w/])p\/w(?![\w/])|secret|token|key|cred|auth|sess|cookie|\bsid\b|salt(?![a-z])|共有鍵|psk(?![a-z])|パス(?:[ \u3000]?ワ[ー－―‐-]ド|\s?[:：=＝])|パスフレーズ|パスコード|暗証番号|合言葉|ＰＷ|トークン|キー|シークレット|秘密鍵|ﾊﾟｽ|ﾄｰｸﾝ|ｷｰ|[Ｐｐ][ＡａＷｗ]/i
// Full-width letters and half-width kana write the same names: ＰＷ, ﾊﾟｽﾜｰﾄﾞ, （ and ：
export const plainly = text => /[^\x00-\x7f]/.test(text) ? text.normalize('NFKC') : text
// Words at the end of a name that only say which one it is: DB_PASSWORD_PROD, tokenValue, password2.
const which = /^(?:values?|val|base|hash(?:ed)?|salt|plain|raw|prod(?:uction)?|dev(?:elopment)?|stg|staging|test|old|new|current|primary|secondary|default|admin|root|guest|readonly|rw|ro|backup|replica|master|slave|smtp|mail|ftp|ssh|db|string|digest|confirm|confirmation|\d+)$/
const openers = set('api access account private secret client master app auth sign signing signature encrypt encryption decrypt decryption crypt cipher aes des rsa validation shared hmac jwt subscription storage license service deploy webhook')
const strict = set('secret private master signing encryption decryption validation')
// resetPassword and invalidToken speak about a password or a token. existingSecret names the place of one.
const about = set('reset forgot forgotten lost recover show hide toggle change update confirm confirmation repeat retype verify check validate valid validation error errors message msg label title hint help invalid wrong incorrect bad expired missing required min max enter input no has is existing pull image tls use')

// Written together with what it opens: dbpass, sshpass, bindpw, zippass. "bypass" and "compass" open nothing, "renderpass" and "firstpass" are rounds, "askpass" and "getpass" ask for one, and "proxypass" hands a request on.
const rounds = 'mini|ask|get|set|read|show|input|prompt|gen|make|check|verify|enter|send|use|need|by|com|en(?:com)?|tres|sur|over|under|through|sub|pre|post|re|multi|single|one|two|three|first|second|third|last|next|final|each|every|all|no|low|high|band|render|shader|shadow|depth|colou?r|main|blur|blit|light|lighting|geometry|proxy|fastcgi|uwsgi|scgi|grpc|memcached|tests|should|must|can|will|did|does|is|has|not|do|to|and|or|if'
const joined = new RegExp(`^(?!(?:${rounds})pass$)(?:[a-z]{2,20}|p12)(?:pass|pw)$`), isRound = /^(?:render|shader|shadow|depth|colou?r|blur|blit|light|lighting|geometry|pre|post|multi|single|first|final|next|low|high|band)$/
// What a note in brackets may tell about a password. "90 日" is only how long it lasts.
export const aspect = /(?:日付|日時|(?<!\d\s?)日|期限|場所|保管先|方式|形式|種類|型|桁数|文字数|長さ|(?:変更|更新|登録|設定|作成|担当)者|有無|条件|要件|規則|ルール|ポリシー|備考|説明|用途|状態|頻度|回数|名前|名|発行元|ヘッダー|コード|最終更新)$|\b(?:names?|issuer|stored(?: in)?|header|column|date|time|type|format|length|policy|rules?|hint|owner|location|expir\w*|(?:last|when) (?:updated|changed)|(?:updated|changed|issued) (?:at|on|by|in)|count|status|hash(?:ed)?|algorithm)$/i
// 0: an ordinary name. 1: only a generated value is taken for a secret. 2: a token or a key. 3: a password, which may be any word.
export function secrecy(given) {
  if (!keyword.test(given)) return 0
  let name = plainly(given).replace(/[\s:*※]+$/, '')
  // Which one it is may stand in brackets: パスワード（初期）, Password (staging). What is told about it is another thing: パスワード（変更日）
  const [inBrackets, inside] = /(?<=[^\W_]|[^\x00-\x7f])\s*\(([^()]{1,40})\)$/.exec(name) ?? ['', '']
  if (inBrackets) return Math.min(secrecy(name.slice(0, -inBrackets.length)), aspect.test(inside) ? 1 : 3)
  // "PASS: test_login" is the line of a test run, and PWD is the folder a shell stands in.
  if (name === 'PASS') return 1
  if (/public[_-]?key(?:[_-]?token)?$/i.test(name)) return 0
  // The settings of WordPress, and the key that both ends of a tunnel know
  if (/(?:^|[^a-z])psk$|pre-?shared[_\s-]?key$/i.test(name) || /[a-z\d]Psk$/.test(name)) return 3
  if (/(?:^|_)(?:auth|logged_in|nonce)_key$|(?<!ba)salt$/i.test(name) && !/pass|pwd|pw/i.test(name)) return 2
  if (/^\$?(?:OLD)?PWD$/.test(name)) return 0
  name = name.replace(/[\s_-]?(?:\d{1,3}|旧|新|初期|仮|本番|検証|開発|テスト|管理者?|確認用?|共通|共用)$/, '')
  if (/[^\x00-\x7f]/.test(name)) {
    if (/(?:パスワード|パスフレーズ|パスコード|暗証番号|合言葉|シークレット(?:キー)?|秘密鍵|共有鍵)$/.test(name)) return 3
    if (/トークン$|(?:API|アクセス|秘密|共有|署名|マスター|認証|ライセンス|暗号化?)\s?キー$/i.test(name)) return 2
    // 初期PW, 管理者 Password. A test has a result as well: 「判定 pass」
    const tail = /[!-~][ -~]*$/.exec(name)?.[0] ?? ''
    return !/^pass$/i.test(tail) ? tail === 'PWD' ? 3 : secrecy(tail) : /(?:ログイン|管理者?|ユーザー?|初期|認証|仮|旧|新|現|共通)\s?pass$/i.test(name) ? 3 : 1
  }
  const words = name.replace(/([a-z0-9])([A-Z])/g, '$1 $2').replace(/([A-Z])([A-Z][a-z])/g, '$1 $2').toLowerCase().replace(/(?<![a-z])pass[^a-z0-9]+(?=(?:words?|phrases?|wd|codes?)(?![a-z]))/g, 'pass').split(/[^a-z0-9]+/).filter(Boolean)
  while (words.length > 1 && which.test(words.at(-1))) words.pop()
  const last = words.at(-1).replace(/\d+$/, ''), before = words.at(-2), distant = words.slice(0, -1).some(word => about.has(word)) || (last === 'secret' && before === 'password')
  // By chance a generated value ends like such a name: Jh26DWJhd6p3Pw. The pass of a renderer, of a compiler and of a filter holds a word or a number, and nothing generated.
  if (/^(?:pass|pw)$/.test(last) && /\d[A-Za-z]+\d/.test(name)) return 0
  if (last === 'pass' && isRound.test(before)) return 1
  if (/(?:password|passwd|passphrase|passcode|pwd|secret|secretkey|privatekey)$|^(?:pass|pw|requirepass|masterauth)$/.test(last) || joined.test(last) || (last === 'key' && (strict.has(before) || words.includes('secret')))) return distant ? 1 : 3
  if (/(?:tokens?|apikey|accesskey|accountkey|credentials?)$/.test(last) || (last === 'key' && openers.has(before))) return distant ? 1 : 2
  return /(?:sessid|sessionid|aspxauth)$|^(?:auth|cookie|sid)$/.test(last) || (last === 'id' && before === 'session') || (last === 'session' && before) ? 1 : 0
}

// Names of algorithms, of character sets and of their sorting
const technical = 'password_(?:bcrypt|argon2id?|default)|oauth\\d?|md5|sha-?\\d+|bcrypt(?:\\(\\d+\\))?|scrypt|argon2\\w*|pbkdf2|base64(?:url)?|hex|binary|utf-?(?:8|16|32)(?:mb[34])?(?:[-_]?\\w+)?|(?:id_)?(?:ed|x|curve)25519|ed448|secp\\d{3}[kr]1|rsa-?(?:512|1024|2048|3072|4096)|aes-?(?:128|192|256)(?:-[a-z]{3})?|(?:ecdsa|hs|rs|es|ps)-?(?:256|384|512)k?|aes(?:-?(?:ccm|gcm|cbc|ccmp))?|tkip|ccmp|gcmp|wep|3?des|rc4|chacha20(?:-poly1305)?|latin-?1|(?:us-?)?ascii|iso-8859-\\d+|windows-\\d+|cp\\d+|shift[_-]?jis|euc-jp'
// What stands where a value could stand: nothing, a variable, a type, a rule, or the place where the value is kept.
const placeholder = new RegExp('^(?:' + [String.raw`[^A-Za-z0-9]*|\S*\*{3}\S*|\.{3}.*|(?:%[sdx@])+|x{3,}|<[^>]*>|\{\{?[^{}]*\}?\}`, String.raw`\$\{?[\w.:-]+\}?|\$[({].*|%\w+%|%\(\w+\)s|\{\d+\}|!(?:ref|sub|getatt|importvalue|join|select|split|findinmap|if|equals|and|or|not|base64|cidr|condition|transform|getazs|length|tojsonstring|vault|reference|include\w*|secret|env(?:_var)?|file|unsafe|binary|str|int|bool|float|null|input)\b.*|ENC\(.*|#\{[^}]*\}#?|__[A-Z][A-Z0-9_]*__`,
  // A call, what a program has hidden already: [FILTERED], (hidden), and how Kubernetes describes a secret: "<set to the key …"
  String.raw`[\w.$:>-]+\(\)|<set`,
  String.raw`[[(<]\s?(?:[a-z _-]{0,20}(?:filtered|redacted|hidden|masked|removed|omitted|secret|password|token|key|value|here|your|empty|none|unset|encrypted|sensitive|protected|private|credentials?)[a-z _-]{0,20})\s?[\])>]`,
  // The version of a package, a name defined elsewhere, and an alias of YAML
  String.raw`[~^<>=]{0,2}\s?v?\d+(?:\.(?:\d+|x|\*)){1,3}(?:[-+](?:alpha|beta|rc|pre|next|canary|dev|snapshot)?[.-]?\d{0,8}(?:\.\d{1,8})*)?|(?:var|local|data|module|each|self|[a-z]+_[a-z_]+|process\.env|import\.meta\.env|os\.environ|env|secrets|config|settings)(?:\.[a-z_][\w-]*|\[[^\]]*\])+|\*[a-z][a-z_-]*|(?:~|\.{1,2})[\\/]\S*`,
  '\\{\\w*|(?:your|paste|insert|enter|replace)[-_ ][\\w-]*|[\\w-]+[-_]here|get|post|put|patch|delete|null|not null|nil|none|true|false|undefined|yes|no|on|off|empty|unset|required|optional|include|omit|same-origin|basic|bearer|digest|wrong|incorrect|correct|invalid|valid|expired|missing|hidden|masked|redacted|filtered|changed|unchanged|encrypted|hash(?:ed)?|inherit|read|write|todo|tbd|change[-_ ]?(?:me|it)|jwt|uuid(?:v\\d)?|ulid|guid|plain(?:text)?|' + technical + '|1password|keepassx?c?|lastpass|bitwarden|dashlane', String.raw`strings?|text|numbers?|integer|int|boolean|bool|object|array|date|uuid|bytes|blob|(?:n?var|n)?char(?:\(\d+\))?`,
  String.raw`(?:(?:required|nullable|sometimes|string|confirmed|bail|filled|current_password|(?:min|max|size|between|regex|same|different|unique|exists)(?::[^|]*)?)(?:\||$))+`,
  String.raw`(?:vault|env|file|op|ssm|secrets?|secretsmanager|keyvault|sops|arn):\S+|/(?:run|var|etc|mnt|opt|home|usr)/\S*`].join('|') + ')$', 'i')
// What an English list says in the place of a password: "not set", "ask platform", "see 1Password", "in Vault". In a file of settings the same words may begin a passphrase.
export const isSaidInstead = value => /^(?:(?:not (?:set|used|applicable|available|required|needed|configured|yet|known)|same as|as above|ask|see|contact|refer to|stored|kept|saved|sent|shared|managed|rotated|in (?:the|vault|1password|keepass\w*|lastpass|bitwarden|aws|azure|gcp|confluence|notion|secrets?)|on request|by (?:mail|e-?mail|phone)|via|to be|no password)(?: .*)?|key|cert(?:ificate)?|(?:ssh|public|private)[- ]?key|key ?pair|sso|ldap|oidc|saml|iam)$/i.test(value)
const amount = /^(?:\d{1,3}|\d{1,6}\s?(?:ms|s|m|h|d|w|min|sec|hours?|days?|\/\s?\w+)|\d{1,3}\s?-\s?\d{1,3})$/i
// Versions, dates, sizes, error codes, addresses of pages, names of columns, paths with a variable and patterns are written by people as well.
const ordinary = new RegExp(/\$\{?[A-Za-z_]|\{\w*\}|%\w+%|%[sd]|A-Z|a-z|0-9|\bid_ed25519\b|^(?:v?\d+(?:\.\d+)+\S*|\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}\S*|\d+[a-z]{1,4}|https?:\S+|0x[0-9a-f]{1,8}|#[0-9a-f]{3,8}|b64(?:enc|dec)|sha\d{1,3}(?:sum)?)$/.source + `|^(?:${technical})$`, 'i')
const code = /^(?:[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+|[A-Z]{1,8}(?:[-_]?\d{1,8}){1,4})$/
const isOrdinary = value => ordinary.test(value) || code.test(value)

// Words rather than a generated value: hardly any change between capitals, small letters and digits.
export function isWords(value, digits = 0) {
  const parts = value.split(/[^A-Za-z0-9]+/).filter(Boolean)
  // One name may carry a number, such as p11-kit or s3-bucket-v2. When every part does, it is a key.
  return parts.length > 0 && parts.filter(part => /[A-Za-z]\d|\d[A-Za-z]/.test(part)).length < 3 && parts.every(part => {
    if (/^\d{1,5}[a-z]{0,2}$/i.test(part)) return Boolean(digits)
    // TokenV2
    part = part.replace(/(?<=[a-z]{3})V\d{1,2}$/, '')
    if (!/^[A-Za-z]+(?:\d{1,3}[A-Za-z]*)?$/.test(part) || (!digits && /\d/.test(part))) return false
    if ((/^[A-Za-z]+\d{1,3}$/.test(part) && part.length <= 5) || /^[A-Z]{2,6}s$/.test(part)) return true
    // s3Bucket is a name, s3cret is not.
    if (/^[A-Za-z]{1,2}\d{1,2}[a-z]{3,}/.test(part)) return false
    const humps = part.match(/[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+/g)
    if (part.length <= 2) return /^(?:[A-Z]?[a-z]+|[A-Z]+)$/.test(part)
    // A word has vowels, unless it is an abbreviation. Words written together have many of them.
    return part.length / humps.length >= 2.5 && humps.every(hump => { const vowels = hump.replace(/[^aeiouy]/gi, '').length; return hump.length < 6 || (hump.length <= 15 ? vowels > 0 || /^[A-Z]{1,8}$/.test(hump) : vowels / hump.length >= 0.35) })
  })
}
// The folders of a path are words. A generated value may hold "/" as well, and mixes capitals, small letters and digits.
export const isSpelled = value => isWords(value, 1) && ![/[a-z]/, /[A-Z]/, /\d/].every(kind => kind.test(value))
// Nobody writes this by hand: letters and digits mixed, or a long run without the shape of words.
export const looksMade = value => value.length >= 6 && /^[!-~]+$/.test(value) && /[A-Za-z]/.test(value) && (isNoise(value) || (!isOrdinary(value) && !isWords(value, 1) && (/\d/.test(value) || value.length >= 12)))
// A long value may hold "$a" or "{b" by chance. No pattern and no address has that many different signs without a class such as A-Z or \d, and in a program words stand between them.
const isNoise = value => value.length >= 20 && !/A-Z|a-z|0-9|\\[dws]|\(\?|:\/\/|[{]{2}|\$\{|[A-Za-z]{6}/.test(value) && [/[a-z]/, /[A-Z]/, /\d/].every(kind => kind.test(value)) && new Set(value.match(/[^A-Za-z0-9]/g)).size >= 5
// In a log the brackets may stand around the value itself: password=[…]. Elsewhere they hold a name: tokens = [first]
const bracketed = /^[[(<]\s?[a-z][a-z _-]{2,30}\s?[\])>]$/i
const caption = /^[A-Z][A-Za-z']*(?:[ ,]+[\w'()+]+){2,}[.!?:]*$/, label = /^(?:(?:current|new|old|your|the|forgot|reset|show|enter)[ _-]?)*(?:passwords?|passwd|pwd|secrets?|credentials?|passphrase|pass|pw)\s?[?:]?$/i

// users.password_hash, X-Api-Key and password.txt tell where the secret lies.
export const isWhere = value => /^X-[A-Z][\w-]+$|^(?:[\w-]+|[\w.\\/-]*[\\/][\w.-]+)\.(?:txt|md|ya?ml|json|env|ini|conf|cfg|properties|xml|toml|xlsx?|docx?|csv|pdf|pem|key|crt|cer|pfx|p12|jks|kdbx|php|cs|java|[cm]?[jt]sx?|py|rb|go|sh|ps1)$/i.test(value) || (/^[a-z]\w*\.[a-z]\w*[a-z]$/.test(value) && secrecy(value.split('.')[1]) === 3)

// A call: unquote(password), random.choice(API_KEYS), self._get_auth(url). Its name begins with what it does, or belongs to something else, and what it is given looks like a name. "himawari(old)" and "shop.2026(dev)" are values with a note behind them.
const calling = /^(?:[A-Za-z_$][\w$]*(?:\.|->|::))*(?<verb>_{0,2}(?:unquote|quote|decrypt|encrypt|decode|encode|hash|hide|mask|parse|split|get|fetch|read|load|find|resolve|require|prompt|input|ask|gen|generate|create|make|build|choice|choose|escape|update|set|check|verify|validate|test|str|bytes|String|Boolean|atob|btoa)(?=\(|[_A-Z]|pass|pw|user|auth|cred|key|token|secret|env))?[A-Za-z_$]*\((?<given>[^()]*)\);?$/, given = /["'`_.[\],$]|[a-z][A-Z]|^[A-Z]{3,}$|^(?:pass\w*|pwd?|secret|token|userinfo|req|request|payload|url|path|host|[a-z])$/
const isCalled = value => {
  const { groups } = calling.exec(value) ?? {}; if (!groups) return false
  const isMember = /^[^(]*(?:\.|->|::)/.test(value)
  // os.urandom(16) is a call, and "test(2026)" a password.
  if (/^\s*\d+\s*$/.test(groups.given)) return isMember && !/^\s*(?:19|20)\d\d\s*$/.test(groups.given)
  return Boolean(groups.verb) || (isMember && given.test(groups.given))
}

// `loose`: the text holds names and captions as often as values, as in "code" and in translated "captions". In a "log" a password is a password, but a token may be "expired". "data" is JSON: values throughout, with a sentence here and there.
export function isSecret(level, text, loose) {
  if (level === 9) return true
  const value = text.replace(/(?:\\[nrt])+$/, '')
  // An address without a user in it is a place, unless one of its parts is a key.
  // The number of a commit in it, and words with a number between them, are none.
  if (/^https?:\/\/[^\s@]*$/i.test(value)) return level > 0 && value.replace(/(?<=\/(?:blob|tree|raw|commits?|blame)\/)[0-9a-f]{7,64}(?=[/?#]|$)/gi, '').split(/[/?&=#]/).slice(3).some(part => part.length >= 16 && looksMade(part) && !part.split(/[-_.]+/).every(word => /^\d*$/.test(word) || isWords(word)))
  // A setting may be as short as it likes. Elsewhere two letters are a name, a size or a mark.
  if (!level || (value.length < 4 && loose && !(level === 3 && ['log', 'data'].includes(loose))) || placeholder.test(value) || isCalled(value) || (loose !== 'log' && bracketed.test(value)) || /[^\x00-\x7f]/.test(value) || amount.test(value) || (/^[a-z][\w.-]*(?:\/[\w.-]+)+$/i.test(value) && isSpelled(value))) return false
  if (looksMade(value)) return true
  if (level === 1 || label.test(value) || (loose && caption.test(value)) || (level === 2 && (/^\d{1,6}$|\s/.test(value) || /^[a-z][\w-]*(?:\.[a-z][\w-]*)+$/i.test(value)))) return false
  if (loose === 'captions') return false
  // TEST01 and SHOP2026 are passwords, and RFC2616 is none.
  return level === 3 ? loose !== 'code' || !code.test(value) || /^(?!RFC|ISO|CVE|JIS|PKCS|KB\d|TC-?\d)[A-Z]{2,}-?\d{2,}$/.test(value) : !['code', 'log'].includes(loose) || !(isWords(value, 1) || isOrdinary(value))
}

// What may stand behind a value in a Japanese text: a note, the end, or what became of it. Before any other word the text goes on about something else: "Keycloak で管理"
export const isEnded = rest => /^\s*(?:$|[（）()【】［］\[\]「」『』〔〕、。，．,.;；:：※＊*#＃←→⇒✕×○◯●✓✔!！?？\/／|｜・-]|(?:変更|設定|発行|登録|確認)済|有効|無効|初期|仮|暫定|共通|要変更|固定|旧|新|現|本番|検証|開発|テスト|\d{4}[-/.年]|\d{1,2}[/月]|[^\s\x00-\x7f]{1,8}(?:用|停止|画面)(?=$|[\s、。（(])|(?:or|and)\b|です|でした|だ(?:$|。|と)|である|(?:と|に)な[りっる]|(?:を|へ|に)(?:変更|更新|設定|統一|リセット|戻)|で(?:固定|統一|共通|お願い|ログイン|サインイン|入|接続)|と(?:伝え|連絡|しま))/.test(rest)

// Below such a name, or behind "：", any note may follow: "… 毎月変更". Particles, and what is done with a password, show that the text goes on about something else. `isSigned`: 「パスワード：… を使用」 still gives the value.
const isGoingOn = /^\s*(?:[ぁ-ん]|参照|連携|認証|管理(?!者)|格納|保管|保存|共有(?!中)|経由|(?:利用|使用)(?!中)|ハッシュ|暗号|方式|形式|以[上下内]|文字|桁|生成|自動|発行|取得|入力|送信|受信|対応|同期|準拠|互換|コマンド|ファイル|コンソール|環境変数|キー)/
// 「…　権限：管理者」: behind a blank the next name begins.
export const isNoted = (rest, isSigned) => isEnded(rest) || !isGoingOn.test(rest) || /^\s?(?:など|の(?:よう|まま|はず|予定)|らしい|かも|と同じ|を入力)|^\s+[^\s\x00-\x7f：:、。]{1,10}\s?[：:]/.test(rest) || (isSigned && /^\s?(?:を(?:使|ご?利用)|で(?:$|[\r\n。、]))/.test(rest))

// Values that are known by their own shape, without any name beside them.
export const formats = [
  // Without its last line, a key goes on as long as the lines look like one.
  /(?<value>-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----(?:(?:(?!-----BEGIN )[\s\S]){0,20000}?-----END [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----|(?:(?:[\s"'+,;|>-]|\\[nr])*(?:[A-Za-z0-9+/=]{16,}|(?:Proc-Type|DEK-Info|Version|Comment|Hash):[^\n]*))*))/dg,
  /\bPrivate-Lines:\s*\d+\r?\n(?<value>[\s\S]*?)(?=\r?\nPrivate-MAC|$)/dg,
  /\b(?<value>gh[opsur]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|glpat-[\w-]{16,}|npm_[A-Za-z0-9]{30,}|xox[abeoprs]-[A-Za-z0-9-]{10,}|xapp-[A-Za-z0-9-]{10,}|(?:AKIA|ASIA)[0-9A-Z]{16}|AIza[\w-]{35}|SG\.[\w-]{16,}\.[\w-]{16,})/dg,
  /\b(?<value>[rs]k_(?:live|test)_[A-Za-z0-9]{10,}|whsec_[\w+/=]{16,}|hf_[A-Za-z0-9]{20,}|pypi-[\w-]{20,}|shp(?:at|ca|pa|ss)_[A-Za-z0-9]{16,}|GOCSPX-[\w-]{16,}|dckr_pat_[\w-]{16,}|do[opr]_v1_[A-Za-z0-9]{16,}|(?:ntn|secret)_[A-Za-z0-9]{20,}|ATATT[\w=-]{16,}|hv[bs]\.[\w-]{16,})/dg,
  /\b(?<value>gl(?:rt|dt|cbt|ptt|ft|soat|agent|imt)-[\w-]{16,}|ya29\.[\w-]{20,}|1\/\/0[\w-]{20,}|dapi[0-9a-f]{32}|lin_(?:api|oauth)_[A-Za-z0-9]{20,}|figd_[\w-]{20,}|sntry[su]_[\w+/=-]{20,}|gsk_[A-Za-z0-9]{20,}|xai-[A-Za-z0-9]{20,}|AGE-SECRET-KEY-1[A-Z0-9]{30,}|[A-Za-z0-9]{14}\.atlasv1\.[\w-]{40,}|key-[0-9a-f]{32}|PMAK-[\w-]{20,}|NRAK-[A-Z0-9]{20,}|glsa_[\w-]{20,}|sbp_[0-9a-f]{40}|\d{8,10}:AA[\w-]{33,})(?![\w-])/dg,
  /\b(?<value>eyJ[\w-]{8,}\.eyJ[\w-]{8,}\.[\w-]{8,})/dg,
  /https:\/\/(?:hooks\.slack\.com\/services|(?:\w+\.)?discord(?:app)?\.com\/api\/webhooks|[\w.-]+\.webhook\.office\.com\/webhookb2)\/(?<value>[\w/@.-]+)/dg,
  /(?<![\w.-])[\w.-]{1,60}:(?<value>[^\s/:@"'`]{4,200})(?=@(?:tcp|unix)\()/dg,
  /[?&](?:X-(?:Amz|Goog)-)?(?:sig|signature)=(?<value>(?![${%:])[^&\s"'`<>]{8,})/dgi
]
// Shapes that ordinary words share: a class such as sk-circle-fade-dot, or "Basic authentication".
export const shapes = [/\b(?:Bearer|Basic)\s+(?=[\w+/=.~-]*[\d=])(?<value>[\w+/=.~-]{12,})/dgi, /\b(?<value>sk-(?:ant-|proj-)?[A-Za-z0-9_-]{16,})/dg]
// Passwords that are typed into a command, where no name stands beside them. Such a value ends with its quotation mark or with the word.
// It may go on over several lines, each but the last one ending with "\", "^" or a backtick.
const OPTIONS = String.raw`(?:\s+-{1,2}[\w-]+(?:[= ](?!-)[^\s]+)?){0,6}`, printing = [String.raw`gcloud${OPTIONS}\s+secrets\s+versions\s+access`, String.raw`aws${OPTIONS}\s+secretsmanager\s+get-secret-value`, String.raw`aws${OPTIONS}\s+ssm\s+get-parameters?\b[^\n]{0,200}--with-decryption`, String.raw`vault\s+(?:kv\s+get|read)\b[^\n]{0,100}-field[= ]\S*(?:pass|secret|token|key)`, String.raw`az\s+keyvault\s+secret\s+show`, String.raw`op\s+read`, String.raw`pass\s+show`, String.raw`kubectl${OPTIONS}\s+get${OPTIONS}\s+secrets?(?:\/\S+)?\s[^\n]{0,200}base64\s+(?:-d|--decode|-D)`]
export const typed = [
  // The key of a wireless network, and how Windows shows it. htpasswd -b file name …
  /\bSSID\b[^\n]{0,80}?(?:\r?\n[^\n]{0,20}?)?(?<![A-Za-z])(?:KEY|キー|PSK)\s*[:：=]\s*(?<open>["'])?(?<value>[^\s"']{8,63})/dgi, /^[ \t]*(?:Key Content|主要なコンテンツ)[ \t]*:[ \t]*(?<value>\S{8,63})/dgim, /\bhtpasswd\s+(?:-\w+\s+)*-\w*b\w*\s+(?:-\w+\s+)*(?:[^\s;|&]+\s+){1,2}(?<open>["'])?(?<value>[^\s"'`-][^\s"'`\x80-\uffff]*)(?=["']?\s*(?:$|[;&|])|[`)]|<\/|[^\x00-\x7f])/dgm,
  // mc alias set local http://… shop …
  /\bmc\s+(?:alias\s+set|config\s+host\s+add)\s+\S+\s+\S+\s+\S+\s+["']?(?<value>[^\s"']+)/dgi,
  // setx DB_PASSWORD …
  /\bsetx\s+["']?(?:\w*_)?(?:PASS(?:WD|WORD|PHRASE)?|PWD?|SECRET|TOKEN)["']?\s+(?<open>["'])?(?<value>[^\s"'\/%$][^\s"']*)/dgi,
  // net use … /user:name …, 7z -p…, rar -hp…, lftp -u name,…, xfreerdp /p:…, openssl enc -k …, mysqladmin … password …, echo … | docker login --password-stdin
  /\bnet\s+use\b[^\n]{0,200}?\s\/user:["']?[\w.@\\-]{1,60}["']?[ \t]+(?<open>["'])?(?<value>[^\s"'\/*][^\s"']*)/dgi, /\b(?:7z[ar]?|(?:un)?rar)\b[^\n]{0,200}?\s-h?p(?<open>["'])?(?<value>[^\s"'-][^\s"']*)/dg, /\blftp\b[^\n]{0,200}?\s(?:-u|--user)[ =]*["']?[\w.@\\-]{1,60},(?<value>[^\s"']+)/dg, /\b\w*freerdp\w*\b[^\n]{0,300}?\s\/p:(?<open>["'])?(?<value>[^\s"'][^\s"']*)/dgi,
  /\bopenssl\b[^\n]{0,300}?\s-[kK]\s+(?<open>["'])?(?<value>[^\s"'-][^\s"']*)/dg, /(?<=\s)-pass(?:in|out)?\s+["']?pass:(?<open>["'])?(?<value>[^\s"']+)/dg, /\bcmdkey\b[^\n]{0,200}?\s\/pass:(?<open>["'])?(?<value>[^\s"']+)/dgi,
  // rabbitmqctl add_user name …, the users of Redis, the health check of a container, a REST client, and what a command prints on the next line
  /\brabbitmqctl\b[^\n]{0,120}?\s(?:add_user|change_password|authenticate_user)\s+["']?[\w.@-]{1,60}["']?[ \t]+(?<open>["'])?(?<value>[^\s"'-][^\s"']*)/dg, /^[ \t]*(?:(?:\w+[>\]]\s*)?ACL\s+SETUSER|user)\s+[\w.@-]{1,60}\s(?:[^\n]{0,200}?\s)?>(?<value>[^\s>]+)/dgim, /["']mysql\w*["'](?:\s*,\s*["'][^"'\n]{0,80}["']){0,12}?\s*,\s*["']-p(?<value>[^\s"'][^"'\n]*)/dg,
  /^Authorization:[ \t]*(?:Basic|Digest)[ \t]+[\w.@-]{1,60}[ \t]+(?<value>[^\s]{3,200})[ \t]*$/dgim, new RegExp(String.raw`^[^\n]{0,80}[$#>][ \t][^\n]{0,200}?\b(?:${printing.join('|')})[^\n]*\r?\n(?<value>[^\s{}[\]]{4,200})[ \t]*$`, 'dgm'),
  // The settings of a router: "enable secret 5 …", "username admin password 0 …", "ipsec ike pre-shared-key 1 text …". "Enable secret scanning" is a sentence.
  ...[/(?:^[ \t]*|`|<code>)(?:(?:login|administrator)\s+password|enable\s+(?:secret|password))[ \t]+(?!(?:scan|protect|push|manage|rotat|sync|access|detect|alert|stor|polic|log-?in|sign|support|check|auth|encrypt|hash|reset|recover|expir|histor|complex|prompt|cach|shar|auto|featur|valid|less|based|inject|mask|mount)[a-z-]*[ \t]*(?:$|[`<])|(?:visib|engine|input|field|toggle|show|flow|grant|link|mode|for|from|by|with|in|on|at|of|and|or|to|when|only)[a-z-]*[ \t]*(?:$|[`<]))(?:(?:encrypted|level[ \t]+\d{1,2})[ \t]+)?(?:\d[ \t]+)?(?<value>[^\s`]{3,128}?)(?=[ \t]*$|`|<\/code>)/dgm, /(?:^[ \t]*(?:\S{1,40}[>#][ \t]*)?|`|<code>)username (?!(?:and|or|with)\b)[\w.-]{1,40} (?:privilege \d{1,2} )?(?:password|secret) (?:\d )?(?<value>[^\s`]{3,128}?)(?=[ \t]*$|`|<\/code>)/dgim, /\bpre-shared-key[ \t]+(?!(?:must|is|are|was|should|may|can|cannot|will|has|for|on|in|of|and|or|to|does|do|used|shared|value|with|from|between|that|which|both|not)\b)(?:\d{1,5}[ \t]+)?(?:(?:ascii-text|text|hexadecimal|local|remote)[ \t]+)?["']?(?<value>[^\s"']{4,128})/dgi, /\b(?:crypto[ \t]+isakmp[ \t]+key[ \t]+(?:\d[ \t]+)?(?=\S+[ \t]+address\b)|snmp-server[ \t]+community[ \t]+(?!public\b|private\b))(?<value>\S{3,128})/dgi].map(one => Object.assign(one, { isLoose: true })),
  // Handed over by its place: users.CreateAsync(admin, "…"), new SftpClient(host, user, "…"), and PASS right below USER
  /\b(?:CreateAsync|AddPasswordAsync|CheckPassword(?:SignIn)?Async|PasswordSignInAsync|ResetPasswordAsync|ChangePasswordAsync|(?:createUser|signIn)WithEmailAndPassword)\s*\([^;\n]{1,160}?,\s*(?<open>["'])(?<value>[^"'\n]{3,200})(?=["']\s*[,)])/dg, /\bnew\s+(?:[\w.]{1,40}\.)?(?:Sftp|Ssh|Scp|Ftp|AsyncFtp)Client\s*\(\s*[^,()\n]{1,100},\s*(?:\d{1,5}\s*,\s*)?[^,()\n]{1,100},\s*(?<open>["'])(?<value>[^"'\n]{3,200})(?=["']\s*[,)])/dg,
  /\b(?:USER(?:NAME)?|LOGIN|UID|ID)\b["']?\s*(?:=>|[:=,])\s*(?<q>["'])[^"'\n]{1,80}\k<q>[^\n]{0,20}\r?\n[^\n]{0,80}\bPASS\b["']?\s*(?:=>|[:=,])\s*(?<open>["'])(?<value>[^"'\n]{3,200})(?=\k<open>)/dg, /\bmysqladmin\b[^\n]{0,200}?\spassword\s+(?<open>["'])?(?<value>[^\s"'-][^\s"']*)/dg,
  /\b(?:echo|printf|Write-Output)\s+(?:-n\s+)?(?:["']%s["']\s+)?(?<open>["'])?(?<value>[^\s"'$|-][^\s"'|]*)["']?\s*\|\s*(?:\w+\s+[^\n|]{0,300}(?:--password-stdin|--with-token|--passphrase-fd)\b|(?:sudo\s+)?passwd\b[^\n|]{0,60}--stdin|sudo\s+(?:-\w+\s+){0,3}-\w*S\b|(?:sudo\s+)?(?:kinit|cryptsetup)\b)/dg,
  // mongo -p …, redis-cli -a …, ldapsearch -w …, zip -P …, schtasks /rp …, smbclient -U name%…, net user name …, sqlldr name/…
  /\bmongo\w{0,10}\b(?:[\\^`]\r?\n|[^\n]){0,300}?\s-p\s+(?<open>["'])?(?<value>[^\s"'-][^\s"']*)/dg, /\bredis-cli\b(?:[\\^`]\r?\n|[^\n]){0,300}?\s-a\s+(?<open>["'])?(?<value>[^\s"'-][^\s"']*)/dg, /\bldap(?:search|modify|add|delete|passwd|whoami|compare)\b(?:[\\^`]\r?\n|[^\n]){0,300}?\s-w\s+(?<open>["'])?(?<value>[^\s"'-][^\s"']*)/dg, /\b(?:un)?zip\b[^\n]{0,200}?\s-P\s+(?<open>["'])?(?<value>[^\s"'-][^\s"']*)/dg,
  /\bschtasks\b[^\n]{0,300}?\s\/rp\s+(?<open>["'])?(?<value>[^\s"'\/][^\s"']*)/dgi, /\bsmbclient\b[^\n]{0,200}?\s-U\s*["']?[\w.\\-]{1,60}%(?<value>[^\s"']+)/dg, /\bnet\s+user\s+["']?[\w.-]{1,60}["']?\s+(?<value>[^\s\/"'*][^\s"']*)/dgi, /\b(?:sqlldr|expd?p?|impd?p?|rman|connect)\s+(?:userid=|target\s+)?["']?[\w.-]{1,60}\/(?<value>[^\s@"'\/]{1,200})(?=@|["']?\s+\w+=|["']?\s*(?:;|$))/dgim,/\b(?:curl|wget|https?|xh)\b(?:[\\^`]\r?\n|[^\n]){0,300}?\s(?:-u|--user)[ =]*(?<open>["'])?[^\s:"']+:(?!\/\/)(?<value>[^\s"']+)/dg, /\b(?:mysql|mysqldump|mysqladmin|mariadb)\b(?:[\\^`]\r?\n|[^\n]){0,300}?\s-p(?!["']?\d{2,5}:\d)(?<open>["'])?(?<value>[^\s"'-][^\s"']*)/dg, /\bsshpass(?:\s|[\\^`]\r?\n)+-p\s*(?<open>["'])?(?<value>[^\s"']+)/dg,
  /\b(?:docker|podman|az|oc)\s+login\b(?:[\\^`]\r?\n|[^\n]){0,300}?\s-p[ =]*(?<open>["'])?(?<value>[^\s"'-][^\s"']*)/dg, /\b(?:sqlcmd|bcp|osql|isql)\b(?:[\\^`]\r?\n|[^\n]){0,300}?\s-P\s*(?<open>["'])?(?<value>[^\s"'-][^\s"']*)/dg, /\b(?:secrets?\s+(?:set|create|add|put)|put-parameter(?!(?:[\\^`]\r?\n|[^\n]){0,400}--type[ =]+["']?String)(?=(?:[\\^`]\r?\n|[^\n]){0,400}(?:SecureString|--name[ =]+["']?\S{0,200}(?:pass|pwd|secret|token|key|cred)))|add-generic-password)\b(?:[\\^`]\r?\n|[^\n]){0,300}?\s(?:--value|--body|--plaintext|-w)[ =]+(?<open>["'])?(?<value>[^\s"'-][^\s"']*)/dg, /\bpsexec\b[^\n]{0,200}?\s-p\s+(?<open>["'])?(?<value>[^\s"'-][^\s"']*)/dgi, /\bexpect\b[^\n]{0,60}passw[^\n]{0,40}\r?\n\s*send\s+(?:--\s+)?(?<open>["'])(?<value>(?:(?!\\[rn])[^\s"'])+)/dgi, /\bnet\s+use\b[^\n]{0,200}?\\\\\S+[ \t]+(?<value>[^\s/]\S*)(?=[ \t]+\/user:)/dgi, /(?:^[ \t]*(?:\S{0,60}[>$#][ \t]*)?|[`(:\x80-\uffff>][ \t]*)net[ \t]+use[ \t]+(?:[a-z]:|\*)?[ \t]*\\\\[^\s`]+[ \t]+(?!\d?>)(?<value>[^\s/&|<>*`\x80-\uffff][^\s&|<>`\x80-\uffff]*)(?=[ \t]+\/|[ \t]*(?:$|[&|])|[`)]|<\/|[^\x00-\x7f])/dgim]
// Others are followed by a sign that ends them. In an address the password may hold an "@" itself. In quotation marks it goes on to the same mark.
const VALUE = String.raw`(?<q>["'])(?<value>(?:(?!\k<q>)[^\\\r\n]|\\.)+)`, BY = String.raw`\b(?:create|alter|grant|connect\s+to)\b[^\n;]{0,200}?\bidentified\s+(?:with\s+["']?\w+["']?\s+)?(?:by|as)\s+(?:values\s+)?`
const TEXT = String.raw`(?:N?["'][^"'\r\n]*["']|[^,()"'\r\n]*)`
export const placed = [
  // What AWS keeps for others, and the first password of MySQL
  /\bSecureString(?:["']?,?\s*["']?Value["']?\s*[:=]\s*["']?|[\s|]{2,200}Value[ \t]*\|[ \t]*|\t)(?<value>[^\s"',|]{4,4000})/dg, /\btemporary password is generated for \S{1,200}?: (?<value>\S{4,200})/dg, /\b331[ -][^\n]{0,200}\n[^\nA-Za-z]{0,20}PASS[ \t]+(?<value>\S{3,200})/dg,/\b[a-z][a-z0-9+.-]{1,20}:\/\/[^\s/:@"'<>]{0,200}:(?<value>(?:[^\s/"'<>]|'(?=[^\s/"']{1,100}@)){1,200})(?=@)/dgi, /\bsqlplus\b[^\n/]{0,100}?\s[\w.-]+\/(?<value>[^\s@"']+)(?=@)/dg, /\bjdbc:oracle:\w+:[^\s/:@"']+\/(?<value>[^\s@"']+)(?=@)/dg,
  new RegExp(String.raw`\bConvertTo-SecureString\s+(?:-String\s+)?` + VALUE, 'dgi'), new RegExp(String.raw`(?:\b(?:PasswordAuthentication|HTTPBasicAuth|\w{0,40}Credentials?|auth\(\)(?:\.preemptive\(\))?\.basic)\s*|\bauth\s*=\s*)\(\s*${TEXT}\s*,\s*` + VALUE, 'dg'), /\becho\s+["']?[\w.-]+:(?<value>[^\s"']+)["']?\s*\|\s*(?:sudo\s+)?chpasswd/dg,
  new RegExp(String.raw`\bset\s+password\b[^\n=;]{0,200}=\s*(?:password\s*\(\s*)?` + VALUE, 'dgi'), new RegExp(BY + VALUE, 'dgim'), new RegExp(BY + String.raw`(?<value>[^\s"';,()]+)(?=\s*(?:[;)/"'\x60]|$)|\s+(?:account|default|temporary|profile|quota|password|container|replace|with|and|require|using)\b)`, 'dgim'),
  // By their place alone: connect(host, user, password), and a login of SQL Server
  new RegExp(String.raw`\b(?:mysqli?_(?:p?connect|real_connect)|mysqli|PDO|(?:PDO|mysqli)->__construct|getConnection|ldap_bind|odbc_connect|(?:pymysql|MySQLdb)\.connect)\s*\(\s*${TEXT}\s*,\s*${TEXT}\s*,\s*` + VALUE, 'dg'), new RegExp(String.raw`\b(?:sp_addlogin\s+|oci_p?connect\s*\(\s*)(?:@loginame\s*=\s*)?${TEXT}\s*,\s*(?:@passwd\s*=\s*)?N?` + VALUE, 'dgi')]
