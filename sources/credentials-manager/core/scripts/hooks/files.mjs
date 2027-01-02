// 認証情報のファイルを指すものを見分ける。対象は、道具に渡されたパス、シェルの命令の中の語、Grep と Glob の検索の対象。
// ファイルは開かず、綴りだけを見る。返すのは理由コードで、入力にあったパスや名前は返さない。語句は result.mjs にある。

// 実在するパスより十分に長い綴り。中身を見ずに、判定できないと知らせる。黙って除くと、長いパスで逃れられる。
const pathLimit = 4096
const nameLimit = 255
// 命令の中で調べる語、波括弧の展開で作る文字列、1 つの検索の対象で調べる候補の、それぞれの上限。超えたら、多すぎると知らせる。
const wordLimit = 256
const braceLimit = 64
const candidateLimit = 256

const names = new Set([
  'credentials.json', 'credentials.yml', 'credentials.yaml', 'credential.json', 'credentials.toml', 'credentials.tfrc.json', 'credentials.db',
  'secrets.json', 'secrets.yml', 'secrets.yaml', 'secret.json', 'secrets.toml',
  '.npmrc', '.netrc', '_netrc', '.pgpass', '.git-credentials', '.dockercfg', '.pypirc', '.vault-token',
  'id_rsa', 'id_dsa', 'id_ecdsa', 'id_ed25519', 'id_xmss',
  'serviceaccountkey.json', 'service-account.json', 'application_default_credentials.json', 'gcloud-credentials.json', 'access_tokens.db',
  'msal_token_cache.json', 'msal_token_cache.bin', 'accesstokens.json', 'kubeconfig'
])
const keyExtensions = ['.pem', '.key', '.p12', '.pfx', '.jks', '.keystore', '.crt', '.cer', '.der', '.asc', '.gpg']
// 値を持たない雛形の名前。.env.example と example.env の両方の形で除く。
const samples = ['example', 'sample', 'template', 'dist', 'test', 'spec']

// Windows は、名前の末尾の空白とピリオドを無視して、同じファイルを開く。「.」と「..」はそのままにする。
function trimmed(name) {
  if (name.length > nameLimit) return name
  let end = name.length
  while (end && '. '.includes(name[end - 1])) end--
  return end ? name.slice(0, end) : name
}

function isEnvironmentFile(name) {
  if (name === '.env' || name === '.envrc') return true
  if (name.startsWith('.env.')) return !samples.includes(name.slice('.env.'.length))
  if (!name.endsWith('.env')) return false
  // process.env と import.meta.env は、JavaScript で環境変数を読む書き方。
  const stem = name.slice(0, -'.env'.length)
  return !['process', 'import.meta'].includes(stem) && !samples.some(word => stem.endsWith(word))
}

// folder の下の files か、folder そのものを指すか。途中に別の階層を挟むものと、中をワイルドカードだけで指すものも含める。
function reaches(parts, folder, files) {
  const first = parts.indexOf(folder)
  if (first < 0) return false
  if (/^[*?/]*$/.test(parts.slice(parts.lastIndexOf(folder) + 1).join('/'))) return true
  return parts.some((part, at) => at > first && files.some(file => part.startsWith(file + '.') || (part === file && at === parts.length - 1)))
}

