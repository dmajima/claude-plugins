// Keep the instructions, the examples and the script in step.
import assert from 'node:assert/strict'
import { existsSync, readdirSync, readFileSync } from 'node:fs'
import { join, parse } from 'node:path'
import { test } from 'node:test'
import { CHOICES, FIELDS, parseNotes } from '../../plugins/investigation/references/scripts/ledger/fields.mjs'
import { LIMITS } from '../../plugins/investigation/references/scripts/ledger/files.mjs'
import { KIND_NAMES } from '../../plugins/investigation/references/scripts/ledger/kinds.mjs'
import { MAX_HITS } from '../../plugins/investigation/references/scripts/ledger/scan.mjs'
import { inEnglish, inJapanese, REASONS, ROLE_NAMES, TYPE_NAMES } from '../../plugins/investigation/references/scripts/ledger/words.mjs'
import { repo } from '../wave0/sandbox.mjs'
import { instructionsAbove } from './live/child.mjs'

const root = join(repo, 'plugins/investigation')
const read = path => readFileSync(join(root, path), 'utf8')
const all = readdirSync(root, { recursive: true, withFileTypes: true }).filter(e => e.isFile()).map(e => join(e.parentPath, e.name).slice(root.length + 1).replaceAll('\\', '/'))

test('every example is accepted by the ledger', () => {
  const names = readdirSync(join(root, 'references/templates')).filter(name => name.endsWith('.json'))
  assert.equal(names.length, 4)
  for (const name of names) parseNotes(readFileSync(join(root, 'references/templates', name)), [])
  const blocks = ['references/ledger.md', 'references/types/compare.md'].flatMap(path => [...read(path).matchAll(/```json\n([\s\S]*?)```/g)].map(m => JSON.parse(m[1])))
  assert.equal(blocks.length, 2)
  for (const block of blocks) parseNotes(Buffer.from(JSON.stringify(block.sort ? block : { questions: [block] })), [])
})

test('every kind of evidence, question and claim is described where people look for it', () => {
  const [ledger, confidence, skill, workflow] = ['references/ledger.md', 'references/confidence.md', 'skills/orchestrator-investigation/SKILL.md', 'references/types/CLAUDE.md'].map(read)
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
  const guide = ['ledger.md', 'sources/remote.md', 'sources/history.md'].map(name => read('references/' + name)).join('\n'), [, source] = /^const allowed = (\{[^]*?\n\})/m.exec(read('references/scripts/ledger/commands.mjs')), allowed = Function(`return ${source}`)()
  assert.ok(Object.keys(allowed).length >= 9)
  for (const [operation, options] of Object.entries(allowed)) { assert.match(guide, new RegExp('^\\| `' + operation + '` \\|', 'm'), operation); for (const option of options) assert.ok(guide.includes('--' + option), `${operation} --${option}`) }
  const MB = 1024 * 1024, limits = read('references/ledger.md')
  for (const line of [`1 件の引用は ${LIMITS.lines} 行と ${LIMITS.chars.toLocaleString('en')} 文字、\`log\` と \`data\` は ${LIMITS.logLines} 行まで`, `読めるのは ${LIMITS.fileBytes / MB} MB まで（ログとデータは ${LIMITS.taskBytes / MB} MB）`, `${MAX_HITS.toLocaleString('en')} 件を超えた検索は使えない`]) assert.ok(limits.includes(line), line)
})

test('every field of the notes is explained', () => {
  const text = ['references/ledger.md', 'references/types/compare.md', 'references/confidence.md', 'references/handoff.md', 'references/sources/web.md'].map(read).join('\n')
  for (const field of FIELDS) assert.match(text, new RegExp('[`"]' + field + '[`":]|^### ' + field + '\\b', 'm'), field)
})

