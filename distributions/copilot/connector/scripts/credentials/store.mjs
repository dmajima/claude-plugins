// Explicit, existing JSON stores only. The host never chooses a path.
import { execFileSync } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { closeSync, existsSync, fstatSync, openSync, lstatSync, readdirSync, readFileSync, realpathSync, renameSync, unlinkSync, writeFileSync } from 'node:fs'
import { basename, dirname, isAbsolute, join, relative, resolve } from 'node:path'
import { parseArgs } from 'node:util'

function check(condition) {
  if (!condition) throw Error('unavailable')
}

function hasGitMarker(dir) {
  const marker = join(dir, '.git')
  const gitInfo = lstatSync(marker, { throwIfNoEntry: false })
  if (!gitInfo) return false
  check(!gitInfo.isSymbolicLink())
  return !gitInfo.isDirectory() || readdirSync(marker).length > 0
}

function selectedFile(temporary) {
  const name = process.env.CONNECTOR_STORE
  check(name && isAbsolute(name) && basename(name) === 'credentials.json')
  const file = resolve(name)
  check(realpathSync.native(file) === file)
  const st = lstatSync(file)
  check(st.isFile() && !st.isSymbolicLink() && st.nlink === 1)
  if (process.platform !== 'win32') check(st.uid === process.getuid() && !(st.mode & 0o077))
  let inCheckout = false
  let standardIndex = !process.env.GIT_INDEX_FILE
  for (let dir = dirname(file); ; dir = dirname(dir)) {
    check(!lstatSync(dir).isSymbolicLink())
    // Some isolated hosts create empty .git directories above the checkout.
    // Only an empty, real directory can be ignored. Keep checking every ancestor.
    if (hasGitMarker(dir)) {
      inCheckout = true
      const env = Object.fromEntries(Object.entries(process.env).filter(([key]) => !/^GIT_/i.test(key)))
      const git = (...args) => execFileSync('git', ['--no-optional-locks', '-c', 'core.fsmonitor=false', ...args], {
        cwd: dir, env, timeout: 30000, encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore']
      })
      check(realpathSync.native(git('rev-parse', '--show-toplevel').trim()) === dir)
      // Never operate through an ambiguous alternate index, in either direction.
      if (process.env.GIT_INDEX_FILE) {
        const standard = resolve(dir, git('rev-parse', '--git-path', 'index').trim())
        if (resolve(process.env.GIT_INDEX_FILE) === standard) standardIndex = true
      }
      for (const candidate of temporary ? [file, temporary] : [file]) {
        const path = relative(dir, candidate)
        check(!git('ls-files', '--', path))
        git('check-ignore', '-q', '--', path)
      }
    }
    if (dir === dirname(dir)) {
      check(!inCheckout || standardIndex)
      return { file, inCheckout }
    }
  }
}

// 値を渡してよい標準出力か。シェルのパイプだけを認め、ファイル・端末・ソケットには渡さない。ソケットは、bash の /dev/tcp のように、
// ネットワークへ出る経路になり得る。
function toPipe() {
  const output = fstatSync(1)
  if (process.platform !== 'win32') return output.isFIFO()
  // Windows の isFIFO() は、パイプでも false を返すので、種類の値で見る。この値はソケットでも同じになるが、process.stdout は
  // ソケットを開けずに例外になるので、書く前に止まる。
  return (output.mode & 0o170000) === 0o010000 && process.stdout.writable
}

const validName = x => typeof x === 'string' && /^[A-Za-z0-9._-]+$/.test(x)
const validDomain = x => typeof x === 'string' && /^[a-z0-9.-]+$/i.test(x) && !x.includes('..')
const validValue = x => typeof x === 'string' && !!x.trim() && !/[\x00-\x1f]/.test(x)
const object = x => !!x && typeof x === 'object' && !Array.isArray(x)

function run() {
  const [cmd, ...args] = process.argv.slice(2)
  const { values, positionals } = parseArgs({ args, allowPositionals: true, options: {
    domain: { type: 'string' }, entry: { type: 'string' }, field: { type: 'string' },
    'private-pipe': { type: 'boolean' }, 'list-stores': { type: 'boolean' }, apply: { type: 'boolean' }
  } })
  const { file, inCheckout } = selectedFile()
  const original = readFileSync(file, 'utf8')
  const data = JSON.parse(original)
  check(object(data?.credentials))
  if (cmd === 'lookup') {
    check(!positionals.length && !values.apply)
    if (values['list-stores']) {
      check(Object.keys(values).length === 1)
      console.log(file)
      return
    }
    const { domain, entry, field = 'value' } = values
    check(validDomain(domain) && (!entry || validName(entry)) && validName(field))
    const matches = Object.entries(data.credentials).filter(([name, item]) =>
      (!entry || entry === name) && Array.isArray(item?.domains) && item.domains.includes(domain))
    check(matches.length === 1)
    const item = matches[0][1]
    const value = item[field] || (field === 'username' && /^(ntlm|basic):(.+)$/.exec(item.auth_method)?.[2])
    check(validValue(value))
    if (values['private-pipe']) {
      check(toPipe())
      process.stdout.write(value + '\n')
    } else console.log('available')
    return
  }
  check(cmd === 'save' && values.apply && Object.keys(values).length === 1 &&
    positionals.length === 1 && validName(positionals[0]) && !process.stdin.isTTY)
  const entry = positionals[0]
  const item = JSON.parse(readFileSync(0, 'utf8'))
  check(object(item) && validValue(item.value) && Array.isArray(item.domains) &&
    item.domains.length && item.domains.every(validDomain))
  // A checkout cannot redirect a newly entered secret into a repository.
  if (inCheckout) check(Object.hasOwn(data.credentials, entry))
  data.credentials = { ...data.credentials, [entry]: item }
  const tmp = file + '.' + randomUUID()
  const lock = file + '.lock'
  const before = selectedFile(tmp)
  check(before.file === file && before.inCheckout === inCheckout)
  writeFileSync(lock, '', { flag: 'wx', mode: 0o600 })
  try {
    const fd = openSync(tmp, 'wx', 0o600)
    let published = false
    try {
      try {
        writeFileSync(fd, JSON.stringify(data, null, 2) + '\n')
      } finally {
        closeSync(fd)
      }
      const current = selectedFile(tmp)
      check(current.file === file && current.inCheckout === inCheckout && readFileSync(file, 'utf8') === original)
      renameSync(tmp, file)
      published = true
    } finally {
      if (!published && existsSync(tmp)) unlinkSync(tmp)
    }
  } finally {
    unlinkSync(lock)
  }
  console.log('saved')
}

try { run() } catch {
  console.error('Unavailable or invalid store, entry or operation. No value displayed.')
  process.exitCode = 1
}