// 認証情報のファイルを指していれば理由コード、そうでなければ null。
// shell は、シェルの命令の中の語を調べるときの道具の名前（Bash か PowerShell）。
export function fileCode(path, shell = null) {
  if (!path) return null
  if (path.length > pathLimit) return 'PATH_TOO_LONG'
  const parts = path.replaceAll('\\', '/').toLowerCase().split('/')
  const last = parts.length - 1
  // 末尾の ::$DATA は、Windows で、同じファイルの中身を指す。
  const name = parts[last] = trimmed(parts[last].replace(/::\$data$/, ''))
  if (last) parts[last - 1] = trimmed(parts[last - 1])
  const plain = name.replace(/[*?]/g, '')

  if (isEnvironmentFile(plain)) return 'ENVIRONMENT_FILE'
  if (names.has(plain)) return 'CREDENTIAL_FILE'
  // Windows の置き場は「GitHub CLI」。シェルの語は空白で分かれるので、「CLI」だけになる。
  if (['hosts.yml', 'hosts.yaml'].includes(plain) && last && ['gh', 'github cli', 'cli'].includes(parts[last - 1])) return 'GITHUB_CLI_FILE'
  // Terraform の状態は、秘密の値を平文で持つ。
  if (/.\.tfstate(?:\.backup)?$/s.test(name)) return 'CREDENTIAL_FILE'
  // シェルの語では、.data.key は jq の式、$_.Key は PowerShell の変数の項目のことが多い。区切りの無いこの形は、拡張子で決めない。
  const expression = shell && !last && (name.startsWith('.') || (shell === 'PowerShell' && name.startsWith('$')))
  if (!expression && keyExtensions.some(extension => name.length > extension.length && name.endsWith(extension))) return 'KEY_FILE'
  if (last > 1 && name === 'environ' && parts[last - 1] && parts[last - 2] === 'proc') return 'PROCESS_ENVIRONMENT'

  if (reaches(parts, '.aws', ['credentials', 'config'])) return 'AWS_FILE'
  if (reaches(parts, '.docker', ['config.json'])) return 'DOCKER_FILE'
  if (reaches(parts, '.kube', ['config'])) return 'KUBERNETES_FILE'
  if (parts.includes('.ssh')) return 'SSH_FILE'
  if (parts.includes('.gnupg')) return 'GPG_FILE'
  return null
}

// 認証情報のファイルの名前に、必ず含まれる綴り。含まない語は調べない。
const hint = /\.env|credential|secret|npmrc|netrc|pgpass|dockercfg|pypirc|vault-token|id_(?:rsa|dsa|ecdsa|ed25519|xmss)|serviceaccountkey|service-account|access_tokens|msal_token_cache|accesstokens|kubeconfig|hosts\.ya?ml|tfstate|proc\/[^/]*\/environ|\.(?:pem|key|p12|pfx|jks|keystore|crt|cer|der|asc|gpg|aws|docker|kube|ssh|gnupg)/

