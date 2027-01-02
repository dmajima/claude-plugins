// The Git baseline belongs to the project, not to an individual task or session.
import { readdirSync, realpathSync } from 'node:fs'
import { resolve } from 'node:path'
import { parseArgs } from 'node:util'
import { assert, gitAt, openFiles, toJson, visible } from './project-files.mjs'
import { countProduct, splitChanges } from './screens/drift.mjs'
import { describe, ignoredBy, inspect, summary } from './screens/inspect.mjs'
import { registryFile } from './screens/registry.mjs'
import { checkBaseline, parseState, specVersion, stateFile as state } from './sync-state.mjs'

// The history can be such that Git never ends. Five minutes are far more than any other one takes.
const patience = 5 * 60 * 1000
const project = '.agent/project.md'
const refs = '.agent/references'
// The folders that every harness has. The optional ones (requirements/ and design/) are not listed.
const folders = {
  specs: '仕様', 'system-designs': '詳細設計', flows: '画面と操作',
  environments: '検証環境', conventions: '開発規約', architecture: '構成', decisions: '設計判断'
}
const entrances = { claude: 'CLAUDE.md', codex: 'AGENTS.md' }
const links = { claude: '@.agent/project.md', codex: '開始時は [共通索引](.agent/project.md) を読む。' }

