// The sample projects of specimens/projects/ as Git repositories, and the plugin versions that made them.
// Everything is written below one new sandbox folder. No network, and none of the user's settings.
//
// workspace(prefix) returns { home, env, project, previous }.
//   prefix     Start of the name of the sandbox folder, for example 'compat-'.
//   home       The sandbox folder. It is HOME for every child process, and home/temp is their temporary folder.
//   env        The environment for child processes, without the Git settings of the user and the system.
//
// project(name, { layers, local, folder }) puts a sample together at home/<folder> and returns the project.
//   name       'harness-only', 'design-only', 'both' or 'none'.
//   layers     How many of its commits to make: 1 for the product code alone, 0 for none. All by default.
//   local      Whether to add the task folder with the progress and the saved revisions, which Git ignores.
//              By default it is added after the last commit.
//   folder     '検証 <name>' by default, so that every path has Japanese letters and a space.
// The project has:
//   name, root Its name and its absolute path.
//   commits    The SHA of each commit made. The first one is the baseline of the harness.
//   task       The ID of the task folder, or undefined.
//   saved      The saved revisions, { screen, revision, folder, sha256, hashes }. The values are those of the sender.
//   git(...args)           Runs git in the project and returns the output.
//   commit(message, paths) Commits every change, or only those below the given paths, with a fixed name and time, and
//                          returns the SHA.
//   read(path)             The bytes of a file.
//   write(path, content)   Writes a file, and its folders where they are missing.
//   files()                { path: SHA-256 } of every file, '' for a folder. Compare it before and after a call.
//   altered(changes, use)  Makes changes, { path: content } or { path: null } to remove a file or folder, returns
//                          what use() returns, and puts everything back, after a promise has settled as well.
//
// previous(name) returns the folder of a plugin as the commit that made the samples has it, for example to try
// a rollback. It needs that commit in the history of this repository.
//   name       'project-harness' or 'design-bridge'.
import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { existsSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from 'node:fs'
import { dirname, join, relative } from 'node:path'
import { repo, sandbox, specimens } from './place.mjs'

export const samples = join(specimens, 'projects')
export const { made, projects } = JSON.parse(readFileSync(join(samples, 'expected.json'), 'utf8'))
export const digest = bytes => createHash('sha256').update(bytes).digest('hex')

// Git, Claude Code and Codex act on these names inside this repository, so the samples store them under others.
const names = { 'gitignore.txt': '.gitignore', 'AGENTS.txt': 'AGENTS.md', 'CLAUDE.txt': 'CLAUDE.md' }
const placed = path => names[path] ?? path.replace(/^agent\//, '.agent/')
const author = { GIT_AUTHOR_NAME: 'Sample', GIT_AUTHOR_EMAIL: 'sample@example.invalid',
  GIT_COMMITTER_NAME: 'Sample', GIT_COMMITTER_EMAIL: 'sample@example.invalid' }

// Every file and folder below a folder, with forward slashes.
function walk(folder) {
  return readdirSync(folder, { recursive: true, withFileTypes: true }).map(entry => ({
    path: relative(folder, join(entry.parentPath, entry.name)).replaceAll('\\', '/'), directory: entry.isDirectory()
  }))
}
export const list = folder => walk(folder).filter(entry => !entry.directory).map(entry => entry.path).sort()

export function workspace(prefix) {
  const home = sandbox(prefix)
  const temp = join(home, 'temp')
  mkdirSync(temp)
  const env = { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, HOME: home, USERPROFILE: home,
    TEMP: temp, TMP: temp, TMPDIR: temp, LANG: 'C.UTF-8', GIT_CONFIG_NOSYSTEM: '1' }

  function project(name, { layers, local, folder = '検証 ' + name } = {}) {
    const sample = projects[name]
    assert.ok(sample, 'Unknown sample: ' + name)
    const root = join(home, folder)
    const run = (extra, ...args) => execFileSync('git', ['-c', 'core.hooksPath=disabled', '-c', 'core.autocrlf=false', '-c', 'maintenance.auto=false', '-c', 'gc.auto=0',
      '-c', 'core.fileMode=false', ...args], { cwd: root, env: { ...env, ...extra }, encoding: 'utf8', windowsHide: true }).trim()
    const git = (...args) => run({}, ...args)
    const read = path => readFileSync(join(root, path))
    function write(path, content) {
      mkdirSync(dirname(join(root, path)), { recursive: true })
      writeFileSync(join(root, path), content)
    }
    const remove = path => rmSync(join(root, path), { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })

    // The name and the time of a commit are fixed, so equal contents give an equal SHA.
    const seconds = date => Date.parse(date) / 1000
    let last = seconds(sample.commits[0].date)
    function commit(message, paths = ['.'], at = last + 60) {
      last = at
      const time = '@' + at + ' +0900'
      git('add', '--all', '--', ...paths)
      run({ ...author, GIT_AUTHOR_DATE: time, GIT_COMMITTER_DATE: time }, 'commit', '-q', '-m', message)
      return git('rev-parse', 'HEAD')
    }

    // The index and the objects are left out. Git writes them on its own.
    const files = () => Object.fromEntries(walk(root).filter(({ path }) => !/^\.git\/(index|objects)(\/|$)/.test(path))
      .map(({ path, directory }) => [path, directory ? '' : digest(read(path))]))

    // Remembers a path, and returns what puts it back.
    function remember(path) {
      const parts = path.split('/').map((_, i, all) => all.slice(0, i + 1).join('/'))
      const missing = parts.find(part => !existsSync(join(root, part)))
      const kept = missing ? [] : statSync(join(root, path)).isDirectory() ?
        list(join(root, path)).map(file => path + '/' + file) : [path]
      const contents = kept.map(file => [file, read(file)])
      return () => {
        remove(missing ?? path)
        for (const [file, bytes] of contents) write(file, bytes)
      }
    }
    function altered(changes, use) {
      const undo = []
      const restore = () => { for (const back of undo) back() }
      let result
      try {
        for (const [path, content] of Object.entries(changes)) {
          undo.unshift(remember(path))
          remove(path)
          if (content !== null) write(path, content)
        }
        result = use()
      } catch (error) {
        restore()
        throw error
      }
      if (result instanceof Promise) return result.finally(restore)
      restore()
      return result
    }

    mkdirSync(root)
    git('init', '-q', '--object-format=sha1', '--template=', '-b', 'main')
    const commits = sample.commits.slice(0, layers).map(({ layer, date, sha }) => {
      const stored = join(samples, name, layer)
      for (const file of list(stored)) write(placed(file), readFileSync(join(stored, file)))
      assert.equal(commit(layer, ['.'], seconds(date)), sha, `${name}/${layer} is not what was recorded`)
      return sha
    })
    if (sample.task && (local ?? commits.length === sample.commits.length)) {
      const stored = join(samples, name, 'local')
      assert.deepEqual(list(stored), Object.keys(sample.local).sort())
      for (const [file, sha256] of Object.entries(sample.local)) {
        const bytes = readFileSync(join(stored, file))
        assert.equal(digest(bytes), sha256, `${name}/local/${file} is not what was recorded`)
        write(`.agent/.local/work/${sample.task}/${file}`, bytes)
      }
    }
    return { name, root, commits, task: sample.task, saved: sample.saved ?? [], git, commit, read, write, files, altered }
  }

  function previous(name) {
    const target = join(home, 'previous')
    const plugin = join(target, 'plugins', name)
    if (existsSync(plugin)) return plugin
    // A partial clone would fetch what it lacks.
    const options = { cwd: repo, env: { ...env, GIT_ALLOW_PROTOCOL: 'none' }, maxBuffer: 64 * 1024 * 1024, windowsHide: true }
    assert.equal(spawnSync('git', ['cat-file', '-e', made.commit + '^{commit}'], options).status, 0,
      'Fetch the whole history first: the commit that made the samples is missing, ' + made.commit)
    const input = execFileSync('git', ['archive', made.commit, 'plugins/' + name], options)
    mkdirSync(target, { recursive: true })
    execFileSync('tar', ['-xf', '-'], { cwd: target, env, input, windowsHide: true })
    assert.equal(JSON.parse(readFileSync(join(plugin, '.claude-plugin/plugin.json'), 'utf8')).version, made.plugins[name])
    return plugin
  }

  return { home, env, project, previous }
}