// 命令の中の語を、前から順に調べる。: でも区切るのは、git show HEAD:.env や scp host:.env のため。
export function commandCode(command, shell) {
  if (!hint.test(command.toLowerCase())) return null
  let count = 0
  for (const [word] of command.matchAll(/[^ \t\n\r;|&()<>"'=,:`{}[\]]+/g)) {
    if (!hint.test(word.toLowerCase())) continue
    if (++count > wordLimit) return 'MANY_FILES'
    const code = fileCode(word, shell)
    if (code) return code
  }
  return null
}

// --- Grep と Glob の検索の対象 --------------------------------------------------------------------------------

// カンマを含み、中に波括弧の無い組のうち、一番右のもの。無ければ null。
function lastGroup(text) {
  let found = null, open = -1
  for (let at = 0; at < text.length; at++) {
    if (text[at] === '{') open = at
    if (text[at] !== '}') continue
    if (open >= 0 && text.slice(open, at).includes(',')) found = [open, at]
    open = -1
  }
  return found
}

// 波括弧（**/{.env,*.pem} など）を、内側から展開する。多すぎれば null。
export function expandBraces(pattern) {
  const queue = [pattern], expanded = []
  for (let at = 0; at < queue.length; at++) {
    const text = queue[at], group = lastGroup(text)
    if (!group) {
      expanded.push(text)
      continue
    }
    const [open, close] = group
    const options = text.slice(open + 1, close).split(',')
    if (queue.length - 1 + options.length > braceLimit) return null
    for (const option of options) queue.push(text.slice(0, open) + option + text.slice(close + 1))
  }
  return expanded
}

// 名前からは決められないパターン（.e[n]v、cred* など）を、逆向きに当てる名前。
const targets = ['.env', '.env.local', '.envrc', 'prod.env', 'credentials.json', 'credentials.yml', 'credentials.yaml', 'credential.json', 'credentials.toml',
  'credentials.tfrc.json', 'credentials.db', 'secrets.json', 'secrets.yml', 'secrets.yaml', 'secret.json', 'secrets.toml', '.npmrc', '.netrc', '_netrc', '.pgpass',
  '.git-credentials', '.dockercfg', '.pypirc', '.vault-token', 'id_rsa', 'id_dsa', 'id_ecdsa', 'id_ed25519', 'id_xmss', 'serviceaccountkey.json',
  'service-account.json', 'application_default_credentials.json', 'gcloud-credentials.json', 'access_tokens.db', 'msal_token_cache.json',
  'accesstokens.json', 'kubeconfig', 'terraform.tfstate', 'server.pem', 'server.key', 'cert.p12', 'cert.pfx', 'keystore.jks', 'release.keystore',
  'server.crt', 'server.cer', 'server.der', 'private.asc', 'private.gpg']
// どこにでもある名前。これにも合うパターンは、認証情報のファイルを狙ったものとみなさない。
const ordinary = ['readme.md', 'main.go', 'index.ts', 'app.js', 'style.css', 'notes.txt', 'data.json', 'package.json', 'config.yml', 'settings.yaml',
  'cargo.toml', 'pyproject.toml', 'app.db', 'makefile', '.bashrc', '.eslintrc', '.gitignore']
const patternLimit = 64
const starLimit = 3

// パターンの中の [ ] を、正規表現の文字の組に直す。{ source, end }。閉じていなければ null で、[ はただの文字になる。
const classes = { alpha: 'a-z', lower: 'a-z', digit: '0-9', alnum: '0-9a-z', word: '0-9a-z_', xdigit: '0-9a-f', punct: '!-/:-@[-`{-~', graph: '!-~', print: ' -~', ascii: '\\0-~' }
const literal = char => `\\u${char.charCodeAt(0).toString(16).padStart(4, '0')}`
function bracket(text, start) {
  const negated = text[start + 1] === '^'
  let at = start + 1 + negated, set = ''
  for (const first = at; at < text.length;) {
    if (text[at] === ']' && at > first) return { source: `[${negated ? '^' : ''}${set}]`, end: at }
    const named = /^\[:([a-z]+):\]/.exec(text.slice(at, at + 12))
    if (named) {
      set += classes[named[1]] ?? ''
      at += named[0].length
    } else if (text[at + 1] === '-' && at + 2 < text.length && text[at + 2] !== ']') {
      // 逆順の範囲は、どの文字にも合わない。
      if (text[at] <= text[at + 2]) set += `${literal(text[at])}-${literal(text[at + 2])}`
      at += 3
    } else set += literal(text[at++])
  }
  return null
}

function matcher(pattern) {
  let source = ''
  for (let at = 0; at < pattern.length; at++) {
    const set = pattern[at] === '[' ? bracket(pattern, at) : null
    if (set) at = set.end
    source += set ? set.source : pattern[at] === '*' ? '.*' : pattern[at] === '?' ? '.' : literal(pattern[at])
  }
  const whole = new RegExp(`^${source}$`, 's')
  return name => whole.test(name)
}

// 合い得る認証情報のファイルの名前。ワイルドカードの無いもの、長いもの、ほかの記号を使うものは扱わない。
function targetOf(pattern) {
  if (!/[*?[]/.test(pattern) || pattern.length > patternLimit || /[()|!]/.test(pattern)) return null
  const short = pattern.replace(/\*+/g, '*')
  if (short.split('*').length - 1 > starLimit) return null
  const matches = matcher(short)
  return ordinary.some(matches) ? null : targets.find(matches) ?? null
}

// 検索の対象（パスか、ワイルドカードと波括弧を含むパターン）を調べる。空白とカンマで区切った複数のパターンも、1 つずつ見る。
// 返すのは { code, target }。target は、上の一覧の名前（code が PATTERN_LIKELY のときだけ）。当たらなければ null。
export function searchCode(pattern) {
  if (pattern.length > pathLimit) return { code: 'PATH_TOO_LONG' }
  const expanded = expandBraces(pattern)
  if (!expanded) return { code: 'MANY_BRACES' }
  let count = 0
  for (const candidate of expanded.flatMap(text => text.split(/[ \t\n\r,]+/)).filter(Boolean)) {
    if (++count > candidateLimit) return { code: 'MANY_PATTERNS' }
    const code = fileCode(candidate)
    if (code) return { code }
    const target = targetOf(candidate.replaceAll('\\', '/').toLowerCase().split('/').at(-1))
    if (target) return { code: 'PATTERN_LIKELY', target }
  }
  return null
}