function run() {
  const { values, positionals } = parseArgs({
    allowPositionals: true,
    options: { root: { type: 'string' }, host: { type: 'string' }, apply: { type: 'boolean' }, threshold: { type: 'string' },
      gitignore: { type: 'string' } }
  })
  const [command] = positionals
  const init = command === 'init'
  assert(positionals.length === 1 && ['init', 'check', 'changes'].includes(command), 'Expected init, check or changes')
  assert(init || !values.apply, command + ' is read only')
  assert(values.threshold === undefined || (init && /^[1-9]\d{0,8}$/.test(values.threshold)),
    'Specify --threshold 1..999999999 only when initialising')
  assert(values.gitignore === undefined || (init && ['add', 'skip'].includes(values.gitignore)),
    'Specify --gitignore add|skip only when initialising')
  const hosts = values.host === 'both' ? Object.keys(entrances) : values.host ? [values.host] : []
  assert((!init || hosts.length) && hosts.every(h => Object.hasOwn(entrances, h)), 'Specify --host codex|claude|both')
  const root = resolve(values.root ?? gitAt(process.cwd())('rev-parse', '--show-toplevel'))
  assert(root === realpathSync.native(root), 'Unexpected root link or alias')
  const git = gitAt(root)
  assert(realpathSync.native(git('rev-parse', '--show-toplevel')) === root, 'Expected the Git worktree root')
  const head = git('rev-parse', '--verify', 'HEAD^{commit}')
  const files = openFiles(root)
  const { inside, read } = files
  function shared(paths) {
    const { status, stdout } = git.ask('', 'check-ignore', '--no-index', '--', ...paths)
    assert(status === 1, 'Review ignore rules: ' + (stdout?.trim().replaceAll('\n', ', ') || paths.join(', ')))
  }
  const changes = new Map()
  function append(file, text) {
    const old = read(file)
    const eol = old?.includes('\r\n') ? '\r\n' : '\n'
    const prefix = old && !old.endsWith('\n') ? old + eol : old ?? ''
    changes.set(file, { old, text: prefix + text.replaceAll('\n', eol) })
  }
  const ignore = read('.gitignore') ?? ''
  inside('.agent/.local')
  // Git can fail to read a part of the index, say so and still end with 0. Such a list is no answer.
  const tracked = git.ask('', 'ls-files', '--', '.agent/.local/')
  assert(tracked.status === 0 && !/^(?:error|fatal|BUG): /m.test(tracked.stderr), 'Git cannot list what it tracks in .agent/.local/')
  assert(!tracked.stdout, 'Tracked local data')
  // That Git does not ignore the local data stops nothing. The answer says so, and the skill asks the user. A project
  // can take back the rule for a part of the folder, so the question is about the two folders that are written to, and
  // about files in them: a line of spaces, or an empty one with CRLF, matches any path that ends with a slash. Git does
  // not look past a link on the way; then the folder as a whole answers.
  function covered(line, ...more) {
    const ignored = (...places) => {
      const { status, stdout } = git.ask('', 'check-ignore', ...more, '--no-index', '--', ...places.map(place => '.agent/.local/' + place))
      return [0, 1].includes(status) ? stdout.split('\n').filter(one => line.test(one)).length === places.length : undefined
    }
    const task = ['', 'progress.md', 'inputs/x', 'workspace/x'].map(name => 'work/20260101_01_x/' + name)
    const answer = ignored('work/', ...task, 'plugins/', 'plugins/x/x') ?? ignored('', 'x')
    assert(answer !== undefined, 'Git cannot tell whether .agent/.local/ is ignored')
    return answer
  }
  const exclusion = () => !covered(/./) && { ignored: false }
  // The harness is shared through Git. So init plans the rule unless a .gitignore that everybody gets covers the folder.
  // .git/info/exclude, the settings of one user and a .gitignore inside the folder, where nothing may be tracked, work in
  // this clone alone. With -v each line starts with the file, the number and the text of the rule that decides, and a
  // text that starts with ! takes a rule back.
  const ours = /^(?:\.agent\/)?\.gitignore:\d+:(?!!)/
  if (init && !ignore.split(/\r?\n/).includes('/.agent/.local/') && (values.gitignore === 'add' || (values.gitignore !== 'skip' && !covered(ours, '-v')))) {
    append('.gitignore', '/.agent/.local/\n')
  }

  const original = read(state)
  const documents = new Map([
    [project, '# プロジェクト索引\n\n[仕様・規約の一覧](references/README.md) を確認する。\n' +
      '作業は `.agent/.local/work/` 内の同じタスクで引き継ぎ、再開時は `progress.md` と成果物を照合する。\n'],
    [refs + '/README.md', '# 仕様と規約\n\n' +
      Object.entries(folders).map(([dir, title]) => `- [${title}](${dir}/README.md)`).join('\n') +
      '\n- [用語集](glossary.md)\n\n文書の追加・更新時には各階層の索引も更新する。\n\n再開時は同じタスクの進捗と成果物を確認する。進捗の更新前は排他中に SHA-256 を再照合し、競合時は上書きしない。\n'],
    [refs + '/glossary.md', `---\ntitle: 用語集\nsources: []\nupdated: ${new Date().toISOString().slice(0, 10)}\n---\n\n# 用語集\n`]
  ])
  for (const [dir, title] of Object.entries(folders)) documents.set(`${refs}/${dir}/README.md`, `# ${title}\n`)
  if (original === null) {
    assert(init, 'Missing sync state')
    // A missing marker on an existing harness must never skip unsynchronised changes.
    assert(read(project) === null && !files.stat(refs),
      'Existing harness without a baseline: audit before initialisation')
    const now = new Date().toISOString()
    documents.set(state, JSON.stringify({
      harness_spec_version: specVersion, last_synced_commit: head,
      initialized_at: now, last_synced_at: now, threshold_commits: Number(values.threshold ?? 10)
    }, null, 2) + '\n')
    for (const [file, text] of documents) changes.set(file, { old: null, text })
  } else {
    for (const file of documents.keys()) assert(read(file)?.trim(), 'Incomplete harness: ' + file)
    assert(read(project).includes('references/README.md'), 'Missing references index link')
    for (const dir of Object.keys(folders)) {
      assert(read(refs + '/README.md').includes(dir + '/README.md'), 'Missing index entry: ' + dir)
    }
    function verifyIndex(path) {
      const index = read(path + '/README.md')
      // A registry without its list of screens is reported below, together with what to do about it.
      if (!index && path + '/screens.json' === registryFile && files.stat(registryFile)) return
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
  shared([...new Set([...documents.keys(), state, ...hosts.map(h => entrances[h])])])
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
  const { baseline, threshold } = parseState(original ?? changes.get(state).text)
  assert(values.threshold === undefined || threshold === Number(values.threshold),
    'Do not replace an existing threshold during initialisation')
  checkBaseline(git, baseline, head)
  // Nothing is fetched here, so a partial clone may lack registries of the past, or the trees of its history.
  const lacking = new Set()
  function history(ask) {
    try { return ask(gitAt(root, Date.now() + patience), baseline, head, lacking) } catch (error) {
      assert(error.code !== 'ETIMEDOUT', 'Git did not finish with the history since the baseline in ' + patience / 1000 +
        ' seconds. Nothing was changed. Look at what the commits since then have added before trying again')
      assert(error.stderr === undefined || git.ask('', 'config', '--get-regexp', '^remote\\..*\\.promisor$').status !== 0,
        'This partial clone lacks a part of the history, and nothing is fetched by itself. Nothing was changed. ' +
        'The recovery steps are in section 2.3 of references/sync-spec.md')
      throw error
    }
  }
  const notes = () => lacking.size && { notes: [{ code: 'history-partial', paths: [registryFile],
    message: '履歴にある画面の台帳のうち ' + lacking.size + ' 版が手元にない（部分的な複製）。その間は、画面だけの変更も製品の変更として数えた',
    next: '正確に数えるには、利用者が不足分を取り寄せてからもう一度実行する（references/sync-spec.md 節 2.3）' }] }
  if (command === 'changes') return { baseline, head, ...history(splitChanges), ...notes(), ...exclusion() }
  const drift = history(countProduct)
  if (values.apply) {
    assert(git('rev-parse', 'HEAD') === head, 'HEAD changed')
    for (const [file, { old, text }] of changes) files.replace(file, old, text)
  }
  // The screens are looked at in a check only, and a project that has none gets the answer it always got. Each screen is
  // told in short here; screens.mjs check has the files and the next steps of all of them.
  const screens = init ? undefined : inspect(files, { ignored: ignoredBy(git) })
  return { mode: init ? values.apply ? 'apply' : 'preview' : 'check',
    files: [...changes.keys()], baseline, head, drift, threshold, stale: drift >= threshold,
    ...exclusion(), ...notes(), ...(screens?.managed && { screens: summary(screens) }) }
}

try {
  const result = run()
  console.log(toJson(result))
  // The answer above stands, the count included: a broken registry must not hide the changes of the product.
  if (result.screens?.ok === false) {
    for (const error of result.screens.errors) console.error(describe(error))
    process.exitCode = 1
  }
} catch (error) {
  console.error(visible(error.message))
  process.exitCode = 1
}
