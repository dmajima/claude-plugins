// Explicit Claude Code migration rehearsal only. No hook, fallback discovery or apply mode.
import { spawnSync } from 'node:child_process'
import { lstatSync, readFileSync, readdirSync, realpathSync } from 'node:fs'
import { isAbsolute, join, resolve } from 'node:path'
import { parseArgs } from 'node:util'

// As in project-files.mjs: a program placed in the project never runs in place of git.
process.env.NoDefaultCurrentDirectoryInExePath = '1'

class Hold extends Error {}
function check(ok, message) {
  if (!ok) throw new Hold(message)
}

function preview() {
  const { positionals, values: args, tokens } = parseArgs({ allowPositionals: true, tokens: true,
    options: { root: { type: 'string' }, legacy: { type: 'string' }, task: { type: 'string' },
      artifact: { type: 'string', multiple: true, default: [] } } })
  const [kind] = positionals
  const work = kind === 'work'
  for (const key of ['root', 'legacy', 'task']) {
    check(tokens.filter(t => t.name === key).length <= 1, 'Duplicate option')
  }
  check(positionals.length === 1 && (work || kind === 'harness'), 'Specify harness or work')
  check(args.legacy === (work ? '.claude/.local/work' : '.claude'), 'Specify the matching legacy path')
  check(work ? /^\d{8}_\d{2}_[\p{L}\p{N}][\p{L}\p{N}._-]{0,79}$/u.test(args.task ?? '')
    : args.task === undefined && !args.artifact.length, 'Review task selection')
  check(args.root && isAbsolute(args.root), 'Specify an absolute Git root')
  const root = resolve(args.root)
  check(root === realpathSync.native(root), 'Unexpected root alias or link')

  // Ignore inherited Git redirections, optional index writes, lazy fetches and fsmonitor.
  const env = { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot,
    GIT_CONFIG_NOSYSTEM: '1', GIT_CONFIG_GLOBAL: process.platform === 'win32' ? 'NUL' : '/dev/null',
    GIT_OPTIONAL_LOCKS: '0', GIT_NO_LAZY_FETCH: '1', GIT_ALLOW_PROTOCOL: 'none', GIT_NO_REPLACE_OBJECTS: '1' }
  const gitAsk = (...params) => spawnSync('git', ['-C', root, '-c', 'core.fsmonitor=false', ...params],
    { cwd: import.meta.dirname, encoding: 'utf8', env, windowsHide: true })
  function git(...params) {
    const result = gitAsk(...params)
    check(result.status === 0, 'Git check failed: ' + params[0])
    return result.stdout.trimEnd()
  }
  check(realpathSync.native(git('rev-parse', '--show-toplevel')) === root, 'Expected the Git root')
  const branch = git('branch', '--show-current')
  const head = git('rev-parse', '--verify', 'HEAD^{commit}')
  check(branch, 'Detached HEAD')
  check(!git('ls-files', '--', '.claude/.local', '.agent/.local'), 'Tracked local data')
  check(!git('status', '--porcelain=v1', '-z'), 'Uncommitted changes')
  const report = { preview: true, kind, head, files: [], holds: [] }
  function inspect(relative, directory = false) {
    let path = root
    let stat
    for (const part of relative.split('/')) {
      check(part && !/[\\:\x00-\x1f<>|"*?]|[. ]$/.test(part) &&
        !/^(con|prn|aux|nul|com\d|lpt\d)(\.|$)/i.test(part), 'Unsafe relative path')
      path = join(path, part)
      stat = lstatSync(path, { throwIfNoEntry: false })
      if (stat) check(!stat.isSymbolicLink() && realpathSync.native(path) === path, 'Linked path: ' + relative)
    }
    if (stat) check(directory ? stat.isDirectory() : stat.isFile() && stat.nlink === 1,
      'Unexpected type or hard link: ' + relative)
    return stat
  }
  function read(path) {
    check(inspect(path), 'Missing file: ' + path)
    return readFileSync(join(root, path))
  }
  const decode = bytes => new TextDecoder('utf-8', { fatal: true }).decode(bytes)
  function ancestor(sha) {
    check(typeof sha === 'string' && /^[a-f0-9]{40}$/i.test(sha) && git('cat-file', '-t', sha) === 'commit',
      'Invalid baseline')
    git('merge-base', '--is-ancestor', sha, head)
    return sha
  }
  const targets = new Set()
  function compare(from, to) {
    const key = to.toLowerCase()
    check(!targets.has(key), 'Duplicate destination: ' + to)
    targets.add(key)
    const source = inspect(from)
    check(source, 'Missing file: ' + from)
    const target = inspect(to)
    const status = !target ? 'add' : read(from).equals(read(to)) ? 'same' : 'conflict'
    report.files.push({ from, to, status, sourceTime: source.mtime, targetTime: target?.mtime })
    if (status === 'conflict') report.holds.push(to)
    if (work && target && source.mtimeMs !== target.mtimeMs) report.holds.push('Modified time: ' + to)
  }

  inspect('.agent/.local', true)
  const ignore = inspect('.gitignore') && decode(read('.gitignore')).split(/\r?\n/)
  if (!ignore?.includes('/.agent/.local/')) report.holds.push('Missing /.agent/.local/ rule')
  else git('check-ignore', '--no-index', '-q', '--', '.agent/.local/')
  if (work) {
    const source = args.legacy + '/' + args.task
    const target = '.agent/.local/work/' + args.task
    check(inspect(source, true), 'Missing task')
    git('check-ignore', '--no-index', '-q', '--', '.claude/.local/')
    const exists = inspect(target, true)
    const selected = ['progress.md', ...args.artifact]
    for (const file of selected) {
      check(!file.split('/').some(p => p.startsWith('.')) &&
        /\.(md|html|pdf|docx|pptx|xlsx|png|jpe?g)$/i.test(file), 'Review artifact selection')
      compare(source + '/' + file, target + '/' + file)
    }
    for (const folder of exists ? [source, target] : [source]) {
      const names = readdirSync(join(root, folder))
      check(!names.some(n => /\.(lock|draft)$/i.test(n)), 'Lock or pending draft: ' + folder)
    }
    if (exists && report.files.some(f => f.status === 'add')) report.holds.push('Existing task: ' + target)
    const text = decode(read(source + '/progress.md'))
    const status = [...text.matchAll(/^- 状態([^\r\n]*)/gm)].at(-1)
    check(status?.[1].trim() === '引き継ぎ待ち', 'Active or unknown task: ' + args.task)
    const meta = [...text.matchAll(/^(?:- )?(?:対象ブランチ／基準コミット|対象)[ 　]+(\S+) \/ (?:基準コミット )?([a-f0-9]{40})\s*$/gm)]
    check(meta.length === 1 && meta[0][1] === branch, 'Review task branch and baseline')
    report.baseline = ancestor(meta[0][2])
    for (const [, link] of text.matchAll(/\]\(([^)\r\n]+)\)/g)) {
      if (!link.startsWith('#')) check(selected.includes(decodeURIComponent(link.split('#')[0])),
        'Unselected or unsafe progress link')
    }
  } else {
    const refs = '.claude/references'
    const state = refs + '/.sync-state.json'
    const files = git('ls-files', '-z', '--', '.claude/CLAUDE.md', refs).split('\0').filter(Boolean)
    check(files.includes(state), 'Missing tracked sync state')
    const data = JSON.parse(decode(read(state)))
    report.baseline = ancestor(data.last_synced_commit)
    report.threshold = data.threshold_commits
    check(Number.isInteger(report.threshold) && report.threshold > 0 && report.threshold < 1e9, 'Invalid threshold')
    report.entries = ['CLAUDE.md', 'AGENTS.md'].filter(file => inspect(file))
    for (const file of files) {
      check(file === state || file.endsWith('.md'), 'Review non-document: ' + file)
      const dest = file === '.claude/CLAUDE.md' ? '.agent/project.md'
        : file.replace(refs, '.agent/references').replace(/\/CLAUDE\.md$/, '/README.md')
      compare(file, dest)
    }
    check(!git('ls-files', '-i', '-c', '-o', '--exclude-standard', '--', refs, '.agent/references',
      '.agent/project.md', '.claude/CLAUDE.md'), 'Ignored harness files')
    const ignored = gitAsk('check-ignore', '--no-index', '--', ...report.files.map(f => f.to))
    check(ignored.status === 1, 'Ignored destination or invalid ignore rules')
  }
  check(git('rev-parse', 'HEAD') === head, 'HEAD changed')
  return report
}

try {
  const report = preview()
  console.log(JSON.stringify(report))
  if (report.holds.length) process.exitCode = 1
} catch (error) {
  console.error(error instanceof Hold ? error.message : 'Review options, paths and source format')
  process.exitCode = 1
}
