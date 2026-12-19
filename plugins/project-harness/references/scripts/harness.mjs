// The Git baseline belongs to the project, not to an individual task or session.
import { execFileSync, spawnSync } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { lstatSync, mkdirSync, readFileSync, readdirSync, realpathSync, renameSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { parseArgs } from 'node:util'

const project = '.agent/project.md'
const refs = '.agent/references'
const state = refs + '/.sync-state.json'
const folders = {
  specs: '仕様', 'system-designs': '詳細設計', flows: '画面と操作',
  environments: '検証環境', conventions: '開発規約', architecture: '構成', decisions: '設計判断'
}
const entrances = { claude: 'CLAUDE.md', codex: 'AGENTS.md' }
const links = { claude: '@.agent/project.md', codex: '開始時は [共通索引](.agent/project.md) を読む。' }
const utf8 = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true })
const assert = (test, message) => { if (!test) throw Error(message) }

function run() {
  const { values, positionals } = parseArgs({
    allowPositionals: true,
    options: { root: { type: 'string' }, host: { type: 'string' }, apply: { type: 'boolean' }, threshold: { type: 'string' } }
  })
  const [command] = positionals
  const init = command === 'init'
  assert(positionals.length === 1 && (init || command === 'check'), 'Expected init or check')
  assert(init || !values.apply, 'check is read only')
  assert(values.threshold === undefined || (init && /^[1-9]\d{0,8}$/.test(values.threshold)),
    'Specify --threshold 1..999999999 only when initialising')
  const hosts = values.host === 'both' ? Object.keys(entrances) : values.host ? [values.host] : []
  assert((!init || hosts.length) && hosts.every(h => Object.hasOwn(entrances, h)), 'Specify --host codex|claude|both')
  const gitAt = (cwd, ...args) => execFileSync('git', args, {
    cwd, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'], windowsHide: true
  }).trim()
  const root = resolve(values.root ?? gitAt(process.cwd(), 'rev-parse', '--show-toplevel'))
  assert(root === realpathSync.native(root), 'Unexpected root link or alias')
  const git = (...args) => gitAt(root, ...args)
  assert(realpathSync.native(git('rev-parse', '--show-toplevel')) === root, 'Expected the Git worktree root')
  const head = git('rev-parse', '--verify', 'HEAD^{commit}')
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
  function read(file) {
    const path = inside(file)
    const stat = lstatSync(path, { throwIfNoEntry: false })
    if (!stat) return null
    assert(stat.isFile() && stat.nlink === 1, 'Expected a regular file: ' + file)
    return utf8.decode(readFileSync(path))
  }
  function ignored(paths, expected) {
    const { status, stdout } = spawnSync('git', ['check-ignore', '--no-index', '--', ...paths], { cwd: root, encoding: 'utf8' })
    assert(status === (expected ? 0 : 1), 'Review ignore rules: ' + (stdout?.trim() || paths.join(', ')))
  }
  const changes = new Map()
  function append(file, text) {
    const old = read(file)
    const eol = old?.includes('\r\n') ? '\r\n' : '\n'
    const prefix = old && !old.endsWith('\n') ? old + eol : old ?? ''
    changes.set(file, { old, text: prefix + text.replaceAll('\n', eol) })
  }
  const ignore = read('.gitignore') ?? ''
  const local = '.agent/.local/'
  inside('.agent/.local')
  assert(!git('ls-files', '--', '.agent/.local/'), 'Tracked local data')
  if (!ignore.split(/\r?\n/).includes('/.agent/.local/')) {
    assert(init, 'Missing /.agent/.local/ rule')
    append('.gitignore', '/.agent/.local/\n')
  } else ignored([local], true)

  const original = read(state)
  const files = new Map([
    [project, '# プロジェクト索引\n\n[仕様・規約の一覧](references/README.md) を確認する。\n' +
      '作業は `.agent/.local/work/` 内の同じタスクで引き継ぎ、再開時は `progress.md` と成果物を照合する。\n'],
    [refs + '/README.md', '# 仕様と規約\n\n' +
      Object.entries(folders).map(([dir, title]) => `- [${title}](${dir}/README.md)`).join('\n') +
      '\n- [用語集](glossary.md)\n\n文書の追加・更新時には各階層の索引も更新する。\n\n再開時は同じタスクの進捗と成果物を確認する。進捗の更新前は排他中に SHA-256 を再照合し、競合時は上書きしない。\n'],
    [refs + '/glossary.md', `---\ntitle: 用語集\nsources: []\nupdated: ${new Date().toISOString().slice(0, 10)}\n---\n\n# 用語集\n`]
  ])
  for (const [dir, title] of Object.entries(folders)) files.set(`${refs}/${dir}/README.md`, `# ${title}\n`)
  if (original === null) {
    assert(init, 'Missing sync state')
    // A missing marker on an existing harness must never skip unsynchronised changes.
    assert(read(project) === null && !lstatSync(inside(refs), { throwIfNoEntry: false }),
      'Existing harness without a baseline: audit before initialisation')
    const now = new Date().toISOString()
    files.set(state, JSON.stringify({
      harness_spec_version: '2.0', last_synced_commit: head,
      initialized_at: now, last_synced_at: now, threshold_commits: Number(values.threshold ?? 10)
    }, null, 2) + '\n')
    for (const [file, text] of files) changes.set(file, { old: null, text })
  } else {
    for (const file of files.keys()) assert(read(file)?.trim(), 'Incomplete harness: ' + file)
    assert(read(project).includes('references/README.md'), 'Missing references index link')
    for (const dir of Object.keys(folders)) {
      assert(read(refs + '/README.md').includes(dir + '/README.md'), 'Missing index entry: ' + dir)
    }
    function verifyIndex(path) {
      const index = read(path + '/README.md')
      assert(index, 'Missing index: ' + path)
      for (const entry of readdirSync(inside(path), { withFileTypes: true })) {
        inside(path + '/' + entry.name)
        if (entry.isDirectory() && entry.name !== 'archive') verifyIndex(path + '/' + entry.name)
        if (entry.name !== 'README.md' && entry.name.endsWith('.md')) {
          assert(index.includes(entry.name), 'Unindexed document: ' + entry.name)
        }
      }
    }
    verifyIndex(refs)
  }
  ignored([...new Set([...files.keys(), state, ...hosts.map(h => entrances[h])])], false)
  assert(!git('ls-files', '-i', '-c', '-o', '--exclude-standard', '--', refs), 'Ignored reference')
  for (const host of hosts) {
    const file = entrances[host]
    const text = read(file) ?? ''
    const linked = host === 'claude' ? /^@\.agent\/project\.md\s*$/m.test(text) : text.includes('](.agent/project.md)')
    if (!linked) {
      assert(init, 'Missing project link: ' + file)
      append(file, links[host] + '\n')
    }
  }
  const data = JSON.parse((original ?? changes.get(state).text).replace(/^\uFEFF/, ''))
  const { last_synced_commit: baseline, threshold_commits: threshold } = data
  assert(data.harness_spec_version === '2.0', 'Review harness version before migration')
  assert(typeof baseline === 'string' && /^[a-f0-9]{40}$/i.test(baseline), 'Invalid sync SHA')
  assert(values.threshold === undefined || threshold === Number(values.threshold),
    'Do not replace an existing threshold during initialisation')
  assert(Number.isInteger(threshold) && threshold > 0 && threshold < 1e9, 'Invalid threshold')
  assert(spawnSync('git', ['merge-base', '--is-ancestor', baseline, head], { cwd: root }).status === 0,
    'Unreachable baseline: audit before changing sync state')
  // Keep exclusions in sync with hooks/freshness_check.sh. No legacy files are opened.
  const drift = Number(git('rev-list', '--count', baseline + '..' + head, '--', '.', ':(exclude).agent',
    ':(exclude).claude/references', ':(exclude).claude/CLAUDE.md', ':(exclude)AGENTS.md',
    ':(exclude)CLAUDE.md', ':(exclude).gitignore'))
  if (values.apply) {
    assert(git('rev-parse', 'HEAD') === head, 'HEAD changed')
    for (const [file, { old, text }] of changes) {
      const path = inside(file)
      mkdirSync(dirname(path), { recursive: true })
      if (old === null) writeFileSync(path, text, { flag: 'wx' })
      else {
        const draft = path + '.' + randomUUID() + '.draft'
        writeFileSync(draft, text, { flag: 'wx', mode: lstatSync(path).mode })
        assert(read(file) === old, 'Concurrent edit, retained draft: ' + draft)
        renameSync(draft, path)
      }
    }
    ignored([local], true)
  }
  return { mode: init ? values.apply ? 'apply' : 'preview' : 'check',
    files: [...changes.keys()], baseline, head, drift, threshold, stale: drift >= threshold }
}

try { console.log(JSON.stringify(run())) } catch (error) {
  console.error(error.message)
  process.exitCode = 1
}
