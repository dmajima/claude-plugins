// Keep the instructions, the examples and the script in step.
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { existsSync, readdirSync, readFileSync } from 'node:fs'
import { dirname, join, parse } from 'node:path'
import { test } from 'node:test'
import { CHOICES, FIELDS, parseNotes } from '../../../../distributions/claude-code/investigation/scripts/ledger/fields.mjs'
import { LIMITS } from '../../../../distributions/claude-code/investigation/scripts/ledger/files.mjs'
import { KIND_NAMES } from '../../../../distributions/claude-code/investigation/scripts/ledger/kinds.mjs'
import { MAX_HITS } from '../../../../distributions/claude-code/investigation/scripts/ledger/scan.mjs'
import { inEnglish, inJapanese, REASONS, ROLE_NAMES, TYPE_NAMES } from '../../../../distributions/claude-code/investigation/scripts/ledger/words.mjs'
import { packaged } from '../../support/packaged.mjs'
import { allTargets } from '../../support/repo.mjs'
import { bash, env, ok, plugin as root, project, put, repo, runWith } from './helper.mjs'
import { instructionsAbove } from './live/child.mjs'

const read = (path, from = root) => readFileSync(join(from, path), 'utf8')
const filesIn = root => readdirSync(root, { recursive: true, withFileTypes: true }).filter(e => e.isFile()).map(e => join(e.parentPath, e.name).slice(root.length + 1).replaceAll('\\', '/')), all = filesIn(root)

test('every example is accepted by the ledger', () => {
  const names = readdirSync(join(root, 'references/templates')).filter(name => name.endsWith('.json'))
  assert.equal(names.length, 4)
  for (const name of names) parseNotes(readFileSync(join(root, 'references/templates', name)), [])
  const blocks = ['references/ledger.md', 'references/types/compare.md'].flatMap(path => [...read(path).matchAll(/```json\n([\s\S]*?)```/g)].map(m => JSON.parse(m[1])))
  assert.equal(blocks.length, 2)
  for (const block of blocks) parseNotes(Buffer.from(JSON.stringify(block.sort ? block : { questions: [block] })), [])
})

test('the files that a command names are there', async () => {
  const home = project(), [, folder, names] = /^copy the shape of (.+)\{(.+)\}\.json$/m.exec(await ok(home, 'start', '--topic', 't'))
  for (const name of names.split(',')) assert.ok(existsSync(join(folder, name + '.json')), folder + name)
  // It goes nowhere itself, and says which entry may.
  const { code, err } = await runWith({ script: 'ledger.mjs' }, home, 'start', '--topic', 't', '--from', 'https://example.com/acme/shop')
  assert.equal(code, 1); assert.ok(existsSync(/run the same command with (.+) to copy /.exec(err)[1]), err)
})

test('every kind of evidence, question and claim is described where people look for it', () => {
  const [ledger, confidence, skill, workflow] = ['references/ledger.md', 'references/confidence.md', 'skills/orchestrator-investigation/SKILL.md', 'references/types/CLAUDE.md'].map(path => read(path))
  for (const kind of KIND_NAMES) assert.match(ledger, new RegExp('^\\|.*`' + kind + '`', 'm'), kind)
  for (const type of CHOICES.types) {
    assert.match(skill, new RegExp(`^\\| ${type} \\|`, 'm'), type)
    assert.ok(workflow.includes(`[${type}.md](${type}.md)`) && all.includes(`references/types/${type}.md`), type)
  }
  for (const role of CHOICES.roles) assert.match(confidence, new RegExp(`^\\| ${role}(?:（既定）)? \\|`, 'm'), role)
  // A report and a request for a reviewer name them in Japanese.
  assert.deepEqual([Object.keys(TYPE_NAMES), Object.keys(ROLE_NAMES)], [CHOICES.types, CHOICES.roles])
})

test('every operation, option and limit is the one that the guide names', () => {
  const guide = ['ledger.md', 'sources/remote.md', 'sources/history.md'].map(name => read('references/' + name)).join('\n'), [, source] = /^const allowed = (\{[^]*?\n\})/m.exec(read('scripts/ledger/commands.mjs')), allowed = Function(`return ${source}`)()
  assert.ok(Object.keys(allowed).length >= 9)
  for (const [operation, options] of Object.entries(allowed)) { assert.match(guide, new RegExp('^\\| `' + operation + '` \\|', 'm'), operation); for (const option of options) assert.ok(guide.includes('--' + option), `${operation} --${option}`) }
  const MB = 1024 * 1024, limits = read('references/ledger.md')
  for (const line of [`1 件の引用は ${LIMITS.lines} 行と ${LIMITS.chars.toLocaleString('en')} 文字、\`log\` と \`data\` は ${LIMITS.logLines} 行まで`, `読めるのは ${LIMITS.fileBytes / MB} MB まで（ログとデータは ${LIMITS.taskBytes / MB} MB）`, `${MAX_HITS.toLocaleString('en')} 件を超えた検索は使えない`]) assert.ok(limits.includes(line), line)
})