test('every reason has wording in both languages', () => {
  const source = read('references/scripts/ledger/level.mjs')
  const used = new Set([...source.matchAll(/(?:cap\(|code: )([^{}\n]*)/g)].flatMap(m => [...m[1].matchAll(/'([a-z]+(?:-[a-z]+)*)'/g)].map(name => name[1])))
  assert.deepEqual([...used].sort(), [...REASONS].sort())
  for (const code of REASONS) {
    const sample = { code, ids: ['E1', 'E2'], level: 'likely', text: ['x'], count: 1, needed: 2, role: 'claim-refuter', state: 'changed' }
    for (const say of [inEnglish, inJapanese]) assert.doesNotMatch(say(sample), /undefined|\[object/, code)
  }
})

test('every line that the comparison can print is explained, in words that the script really uses', () => {
  const told = read('references/recheck.md'), sources = all.filter(path => /\/ledger\/.*\.mjs$/.test(path)).map(read).join('\n')
  const phrases = [...told.matchAll(/^\| ((?:`[^`]+` ?)+) \|/gm)].flatMap(([, cell]) => [...cell.matchAll(/`([^`]+)`/g)].map(([, text]) => text)), extra = [...told.matchAll(/^- `([^`]+)`:/gm)].map(([, text]) => text)
  assert.ok(phrases.length > 25 && extra.length > 3)
  for (const phrase of [...phrases, ...extra]) for (const part of phrase.split(/\b[A-Z]?\d\w*|…|"|^S1 finds /).map(text => text.replace(/^ *(?:finds )?| +$/g, '')).filter(text => text.length > 3)) assert.ok(sources.includes(part), `${phrase}: "${part}"`)
  // The other way round: the states, the hints and what is said about a search. A new one needs a row.
  const kinds = ['same', 'spaces', 'moved', 'around', 'changed', 'missing', 'ambiguous', 'by hand', 'as taken', 'not compared', 'a line next to it changed', 'a hidden value', 'its hidden part cannot be compared', 'an older version of the plugin recorded it', 'not in the current history', 'its commit is not in the current history, but the change is in the file', 'needs another look',
    'changed outside the function', 'other remarks, blanks or looks', 'another hidden value', 'nobody can tell here whether one of', 'pinned to', 'does not hold it', 'has no history', 'the version that', 'finds nothing in', 'as far as it can be read', 'Whatever was not committed when', 'is new or changed', 'recorded in', 'nothing in it is different', 'It holds hidden values', 'as far as it was compared', 'the same text is in', 'places now', 'still fits', 'is empty', 'cannot be opened now', 'written anew', 'has no history any more']
  const lines = [...sources.matchAll(/lines\.push\(`\$\{s\.id\} ([a-z][a-z ]+[a-z])/g)].map(([, text]) => text.split(' ').slice(0, 4).join(' '))
  assert.ok(lines.length >= 7 && /^const HINTS = \{(?: \w+: '[^']+',?){4} \}$/m.test(sources)); for (const text of [...kinds, ...lines]) assert.ok(told.includes(text), text)
})

test('what the README copies into a project is all that belongs there', () => {
  const [, folders] = /cp -r "\$from"\/references\/\{([^}]+)\} "\$from"\/references\/\[\^CR\]\*\.md "\$from"\/LICENSE /.exec(read('README.md')), entries = readdirSync(join(root, 'references'), { withFileTypes: true })
  assert.deepEqual(folders.split(',').sort(), entries.filter(entry => entry.isDirectory()).map(entry => entry.name).sort()); assert.deepEqual(entries.filter(entry => entry.isFile() && /^[CR]/.test(entry.name)).map(entry => entry.name).sort(), ['CLAUDE.md', 'README.md'])
  // A skill is its SKILL.md. What stands beside it is for people and for tests, and points out of the copy.
  assert.ok(read('README.md').includes('tar cf - agents skills/*/SKILL.md) |')); for (const skill of readdirSync(join(root, 'skills'))) assert.deepEqual(readdirSync(join(root, 'skills', skill)).sort(), ['README.md', 'SKILL.md', 'evals'], skill)
  // The search leaves these files out, because they are the ones of the plugin. A new one needs a word there.
  const own = read('references/scripts/ledger/scan.mjs'); for (const name of [...entries.map(entry => entry.name), ...readdirSync(join(root, 'skills')), ...readdirSync(join(root, 'agents'))]) assert.ok(own.includes(name.replace(/\.md$/, '')), name)
})

test('a role either reads the repository or the web, never both', () => {
  const tools = name => read(`agents/${name}.md`).match(/^tools: (.+)$/m)[1].split(/, */)
  for (const name of ['claim-refuter', 'rival-analyst']) assert.deepEqual(tools(name), ['Read', 'Grep', 'Glob'])
  assert.deepEqual(tools('source-researcher'), ['WebSearch', 'WebFetch'])
})

test('a measured session reads no instructions from above its project', () => {
  const at = (...parts) => join(repo, ...parts).replaceAll('\\', '/'), found = instructionsAbove(join(repo, 'one/two')), top = parse(repo).root.replaceAll('\\', '/').replace(/\/$/, '')
  for (const name of ['CLAUDE.md', 'CLAUDE.local.md', 'AGENTS.md', '.claude/CLAUDE.md', '.claude/rules/**']) { for (const dir of [at('one'), at(), top]) assert.ok(found.includes(dir + '/' + name), dir + '/' + name); assert.ok(!found.includes(at('one/two') + '/' + name)) }
})

test('instructions stay short and point to files that exist', () => {
  for (const path of all.filter(name => name.endsWith('.md'))) {
    const text = read(path)
    const lines = text.split('\n').length
    assert.ok(lines <= (path.endsWith('README.md') ? 250 : 200), `${path} has ${lines} lines`)
    assert.ok(!text.includes('\u00a7'), path)
    for (const [, target] of text.replace(/```[\s\S]*?```/g, '').replace(/`[^`\n]*`/g, '').matchAll(/\]\(([^)#]+)(?:#[^)]*)?\)/g)) {
      if (/^(?:https?:|mailto:)/.test(target)) continue
      assert.ok(existsSync(join(root, path, '..', decodeURIComponent(target))), `${path} -> ${target}`)
    }
  }
  for (const folder of ['types', 'sources', 'templates', 'hosts']) {
    const index = read(`references/${folder}/CLAUDE.md`)
    for (const name of readdirSync(join(root, 'references', folder))) if (name !== 'CLAUDE.md') assert.ok(index.includes(`](${name})`), `${folder}/${name}`)
  }
  const scripts = read('references/scripts/CLAUDE.md')
  for (const path of all.filter(name => name.endsWith('.mjs'))) assert.ok(scripts.includes(`](${path.replace('references/scripts/', '')})`), path)
})

test('descriptions keep within the limits of the catalogues', () => {
  for (const skill of ['orchestrator-investigation', 'recheck-findings']) {
    const text = read(`skills/${skill}/SKILL.md`)
    const description = text.match(/^description: (.+)$/m)[1]
    assert.ok([...description].length <= 300, `${skill}: ${[...description].length}`)
    assert.match(description, /Use when .+ SKIP when /)
    for (const heading of ['責務', '責務外（他スキルが担当）', 'トリガー条件', '前提', '実行モード判定', '実行フロー', '重要な制約', '参照']) assert.ok(text.includes(`\n## ${heading}\n`), `${skill}: ${heading}`)
  }
  assert.ok([...JSON.parse(read('.claude-plugin/plugin.json')).description].length <= 80)
  assert.ok([...read('commands/investigate.md').match(/^description: (.+)$/m)[1]].length <= 60)
})
