// Explicit, existing JSON stores only. The host never chooses a path.
import { spawnSync } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { accessSync, closeSync, constants, existsSync, openSync, lstatSync, readdirSync, readFileSync, realpathSync, renameSync, statSync, unlinkSync, writeFileSync } from 'node:fs'
import { basename, delimiter, dirname, isAbsolute, join, relative, resolve } from 'node:path'
import { isatty } from 'node:tty'
import { fileURLToPath } from 'node:url'
import { parseArgs } from 'node:util'
import { gitEnvironment } from '../_shared/work/repository.mjs'

function check(condition) {
  if (!condition) throw Error('unavailable')
}

// ファイルのあるリポジトリは、信頼できないものとして扱う。Windows は、名前だけで起こすと作業ディレクトリから先に探すので、git は、
// PATH に絶対パスで書かれた場所から求め、このファイルの場所で起こす。対象は -C で渡す。
const here = dirname(fileURLToPath(import.meta.url))
function locate(name) {
  const file = process.platform === 'win32' ? `${name}.exe` : name
  const runs = path => { try { accessSync(path, constants.X_OK); return statSync(path).isFile() } catch { return false } }
  // Windows の PATH には、引用符で囲んだ項目があり得る。
  const folders = (process.env.PATH ?? '').split(delimiter).map(folder => folder.replace(/^"(.*)"$/, '$1')).filter(isAbsolute)
  const found = folders.map(folder => join(folder, file)).find(runs)
  check(found)
  return found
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
      const program = locate('git')
      // 索引や木を読み切れないと、git は誤りを書き、足りない一覧を返したまま 0 で終わることがある。答えとして扱わない。
      const git = (...args) => {
        const { error, status, stdout, stderr } = spawnSync(program, ['--no-optional-locks', '-C', dir, '-c', 'core.fsmonitor=false', ...args], {
          cwd: here, env: gitEnvironment(), timeout: 30000, encoding: 'utf8', windowsHide: true, stdio: ['ignore', 'pipe', 'pipe']
        })
        check(!error && status === 0 && !/^(?:error|fatal|BUG): /m.test(stderr))
        return stdout
      }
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

// 知らない引数を断るときの文。渡された引数は、値を含み得るので出さない。
const usage = `Invalid arguments. No value displayed.
  lookup --domain <host> [--entry <name>] [--field <name>]   prints "available" when exactly one entry matches
  lookup --list-stores                                       prints the path of the selected store
  save --apply <entry>                                       reads the entry (JSON) from a private standard input
Pass a value to an operation in its environment variable (references/credentials-precheck.md, 4.2).`

const validName = x => typeof x === 'string' && /^[A-Za-z0-9._-]+$/.test(x)
const validDomain = x => typeof x === 'string' && /^[a-z0-9.-]+$/i.test(x) && !x.includes('..')
const validValue = x => typeof x === 'string' && !!x.trim() && !/[\x00-\x1f]/.test(x)
const object = x => !!x && typeof x === 'object' && !Array.isArray(x)

function run() {
  const [cmd, ...args] = process.argv.slice(2)
  const { values, positionals } = parseArgs({ args, allowPositionals: true, options: {
    domain: { type: 'string' }, entry: { type: 'string' }, field: { type: 'string' },
    'list-stores': { type: 'boolean' }, apply: { type: 'boolean' }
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
    console.log('available')
    return
  }
  // process.stdin に触れると、標準入力が待たない読み方に変わり、渡す側が遅いときに読めない。端末かどうかは、isatty で見る。
  check(cmd === 'save' && values.apply && Object.keys(values).length === 1 &&
    positionals.length === 1 && validName(positionals[0]) && !isatty(0))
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

try { run() } catch (error) {
  const misused = error.code?.startsWith('ERR_PARSE_ARGS_')
  console.error(misused ? usage : 'Unavailable or invalid store, entry or operation. No value displayed.')
  process.exitCode = misused ? 2 : 1
}