test('every field of the notes is explained', () => {
  const text = ['references/ledger.md', 'references/types/compare.md', 'references/confidence.md', 'references/handoff.md', 'references/sources/web.md'].map(path => read(path)).join('\n')
  for (const field of FIELDS) assert.match(text, new RegExp('[`"]' + field + '[`":]|^### ' + field + '\\b', 'm'), field)
})

test('every reason has wording in both languages', () => {
  const source = read('scripts/ledger/level.mjs')
  const used = new Set([...source.matchAll(/(?:cap\(|code: )([^{}\n]*)/g)].flatMap(m => [...m[1].matchAll(/'([a-z]+(?:-[a-z]+)*)'/g)].map(name => name[1])))
  assert.deepEqual([...used].sort(), [...REASONS].sort())
  for (const code of REASONS) {
    const sample = { code, ids: ['E1', 'E2'], level: 'likely', text: ['x'], count: 1, needed: 2, role: 'claim-refuter', state: 'changed' }
    for (const say of [inEnglish, inJapanese]) assert.doesNotMatch(say(sample), /undefined|\[object/, code)
  }
})

test('every line that the comparison can print is explained, in words that the script really uses', () => {
  const told = read('references/recheck.md'), sources = all.filter(path => /\/ledger\/.*\.mjs$/.test(path)).map(path => read(path)).join('\n')
  const phrases = [...told.matchAll(/^\| ((?:`[^`]+` ?)+) \|/gm)].flatMap(([, cell]) => [...cell.matchAll(/`([^`]+)`/g)].map(([, text]) => text)), extra = [...told.matchAll(/^- `([^`]+)`:/gm)].map(([, text]) => text)
  assert.ok(phrases.length > 25 && extra.length > 3)
  for (const phrase of [...phrases, ...extra]) for (const part of phrase.split(/\b[A-Z]?\d\w*|…|"|^S1 finds /).map(text => text.replace(/^ *(?:finds )?| +$/g, '')).filter(text => text.length > 3)) assert.ok(sources.includes(part), `${phrase}: "${part}"`)
  // The other way round: the states, the hints and what is said about a search. A new one needs a row.
  const kinds = ['same', 'spaces', 'moved', 'around', 'changed', 'missing', 'ambiguous', 'by hand', 'as taken', 'not compared', 'a line next to it changed', 'a hidden value', 'its hidden part cannot be compared', 'an older version of the plugin recorded it', 'not in the current history', 'its commit is not in the current history, but the change is in the file', 'needs another look',
    'changed outside the function', 'other remarks, blanks or looks', 'another hidden value', 'nobody can tell here whether one of', 'pinned to', 'does not hold it', 'has no history', 'the version that', 'finds nothing in', 'as far as it can be read', 'Whatever was not committed when', 'is new or changed', 'recorded in', 'nothing in it is different', 'It holds hidden values', 'as far as it was compared', 'the same text is in', 'places now', 'still fits', 'is empty', 'cannot be opened now', 'written anew', 'has no history any more']
  const lines = [...sources.matchAll(/lines\.push\(`\$\{s\.id\} ([a-z][a-z ]+[a-z])/g)].map(([, text]) => text.split(' ').slice(0, 4).join(' '))
  assert.ok(lines.length >= 7 && /^const HINTS = \{(?: \w+: '[^']+',?){4} \}$/m.test(sources)); for (const text of [...kinds, ...lines]) assert.ok(told.includes(text), text)
})

// The two hosts whose README tells how to bundle the skills with a project, and the folder that each of them reads
const bundles = { 'claude-code': '.claude', codex: '.agents' }
test('what the README copies into a project is all that belongs there', () => {
  for (const [target, to] of Object.entries(bundles)) {
    const from = packaged('investigation', target), readme = read('README.md', from), [, folders] = /cp -r "\$from"\/references\/\{([^}]+)\} "\$from"\/references\/\[\^CR\]\*\.md "\$from"\/LICENSE /.exec(readme), entries = readdirSync(join(from, 'references'), { withFileTypes: true })
    assert.ok(readme.includes(`to=${to} from=../claude-plugins/distributions/${target}/investigation\n`), target)
    assert.deepEqual(folders.split(',').sort(), entries.filter(entry => entry.isDirectory()).map(entry => entry.name).sort()); assert.deepEqual(entries.filter(entry => entry.isFile() && /^[CR]/.test(entry.name)).map(entry => entry.name).sort(), ['CLAUDE.md', 'README.md'])
    // A skill is its SKILL.md. What stands beside it is for people, and points out of the copy.
    assert.ok(readme.includes('tar cf - agents scripts/*.mjs scripts/{ledger,_shared} skills/*/SKILL.md) |')); for (const skill of readdirSync(join(from, 'skills'))) assert.deepEqual(readdirSync(join(from, 'skills', skill)).sort(), ['README.md', 'SKILL.md'], skill)
    // The scripts are what stands in the package beside their index. A project is likely to have an index of its own there.
    assert.deepEqual(readdirSync(join(from, 'scripts')).sort(), ['CLAUDE.md', '_shared', 'fetch.mjs', 'ledger', 'ledger.mjs'])
  }
})

test('the search knows every file of the plugin by its name, and no other', () => {
  for (const target of allTargets) {
    const from = packaged('investigation', target), [, table] = /^const NAMES = (\{[^]*?\n\})/m.exec(read('scripts/ledger/scan.mjs', from)), names = Object.entries(Function(`return ${table}`)()).flatMap(([folder, words]) => words.split(' ').map(name => `${folder}/${name}`))
    // The indexes above the folders belong to the project in a bundle. The two skills and the shared parts have folders that nobody else uses.
    const files = filesIn(from).filter(path => /^(?:agents|references|scripts)\//.test(path) && !/^(?:references\/(?:CLAUDE|README)|scripts\/CLAUDE)\.md$|^scripts\/_shared\/work\//.test(path))
    // Only the bundle has the license among the references.
    assert.deepEqual(names.filter(name => name !== 'references/LICENSE').sort(), files.sort(), target); assert.ok(names.includes('references/LICENSE'))
  }
})

test('the bundle that the README makes is complete, and its scripts leave it out of a search', () => {
  const slashed = path => path.replaceAll('\\', '/')
  for (const [target, to] of Object.entries(bundles)) {
    const mine = '# Scripts of the team\n', place = project({ 'notes.md': 'claim-refuter\n', [`${to}/scripts/CLAUDE.md`]: mine, [`${to}/references/CLAUDE.md`]: mine }), from = packaged('investigation', target), [, block] = /```bash\n(to=[^]*?)```/.exec(read('README.md', from)), lines = block.split('\n')
    // Everything but the download, from the package that lies here
    assert.match(lines[1], /^git -C \.\.\/claude-plugins pull /); execFileSync(bash, ['-euo', 'pipefail', '-c', [lines[0].replace(/from=\S+/, () => `from='${slashed(from)}'`), ...lines.slice(2)].join('\n')], { cwd: place, env, stdio: 'pipe' })
    const home = join(place, to), indexes = ['scripts/CLAUDE.md', 'references/CLAUDE.md'], copied = filesIn(home).filter(path => !indexes.includes(path)); for (const path of indexes) assert.equal(read(path, home), mine, path)
    for (const path of copied.filter(path => path.endsWith('.md'))) for (const link of linksOf(read(path, home))) assert.ok(existsSync(join(home, dirname(path), link)), `${target}: ${path} -> ${link}`)
    assert.deepEqual(copied.filter(path => /^(?:agents|scripts)\//.test(path)).sort(), filesIn(from).filter(path => /^(?:agents|scripts)\//.test(path) && path !== 'scripts/CLAUDE.md').sort())
    const start = (...args) => execFileSync(process.execPath, [join(home, 'scripts/ledger.mjs'), ...args, '--root', place], { env, encoding: 'utf8' }), task = /^task (\S+)$/m.exec(start('start', '--topic', 't'))[1]
    put(place, `.agent/.local/work/${task}/workspace/n.json`, JSON.stringify({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'impact', text: 'q' }], scans: [{ id: 'S1', q: 'Q1', find: 'claim-refuter' }] })); start('add', '--task', task, '--notes', 'workspace/n.json')
    assert.match(start('show', '--task', task, '--q', 'Q1'), /^Q1 unsorted: 1 hit\(s\) in 1 file\(s\)\nnotes\.md \(1\)\n/, target)
  }
})

test('a role either reads the repository or the web, never both', () => {
  const tools = name => read(`agents/${name}.md`).match(/^tools: (.+)$/m)[1].split(/, */)
  for (const name of ['claim-refuter', 'rival-analyst']) assert.deepEqual(tools(name), ['Read', 'Grep', 'Glob'])
  assert.deepEqual(tools('source-researcher'), ['WebSearch', 'WebFetch'])
  // Where the tools cannot be limited, the words of the request do it.
  for (const target of allTargets) {
    const from = packaged('investigation', target), notes = read('references/host.md', from)
    if (target !== 'claude-code') for (const name of readdirSync(join(from, 'agents'))) assert.doesNotMatch(read('agents/' + name, from), /^(?:tools|model):/m, `${target} ${name}`)
    assert.match(notes, /claim-refuter、rival-analyst[^\n]*「[^」]*ファイル[^」]*変更[^」]*実行[^」]*接続[^」]*`\.env` と秘密鍵を開かない」/, target); assert.match(notes, /source-researcher[^\n]*「[^」]*ファイルを読まない。コマンドを実行しない」/, target)
  }
})

test('a measured session reads no instructions from above its project', () => {
  const at = (...parts) => join(repo, ...parts).replaceAll('\\', '/'), found = instructionsAbove(join(repo, 'one/two')), top = parse(repo).root.replaceAll('\\', '/').replace(/\/$/, '')
  for (const name of ['CLAUDE.md', 'CLAUDE.local.md', 'AGENTS.md', '.claude/CLAUDE.md', '.claude/rules/**']) { for (const dir of [at('one'), at(), top]) assert.ok(found.includes(dir + '/' + name), dir + '/' + name); assert.ok(!found.includes(at('one/two') + '/' + name)) }
})

const linksOf = text => [...text.replace(/```[\s\S]*?```/g, '').replace(/`[^`\n]*`/g, '').matchAll(/\]\(([^)#]+)(?:#[^)]*)?\)/g)].map(([, target]) => target).filter(target => !/^(?:https?:|mailto:)/.test(target)).map(decodeURIComponent)
test('instructions stay short and point to files that exist', () => {
  for (const target of allTargets) {
    const from = packaged('investigation', target)
    for (const path of filesIn(from).filter(name => name.endsWith('.md') && !name.startsWith('scripts/_shared/'))) {
      const text = read(path, from)
      const lines = text.split('\n').length
      assert.ok(lines <= (path.endsWith('README.md') ? 250 : 200), `${target}: ${path} has ${lines} lines`)
      assert.ok(!text.includes('\u00a7'), path)
      for (const link of linksOf(text)) assert.ok(existsSync(join(from, path, '..', link)), `${target}: ${path} -> ${link}`)
    }
  }
  for (const folder of ['types', 'sources', 'templates']) {
    const index = read(`references/${folder}/CLAUDE.md`)
    for (const name of readdirSync(join(root, 'references', folder))) if (name !== 'CLAUDE.md') assert.ok(index.includes(`](${name})`), `${folder}/${name}`)
  }
  // The shared parts are listed as one folder. Whoever reads the index has to learn which of them are used.
  const scripts = read('scripts/CLAUDE.md'), [mine, shared] = [false, true].map(isShared => all.filter(name => name.endsWith('.mjs') && name.startsWith('scripts/_shared/') === isShared))
  for (const path of mine) assert.ok(scripts.includes(`](${path.replace('scripts/', '')})`), path)
  const used = new Set(mine.flatMap(path => [...read(path).matchAll(/from '(?:\.\.?\/)+_shared\/work\/([\w.]+)'/g)].map(([, name]) => name)))
  assert.deepEqual([...used].sort(), ['progress.mjs', 'report.mjs', 'storage.mjs']); for (const name of used) assert.ok(shared.includes('scripts/_shared/work/' + name) && scripts.includes(`\`${name}\``), name)
})

test('descriptions keep within the limits of the catalogues', () => {
  for (const skill of ['orchestrator-investigation', 'recheck-findings']) {
    const text = read(`skills/${skill}/SKILL.md`)
    const description = text.match(/^description: (.+)$/m)[1]
    assert.ok([...description].length <= 300, `${skill}: ${[...description].length}`)
    assert.match(description, /Use when .+ SKIP when /)
    for (const heading of ['責務', '責務外（他スキルが担当）', 'トリガー条件', '前提', '実行モード判定', '実行フロー', '重要な制約', '参照']) assert.ok(text.includes(`\n## ${heading}\n`), `${skill}: ${heading}`)
  }
  for (const target of allTargets) assert.ok([...JSON.parse(read(target === 'claude-code' ? '.claude-plugin/plugin.json' : 'plugin.json', packaged('investigation', target))).description].length <= 80)
  assert.ok([...read('commands/investigate.md').match(/^description: (.+)$/m)[1]].length <= 60)
})
