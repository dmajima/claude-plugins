// One Git root: paths that stay below it and pass through no link, and git started outside it.
import { execFileSync, spawnSync } from 'node:child_process'
import { createHash, randomUUID } from 'node:crypto'
import { lstatSync, mkdirSync, readFileSync, realpathSync, renameSync, unlinkSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
// Windows searches a bare command name in the working directory before PATH unless this is set in the
// spawning process. git also starts in this folder and is given the project with -C, so a program placed
// in the project never runs in its place. fsmonitor could name another one, and nothing here needs it.
process.env.NoDefaultCurrentDirectoryInExePath = '1'
// What a partial clone lacks, Git would get without asking from the place that the settings of the project name, and
// such a place can be a command. So nothing goes to the network here, not even for a check. Its messages come in
// English, so that a line that reports an error can be told.
const offline = { GIT_ALLOW_PROTOCOL: 'none', GIT_NO_LAZY_FETCH: '1', GIT_TERMINAL_PROMPT: '0' }
const settings = until => ({ cwd: here, windowsHide: true, maxBuffer: 64 * 1024 * 1024, env: { ...process.env, LC_ALL: 'C', ...offline },
  ...(until && { timeout: Math.max(1, until - Date.now()), killSignal: 'SIGKILL' }) })

export const sha256 = data => createHash('sha256').update(data).digest('hex')
const utf8 = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true })
// A name can hold a line break, and what is said about it stays one line.
export function assert(test, message) {
  if (!test) throw Error(message.replace(/[\r\n]/g, '?'))
}

// Names and texts come from the project. What neither a person nor a terminal shows, though a model reads it, is
// spelled out in JSON, where the value stays the same, and stands as a question mark in a line for a person.
const unseen = /[\p{Cc}\p{Cf}\p{Zl}\p{Zp}\p{Default_Ignorable_Code_Point}]/gu
export const toJson = value => JSON.stringify(value).replace(unseen, text => Array.from({ length: text.length },
  (_, i) => '\\u' + text.charCodeAt(i).toString(16).padStart(4, '0')).join(''))
export const visible = text => String(text).split(/\r?\n/).map(line => line.replace(unseen, '?')).join('\n')

// until is the time (as in Date.now()) at which Git has to be done, for a caller that must not keep anybody waiting.
export function gitAt(dir, until) {
  const git = (...args) => execFileSync('git', ['-C', dir, '-c', 'core.fsmonitor=false', ...args],
    { ...settings(until), encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] }).trim()
  // The bytes that git prints for a list given on its standard input.
  git.feed = (input, ...args) => execFileSync('git', ['-C', dir, '-c', 'core.fsmonitor=false', ...args],
    { ...settings(until), input: Buffer.from(input), stdio: ['pipe', 'pipe', 'pipe'] })
  // For the questions that git answers with its exit code.
  git.ask = (input, ...args) => spawnSync('git', ['-C', dir, '-c', 'core.fsmonitor=false', ...args],
    { ...settings(until), encoding: 'utf8', input, stdio: ['pipe', 'pipe', 'pipe'] })
  // For long work between two questions, which has to be done by then as well.
  git.inTime = () => { if (until && Date.now() > until) throw Object.assign(Error('No time is left'), { code: 'ETIMEDOUT' }) }
  return git
}

export function openFiles(root) {
  // Every level is looked at, so that neither a link nor another spelling of a name is followed.
  function inside(file) {
    let path = root
    for (const part of file.split('/')) {
      assert(part && !['.', '..'].includes(part) && !/[:\\\0]/.test(part), 'Invalid path')
      path = join(path, part)
      const info = lstatSync(path, { throwIfNoEntry: false })
      if (info) assert(!info.isSymbolicLink() && realpathSync.native(path) === path, 'Unexpected link: ' + file)
    }
    return path
  }
  const stat = file => lstatSync(inside(file), { throwIfNoEntry: false })
  function bytes(file, limit = Infinity) {
    const path = inside(file)
    const info = lstatSync(path, { throwIfNoEntry: false })
    if (!info) return null
    assert(info.isFile() && info.nlink === 1, 'Expected a regular file: ' + file)
    assert(info.size <= limit, 'File too large: ' + file)
    return readFileSync(path)
  }
  function read(file, limit) {
    const data = bytes(file, limit)
    return data === null ? null : utf8.decode(data)
  }
  // Writes the text while the file still holds the one that was read (null when there was none). The draft
  // of a conflict stays for review, unless it can be made again.
  function replace(file, old, text, keep = true) {
    mkdirSync(dirname(inside(file)), { recursive: true })
    const path = inside(file)
    if (old === null) return writeFileSync(path, text, { flag: 'wx' })
    const draft = path + '.' + randomUUID() + '.draft'
    writeFileSync(draft, text, { flag: 'wx', mode: lstatSync(path).mode })
    try {
      assert(read(file) === old, 'Concurrent edit' + (keep ? ', retained draft: ' + draft : ': ' + file))
      renameSync(draft, path)
    } catch (error) {
      if (!keep) try { unlinkSync(draft) } catch {} // What went wrong first is what has to be said.
      throw error
    }
  }
  // Whether the file is gone. Another program that looks at it, such as a virus scanner, can hold it for a moment.
  function takeAway(path) {
    for (let tries = 1; ; tries++) {
      try { unlinkSync(path); return true } catch (error) {
        if (error.code === 'ENOENT') return true
        if (tries > 5) return false
      }
      Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 100)
    }
  }
  // Does the work while the lock file is there, so that no other process does the same. Two that both read before
  // either wrote would each report a change that the other takes back. A file that cannot be taken away again undoes
  // nothing of the work: stuck is told.
  function exclusive(file, work, stuck) {
    const path = inside(file)
    mkdirSync(dirname(path), { recursive: true })
    try { writeFileSync(path, process.pid + '\n', { flag: 'wx' }) } catch (error) {
      assert(error.code !== 'EEXIST', 'Locked: ' + file)
      throw error
    }
    try { return work() } finally { if (!takeAway(path)) stuck(file) }
  }
  return { root, inside, stat, bytes, read, replace, exclusive }
}
