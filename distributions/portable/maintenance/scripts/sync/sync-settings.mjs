// Host-native settings <-> explicitly selected staging checkout.
// Git transport, commit, push and PR are separate user-approved steps.
import { createHash, randomUUID } from 'node:crypto'
import { existsSync, lstatSync, mkdirSync, readFileSync, readdirSync, realpathSync, renameSync, unlinkSync, writeFileSync } from 'node:fs'
import { join, resolve, sep } from 'node:path'
import { homedir } from 'node:os'
import { isDeepStrictEqual, parseArgs } from 'node:util'
import { fileURLToPath } from 'node:url'
import { git as gitAt } from '../lib/git.mjs'
import { locked } from '../lib/lock.mjs'

const fail = () => { throw Error('Invalid path, arguments, mapping or snapshot') }
const check = condition => { if (!condition) fail() }
const stat = path => lstatSync(path, { throwIfNoEntry: false })
const hash = bytes => createHash('sha256').update(bytes).digest('hex')
const stringify = obj => JSON.stringify(obj, null, 2) + '\n'
const overlap = (a, b) => a === b || a.startsWith(b + sep) || b.startsWith(a + sep)
// 利用者のホームの、実際のパス。OS が答えられないか、フォルダが無ければ undefined。
const home = () => { try { return realpathSync.native(homedir()) } catch { return undefined } }
// 名前だけで外すもの。中身は読まず、差分にも出さない。フォルダなら、その下の全部を外す。
const restricted = new RegExp('^(?:' + [
  // Git の情報、このプラグインなどの手元のデータ、環境変数、認証情報らしい名前
  String.raw`\.git.*|\.local|\.env(?:\..*)?|auth\.json|\.?credentials?.*|.*(?:secret|token|password|keyring).*`,
  // 道具の認証の設定と、クラウドの鍵
  String.raw`\.netrc|\.npmrc|\.pgpass|\.dockercfg|\.ssh|\.gnupg|\.aws|\.docker|\.kube`,
  String.raw`serviceAccountKey\.json|service-account\.json|application_default_credentials\.json|gcloud-credentials\.json`,
  // 鍵と証明書。公開鍵と、写し（id_rsa.bak など）も含める
  String.raw`.*\.(?:key|pem|pfx|p12|jks|keystore|crt|cer|der|asc|gpg)|id_(?:rsa|dsa|ecdsa|ed25519|xmss)(?:\..*)?`
].join('|') + ')$', 'i')
const hostOnly = /\b(?:trust_level|trusted_projects|trusted_mcp_servers|auth_tokens?|http_headers|env_http_headers|auth_token|apiKeyHelper|forceLoginOrgUUID)\b["']?\s*[:=]/i
const sensitive = /(?:\b(?:api[-_]?key|password|access[-_]?token|refresh[-_]?token|private[-_]?key|client[-_]?secret|bearer[-_]?token|authorization|auth[-_]?token|[a-z_]+_(?:KEY|TOKEN|SECRET))\b["']?\s*[:=]|-----BEGIN [^\r\n]*PRIVATE KEY-----|https?:\/\/[^/\s]+:[^/\s]+@|\b(?:sk-|gh[pousr]_)[\w-]{15,})/i

function safe(root, rel = '') {
  let p = root
  for (const name of ['', ...rel ? rel.split('/') : []]) {
    check(!/[\\:*?"<>|\x00-\x1f]|[. ]$/.test(name) && !/^(con|prn|aux|nul|com\d|lpt\d)(\.|$)/i.test(name))
    p = join(p, name)
    const s = stat(p)
    if (s) check((name || s.isDirectory()) && !s.isSymbolicLink() && realpathSync.native(p) === p &&
      (s.isDirectory() || (s.isFile() && s.nlink === 1)))
    else if (!name) fail()
  }
  return p
}

function read(path) {
  const s = stat(path)
  if (!s) return null
  check(s.isFile() && s.size <= 4 * 1024 * 1024)
  const data = readFileSync(path)
  const text = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(data)
  check(!text.includes('\0') && !sensitive.test(text))
  return text
}

function replace(root, rel, before, after) {
  const path = safe(root, rel)
  mkdirSync(join(path, '..'), { recursive: true, mode: 0o700 })
  check(read(safe(root, rel)) === before)
  if (after === null) return unlinkSync(path)
  const tmp = path + '.' + randomUUID() + '.tmp'
  writeFileSync(tmp, after, { flag: 'wx', mode: 0o600 })
  check(read(safe(root, rel)) === before)
  renameSync(tmp, path)
}

function files(root, targets) {
  const found = new Map()
  const visit = rel => {
    const path = safe(root, rel)
    const s = stat(path)
    if (s?.isDirectory()) {
      for (const part of readdirSync(path).sort()) {
        if (!restricted.test(part)) visit(rel + '/' + part)
      }
    } else if (s) {
      check(found.size < 5000)
      const content = read(path)
      if (/(?:^|\/)(?:settings\.json|config\.toml)$/.test(rel)) check(!hostOnly.test(content))
      found.set(rel, content)
    }
  }
  for (const t of targets) visit(t)
  return found
}

const object = x => x !== null && typeof x === 'object' && !Array.isArray(x)
function parseSettings(text) {
  const value = JSON.parse(text.replace(/^\ufeff/, ''))
  check(object(value))
  return value
}

const protectedSettings = new Set([
  'env', 'permissions', 'hooks', 'mcpServers', 'extraKnownMarketplaces', 'apiKeyHelper',
  'customApiKeyResponses', 'awsAuthRefresh', 'awsCredentialExport', 'enabledPlugins', 'disabledPlugins'
].map(key => key.toLowerCase()))

// Compare only with protected names. Preserve the original spelling of all other keys.
const lookalikes = {
  а: 'a', с: 'c', е: 'e', һ: 'h', і: 'i', ј: 'j', к: 'k', м: 'm', н: 'h', о: 'o',
  р: 'p', ѕ: 's', т: 't', у: 'y', х: 'x', ѵ: 'v', ԝ: 'w', ӏ: 'l',
  α: 'a', ε: 'e', ι: 'i', κ: 'k', ο: 'o', ρ: 'p', τ: 't', υ: 'u', χ: 'x', ν: 'v'
}
function isProtectedSetting(key) {
  const spelling = key.normalize('NFKC').toLowerCase()
    .replace(/\p{Default_Ignorable_Code_Point}/gu, '')
    .replace(/[^\x00-\x7f]/gu, ch => lookalikes[ch] ?? ch)
  return protectedSettings.has(spelling)
}

function merge(a, b) {
  if (!object(b)) return b
  const result = object(a) ? { ...a } : {}
  for (const [k, value] of Object.entries(b)) {
    check(!['constructor', '__proto__', 'prototype'].includes(k))
    if (!isProtectedSetting(k)) result[k] = merge(result[k], value)
  }
  return result
}

function validateCheckout(path, mapping) {
  const git = (...args) => gitAt(path, ...args)
  check(stat(safe(path, '.git'))?.isDirectory() && realpathSync.native(git('rev-parse', '--show-toplevel')) === path)
  check(git('remote', 'get-url', 'origin') === mapping.repo && git('remote', 'get-url', '--push', 'origin') === mapping.repo)
  check(git('rev-parse', 'HEAD') === git('rev-parse', 'refs/remotes/origin/' + mapping.branch))
  check(!git('status', '--porcelain', '--ignored'))
}

export function sync(argv, verify = validateCheckout) {
  const options = Object.fromEntries(['host', 'scope', 'project-path', 'branch', 'repo', 'targets',
    'checkout', 'apply', 'strategy', 'select'].map(k => [k, { type: 'string' }]))
  const { positionals, values: a, tokens } = parseArgs({ args: argv, allowPositionals: true, tokens: true,
    options: { ...options, 'dry-run': { type: 'boolean' }, prune: { type: 'boolean' } } })
  const [cmd] = positionals
  check(positionals.length === 1 && tokens.length === Object.keys(a).length + 1)
  check(['sync-map-set', 'sync-map-list', 'sync-map-delete', 'sync-pull', 'sync-push'].includes(cmd))
  check(['claude', 'codex'].includes(a.host) && (!a['dry-run'] || a.apply === undefined))
  const cx = a.host === 'codex'
  const global = safe(resolve((cx ? process.env.CODEX_HOME : process.env.CLAUDE_CONFIG_DIR) || join(homedir(), '.' + a.host)))
  const state = '.local/plugins/maintenance/portable-mappings.json'
  const text = read(safe(global, state))
  const saved = text === null ? {} : JSON.parse(text)
  check(saved && typeof saved === 'object' && !Array.isArray(saved))
  const allowed = cx ? ['skills', 'rules', 'agents', 'hooks', 'config.toml', 'AGENTS.md']
    : ['skills', 'rules', 'agents', 'hooks', 'settings.json', 'CLAUDE.md']
  const validate = m => {
    check(m && typeof m.repo === 'string' && /^(?:https:\/\/[\w.-]+(?::\d+)?\/|git@[\w.-]+:|ssh:\/\/git@[\w.-]+\/)[\w.-]+(?:\/[\w.-]+)+$/.test(m.repo))
    check(!m.repo.split('/').some(part => part === '.' || part === '..'))
    check(typeof m.branch === 'string' && /^[a-zA-Z0-9_][\w.-]*(?:\/[\w.-]+)*$/.test(m.branch) &&
      !/[.]{2}|[./]$|\.lock$/.test(m.branch))
    check(Array.isArray(m.targets) && m.targets.length && m.targets.every(k => allowed.includes(k)))
    check(new Set(m.targets).size === m.targets.length)
    return { repo: m.repo, branch: m.branch, targets: m.targets }
  }
  if (cmd === 'sync-map-list' && a.scope === undefined) {
    check(Object.keys(a).length === 1)
    return { mappings: Object.entries(saved).map(([scope, m]) => ({ scope, ...validate(m) })) }
  }
  check(['global', 'project'].includes(a.scope) && (a.scope === 'project' ? !!a['project-path'] : !a['project-path']))
  const project = a.scope === 'project'
  const local = project ? safe(resolve(a['project-path'])) : global
  // ホームと、ホストの設定の場所に重なるフォルダでは、案件の範囲の書き込み先が、利用者の全体の設定になる。差分には案件からの相対しか
  // 出ず、それと気付けない。前に登録したものの確認と解除だけを通す。
  const places = cx ? ['.codex', '.agents/skills'] : ['.claude']
  if (project && !['sync-map-list', 'sync-map-delete'].includes(cmd) &&
    (local === home() || places.some(place => overlap(join(local, place), global)))) {
    throw Object.assign(Error('このフォルダの設定は、案件のものでなく、利用者の全体の設定になる。全体の設定を同期するなら --scope global を使う'), { reason: 'GLOBAL_SCOPE' })
  }
  const key = project ? local : 'global'
  const mapping = cmd === 'sync-map-set' ? validate({ repo: a.repo, branch: a.branch ?? 'main',
    targets: a.targets?.split(',') ?? allowed }) : validate(saved[key])
  if (cmd !== 'sync-map-set') check(!('repo' in a || 'targets' in a || 'branch' in a))
  const plan = { cmd, host: a.host, scope: a.scope, ...mapping }
  if (cmd === 'sync-map-list') {
    check(!('apply' in a || 'checkout' in a || 'strategy' in a || 'select' in a || 'prune' in a))
    return plan
  }
  const mutations = []
  if (cmd.startsWith('sync-map-')) {
    check(!('checkout' in a || 'strategy' in a || 'select' in a || 'prune' in a))
    if (cmd === 'sync-map-delete') delete saved[key]
    else saved[key] = mapping
    mutations.push({ dir: global, rel: state, before: text, after: stringify(saved) })
  } else {
    const push = cmd === 'sync-push'
    const checkout = safe(resolve(a.checkout))
    check(!overlap(checkout, global) && (!overlap(checkout, local) ||
      (project && checkout.startsWith(join(local, '.agent/.local/work') + sep))))
    verify(checkout, mapping)
    const strategy = a.strategy ?? 'overwrite'
    check(['overwrite', 'skip', 'merge'].includes(strategy) && (!a.prune || strategy === 'overwrite'))
    plan.strategy = strategy
    const select = a.select?.split(',')
    if (select) check(select.length && select.every(Boolean))
    for (const name of mapping.targets) {
      const localPath = !project ? name : cx && name === 'skills' ? '.agents/skills'
        : cx && name === 'AGENTS.md' ? name : '.' + a.host + '/' + name
      const remotePath = a.host + '/' + a.scope + '/' + name
      const [from, src, to, dst] = push ? [local, localPath, checkout, remotePath] : [checkout, remotePath, local, localPath]
      const source = files(from, [src]), target = files(to, [dst])
      if (!source.size && a.prune && target.size) fail()
      const names = new Set([...source.keys()].map(k => k.slice(src.length)))
      if (a.prune) for (const k of target.keys()) names.add(k.slice(dst.length))
      for (const suffix of names) {
        const rel = dst + suffix
        if (select && !select.includes(rel)) continue
        const before = target.get(rel) ?? null
        let after = source.get(src + suffix) ?? null
        if (strategy === 'merge' && name === 'settings.json') {
          // Initial creation and updates must follow the same host-local protections.
          check(suffix === '' && after !== null)
          const current = before === null ? {} : parseSettings(before)
          const merged = merge(current, parseSettings(after))
          plan.settingsProtection = true
          if (isDeepStrictEqual(current, merged)) continue
          after = stringify(merged)
        } else {
          if (before === after || (before !== null && strategy === 'skip')) continue
          if (strategy === 'merge' && before !== null) {
            if (name === 'config.toml') fail()
            continue
          }
        }
        if (before !== null && after !== null) {
          after = (before.startsWith('\ufeff') ? '\ufeff' : '') +
            after.replace(/^\ufeff/, '').replace(/\r?\n/g, before.includes('\r\n') ? '\r\n' : '\n')
        }
        if (before !== after) mutations.push({ dir: to, rel, before, after })
      }
    }
    if (select) check(select.every(k => mutations.some(m => m.rel === k)))
  }
  plan.changes = mutations.map(({ rel, before, after }) => ({ rel,
    action: after === null ? 'delete' : before === null ? 'add' : 'modify' }))
  const digest = hash(JSON.stringify([global, local, a.checkout, plan, mutations, text]))
  if (a.apply === undefined) return { ...plan, digest, dryRun: true }
  check(digest === a.apply)
  const backup = '.local/plugins/maintenance/backup/' + randomUUID()
  const name = '.local/plugins/maintenance/sync.lock'
  const lock = safe(global, name)
  mkdirSync(join(lock, '..'), { recursive: true, mode: 0o700 })
  locked(lock, `設定の場所の ${name}`, () => {
    check(read(safe(global, state)) === text)
    for (const { dir, rel, before } of mutations) {
      check(read(safe(dir, rel)) === before)
      if (before !== null) replace(global, backup + '/' + rel, null, before)
    }
    for (const { dir, rel, before, after } of mutations) replace(dir, rel, before, after)
  })
  return { ...plan, dryRun: false, backup: mutations.some(m => m.before !== null) ? backup : null }
}

// 置き場所がリンクを通ると、起こされたときの綴りと、このファイルの実際のパスが違う。
if (process.argv[1] && existsSync(process.argv[1]) && realpathSync(process.argv[1]) === realpathSync(fileURLToPath(import.meta.url))) {
  try { console.log(JSON.stringify(sync(process.argv.slice(2)))) }
  catch (error) {
    console.error(error.reason ? `${error.reason}: ${error.message}`
      : 'Check mapping, scope, clean checkout, UTF-8 files, sensitive keys, strategy or preview digest. Review backups before retrying.')
    process.exitCode = 1
  }
}
