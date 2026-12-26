// Old investigations against the present state of the repository: what the recorded searches find now, and values that are hidden.
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { readFileSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { READING } from '../../../../distributions/claude-code/investigation/scripts/ledger/outline.mjs'
import { base, commit, concurrency, fee, git, handOn, open, project, put, q, result } from './helper.mjs'

// Give the hits of a ledger the form that an older version of the plugin wrote: digests of another reading, and none of the program alone.
const sum = text => createHash('sha256').update(text).digest('hex')
function age(t, reading) {
  const rows = readFileSync(join(t.dir, t.ledger().hits), 'utf8').replace(new RegExp(`"(scope|file)":"${READING}:`, 'g'), `"$1":"${reading}:`).replace(/,"code":"[^"]*"/g, ''), hits = `hits-${sum(rows).slice(0, 12)}.jsonl`
  writeFileSync(join(t.dir, hits), rows); rewrite(t, ledger => { ledger.hits = hits })
}
function rewrite(t, change) {
  const next = t.ledger(); change(next); writeFileSync(join(t.dir, 'investigation.json'), JSON.stringify({ ...next, seal: sum(JSON.stringify({ ...next, seal: undefined })) }, null, 2) + '\n')
}

describe('recheck of searches', { concurrency }, () => {
  test('hiding rules, environment files and missing repositories do not look like changes', async () => {
    const value = ['s3cr', 'etValue'].join(''), root = project({ 'conf.cs': `Connect("${value}", FreeLimit);\nnext();\n` })
    put(root, '.env', `API_KEY=${value}\n`)
    const other = project({ 'api/b.cs': 'FreeLimit in api\n' }), t = await open(root)
    await t.add({ ...base, questions: [...base.questions, { id: 'Q2', type: 'explain', text: 'And there?', answer: 'C2' }], claims: [...base.claims, { id: 'C2', q: 'Q2', text: 'the api has a limit', supports: ['E3', 'S2'] }], repos: [{ name: 'api', root: other }], evidence: [fee, { id: 'E2', path: 'conf.cs', lines: 1, expect: 'Connect', fact: 'f' }, { id: 'E3', repo: 'api', path: 'api/b.cs', lines: 1, expect: 'in api', fact: 'f' }], scans: [{ id: 'S1', q: 'Q1', find: 'FreeLimit' }, { id: 'S2', q: 'Q2', repo: 'api', find: 'in api' }], sort: [{ q: 'Q2', repo: 'api', match: '**', as: 'in', label: 'use' }] })
    await t.do('brief', '--for', 'claim-refuter'); assert.match(await t.add({ reviews: [result('B1', 'C2', 'upheld')] }), /^ {2}C2 confirmed$/m)
    assert.ok(t.ledger().evidence[1].excerpt.includes('****'))
    rmSync(join(root, '.env'))
    assert.match(await t.do('recheck'), /3 evidence, 2 scan\(s\) compared\nnothing changed/)
    rmSync(other, { recursive: true, force: true })
    // What is not here did not change. Nobody can tell, and whatever rests on it is no longer certain. A text for somebody outside does not leave it out silently.
    await t.refuse(/E3, S2 speak\(s\) of a repository that is not here, so nobody can tell whether the answer still holds\. Give its place under "repos" with "add", and make the draft again/, 'report', '--for', 'external')
    const away = await t.do('recheck')
    assert.match(away, /^E3 not compared: \[api\] api\/b\.cs:1 \(repository "api" is not available here\)$[\s\S]*^S2 not compared: repository "api" is not available here$/m); assert.match(away, /^not compared: C2 \(E3, S2\)\. .+, or on a repository that is not here\. .+\nno claim is affected by the files\n[^]*\nQ2 answered likely against the current files\n {2}C2: the api has a limit\n {2}rests on E3 \[api\] api\/b\.cs:1 \(not compared\), S2 search for "in api"$/m)
    assert.match(await t.do('show'), /^ {2}C2 likely \| the repository of E3 is not available here, so nothing was compared\. Give that folder a name under "repos" again$/m)
    // Reading an old ledger writes nothing, not even the rule that keeps it out of Git. Writing sees to it.
    put(root, '.gitignore', 'node_modules/\n')
    await t.do('recheck'); await t.do('show'); assert.match(git(root, 'status', '--porcelain'), /\.agent/)
    await t.do('report'); assert.doesNotMatch(git(root, 'status', '--porcelain'), /\.agent/)
  })

  test('a search whose files went somewhere else has no answer any more', async () => {
    const files = Object.fromEntries(Array.from({ length: 6 }, (_, i) => [`src/order/f${i}.js`, `export const a${i} = 1\n`])), root = project(files), t = await open(root)
    await t.add({ ...base, questions: [{ ...q, type: 'impact', answer: 'C1' }], claims: [{ id: 'C1', q: 'Q1', role: 'absent', text: 'Nothing uses legacyFee', supports: ['S1', 'S2'] }], scans: [{ id: 'S1', q: 'Q1', find: 'legacyFee', in: ['src/order'] }, { id: 'S2', q: 'Q1', find: 'legacy_fee', in: ['src/**/*.js', 'docs'] }, { id: 'S3', q: 'Q1', find: 'legacy-fee', in: ['src'] }] })
    assert.match(await t.do('recheck'), /^nothing changed$/m)
    git(root, 'mv', 'src/order', 'app'); commit(root, 'another folder')
    const out = await t.do('recheck')
    assert.match(out, /^S1 finds no file any more in src\/order\. The folder or the ending may have another name now\. Search again where the files are$/m); assert.match(out, /^S2 finds no file any more in src\/\*\*\/\*\.js\./m)
    // One file is still there, so the folder is, but most of them are not.
    assert.match(out, /^S3 searches 1 file\(s\) now, 7 when it was recorded\. They may have moved out of its range$/m); assert.match(out, /^C1 needs another look: S1 changed; S2 changed$/m)
  })

  test('a search that found too many lines holds the answer back until a narrower one takes its place', async () => {
    const root = project({ 'big.txt': 'value\n'.repeat(2001), 'src/main.txt': 'the value here\n' }), t = await open(root)
    assert.match(await t.add({ ...base, questions: [{ id: 'Q1', type: 'impact', text: 'where?' }], claims: [], scans: [{ id: 'S1', q: 'Q1', find: 'value' }] }), /TOO MANY/)
    await t.add({ questions: [{ id: 'Q1', answer: 'C1' }], scans: [{ id: 'S2', q: 'Q1', find: 'value here' }, { id: 'S3', q: 'Q1', find: 'the value' }], sort: [{ q: 'Q1', match: '**', as: 'in', label: 'use' }],
      claims: [{ id: 'C1', q: 'Q1', role: 'complete', text: 'only main.txt', supports: ['S2', 'S3'] }] })
    await t.do('brief', '--for', 'claim-refuter')
    await t.add({ reviews: [result('B1', 'C1', 'upheld')] })
    assert.match(await t.do('show'), /^ {2}C1 likely \| S1 read no file or found too many hits\. Search with narrower words under a new ID with "replaces": "S1"$/m)
    await t.reject(/S2\.replaces: S9 does not exist/, { scans: [{ id: 'S2', replaces: 'S9' }] })
    assert.match(await t.add({ scans: [{ id: 'S2', replaces: 'S1' }] }), /^ {2}C1 confirmed$/m)
    await t.reject(/S2.*different search|different search/, { scans: [{ id: 'S2', replaces: 'S3' }] })
    assert.match(await t.do('report'), /^Q1 answered confirmed$/m)
    assert.match(t.read('report.md'), /^\| S2（S1 を絞り直した） \|/m)
    // Such a search supports nothing.
    assert.match(await t.add({ claims: [{ id: 'C2', q: 'Q1', role: 'absent', text: 'no other use', supports: ['S1', 'S2'] }] }), /S1 read no file or found too many hits/)
  })

  const twice = (first, second) => `class Pay {\n  void Card(User u) {\n${first ? '    if (u == null) return;\n' : ''}    Charge(u);\n  }\n  void Bank(User u) {\n${second ? '    if (u == null) return;\n' : ''}    Transfer(u);\n  }\n}\n`

  test('a line that was ruled out because of its place is news once it moves', async () => {
    const file = (live, dead, open = '/*', close = '*/') => `class A {\n  void Live() {\n${live}  }\n  void Dead() {\n${dead}  }\n  ${open}\n  OldFee.Run(1);\n  ${close}\n}\n`
    const root = project({ 'a.cs': file('', '    OldFee.Run(2);\n'), 'b.cs': 'class B {\n  void Use() {\n    OldFee.Run(3);\n  }\n}\n' }), t = await open(root)
    const scans = [{ id: 'S1', q: 'Q1', find: 'OldFee' }]
    await t.add({ ...base, questions: [{ id: 'Q1', type: 'impact', text: 'used?' }], claims: [], scans, sort: [{ q: 'Q1', match: 'a.cs', as: 'out', reason: 'dead code' }, { q: 'Q1', match: 'b.cs', as: 'in', label: 'call' }] })
    assert.match(await t.do('show', '--q', 'Q1', '--state', 'out'), /^ {2}5: OldFee\.Run\(2\);\n {2}8: OldFee\.Run\(1\); \(comment\)$/m)
    assert.match(await t.do('recheck'), /nothing changed/)
    // The words are the same everywhere. One left its comment, one went to a method that is called, and one got a condition.
    put(root, 'a.cs', file('    OldFee.Run(2);\n', '', '//', '//')); put(root, 'b.cs', 'class B {\n  void Use(int more) {\n    if (more > 0) {\n      OldFee.Run(3);\n    }\n  }\n}\n')
    const out = await t.do('recheck')
    assert.match(out, /^S1 3 -> 3 hit\(s\)\n {2}~ a\.cs:3 OldFee\.Run\(2\); \(in another function, section or entry now\)\n {2}~ a\.cs:8 OldFee\.Run\(1\); \(no longer in a comment\)\n {2}~ b\.cs:4 OldFee\.Run\(3\); \(under other lines now, such as a new condition\)$/m)
    assert.match(out, /^Q1 needs another look: S1 changed/m)
    assert.match(await t.add({ scans }), /^S1 3 hit\(s\), \d+ file\(s\) searched, 3 new/m)
    // From now on the condition belongs to its place, whatever somebody decides about it.
    await t.add({ sort: [{ q: 'Q1', match: 'b.cs', as: 'in', label: 'call' }] }); assert.doesNotMatch(await t.do('recheck'), /~ b\.cs/)
    assert.match(await t.do('show', '--q', 'Q1'), /^ {2}8: OldFee\.Run\(1\);$/m)
    // In a method of another name it is another use, also for a line that belongs to the question.
    put(root, 'b.cs', 'class B {\n  void Other(int more) {\n    if (more > 0) {\n      OldFee.Run(3);\n    }\n  }\n}\n'); assert.match(await t.do('recheck'), /^ {2}~ b\.cs:4 OldFee\.Run\(3\); \(in another function, section or entry now\)$/m)
    assert.match(await t.add({ scans }), /^S1 3 hit\(s\), \d+ file\(s\) searched, 1 new/m); assert.match(await t.do('show', '--q', 'Q1', '--state', 'in'), /Q1 in: 0 hit\(s\)/)
  })

  test('a search tells that the files of its lines changed, that a long line did, and what an older version did not record', async () => {
    const long = 'const sql = "SELECT id FROM orders WHERE free_limit <= total ' + Array.from({ length: 40 }, (_, i) => `AND c${i} = ${i}`).join(' ') + ' AND member = 1"\n', old = 'function old() {\n  if (false) {\n    use(free_limit)\n  }\n}\n'
    const root = project({ 'src/a.js': long, 'src/b.js': old, 'src/c.js': 'use(free_limit)\nrun(1)\n' }), t = await open(root), scans = [{ id: 'S1', q: 'Q1', find: 'free_limit' }, { id: 'S2', q: 'Q1', find: 'freeLimit' }]
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'impact', text: 'Where?', answer: 'C1' }], scans, sort: [{ q: 'Q1', match: '**', as: 'in', label: 'use' }, { q: 'Q1', match: 'src/b.js', as: 'out', reason: 'never runs' }], claims: [{ id: 'C1', q: 'Q1', role: 'complete', text: 'two places', supports: ['S1', 'S2'] }] })
    await t.do('brief', '--for', 'claim-refuter'); assert.match(await t.add({ reviews: [result('B1', 'C1', 'upheld')] }), /^ {2}C1 confirmed$/m); assert.match(await t.do('show'), /\(the searches were not run again\. recheck and report do that\)$/m)
    put(root, 'src/c.js', '// a\nuse(free_limit)\nrun(2)\n'); let out = await t.do('recheck')
    assert.match(out, /^S1 finds its lines unchanged in 1 file\(s\) that changed around them: src\/c\.js$/m); assert.match(out, /^no claim is affected, as far as the lines around the quotations tell\nTo see what changed: history --since E1, or history --since S1 --path <file>\. Whether an answer rests on what changed elsewhere cannot be told here$/m)
    // The list of the report names the lines where they are now.
    await t.do('report'); assert.match(t.read('report.md'), /\| `src\/c\.js:2` \|/)
    // One blank line at the end of a file is told, and it is no other value and no other program.
    put(root, 'src/c.js', 'use(free_limit)\nrun(1)\n\n'); assert.match(await t.do('recheck'), /^S1 finds its lines unchanged in 1 file\(s\) with other remarks, blanks or looks than before, as far as anybody can tell: src\/c\.js$/m); put(root, 'src/c.js', '// a\nuse(free_limit)\nrun(2)\n')
    put(root, 'src/a.js', long.replace('AND member = 1', 'OR 1 = 1')); out = await t.do('recheck'); assert.match(out, /^ {2}~ src\/a\.js:1 .+ \(the line is long, and a part that is not shown changed\)$/m); assert.match(out, /^C1 needs another look: S1 changed$/m)
    put(root, 'src/a.js', long); put(root, 'src/b.js', old.replace('if (false) {', 'if (enabled) {')); assert.match(await t.do('recheck'), /^ {2}~ src\/b\.js:3 .+ \(under other lines now, such as a new condition\)$/m)
    // Another version of the plugin looked at other lines. As long as the file is the same, that does not matter.
    put(root, 'src/b.js', old); put(root, 'src/c.js', 'use(free_limit)\nrun(1)\n'); age(t, 2); assert.match(await t.do('recheck'), /^nothing changed$/m)
    put(root, 'src/b.js', old.replace('if (false) {', 'if (enabled) {')); out = await t.do('recheck')
    assert.match(out, /^S1 was recorded by an older version of the plugin, so where its lines stand cannot be compared in src\/b\.js\. Read the lines that were ruled out there$/m); assert.match(out, /^Q1 answered likely against the current files$/m)
  })

  test('lines that look alike because of what is hidden in them are told apart, also when the whole line is hidden', async () => {
    const value = n => ['s3cr', 'etValue', n].join(''), P = 'pass' + 'word', js = list => `function a() {\n${list.map(n => `  const ${P} = "${value(n)}"\n`).join('')}}\n`, yml = list => `${P}s:\n${list.map(n => `  - ${value(n)}\n`).join('')}`
    const root = project({ 'a.js': js([1, 2, 3, 4]), 'b.yml': yml([1, 2, 3, 4]) }), t = await open(root); await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'a.js', lines: 4, expect: P, fact: 'f' }, { id: 'E2', path: 'b.yml', lines: 4, expect: '****', fact: 'f' }] }); assert.equal(t.ledger().evidence[1].excerpt, '  - ****')
    put(root, 'a.js', 'import x\n' + js([2, 5, 3, 4])); put(root, 'b.yml', '# top\n' + yml([6, 1, 2, 3, 4])); const moved = await t.do('recheck'); assert.match(moved, /^E1 (?:moved|around): a\.js:4 -> a\.js:5/m); assert.match(moved, /^E2 (?:moved|around): b\.yml:4 -> b\.yml:6/m); assert.doesNotMatch(moved, /^E\d (?:changed|ambiguous)/m)
    // Another value in its place is no other line that moved there.
    put(root, 'a.js', js([1, 2, 7, 4])); put(root, 'b.yml', yml([1, 2, 7, 4])); const changed = await t.do('recheck'); for (const id of ['E1', 'E2']) assert.match(changed, new RegExp(`^${id} changed: `, 'm'))
    // When the same value stands twice, one of the two may have gone.
    put(root, 'a.js', js([3, 2, 3, 4])); const u = await open(root); await u.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'a.js', lines: 4, expect: P, fact: 'f' }] }); assert.equal(u.ledger().evidence[0].seals.only, undefined); put(root, 'a.js', js([3, 2, 8, 4])); assert.match(await u.do('recheck'), /^E1 (?:changed|ambiguous)/m)
  })

  test('some lines of an entry are found again when another entry comes in above it, however alike the entries are', async () => {
    const entry = name => `    {\n      "name": "${name}",\n      "source": "./plugins/${name}",\n      "policy": {\n        "installation": "AVAILABLE",\n        "authentication": "ON_INSTALL"\n      },\n      "category": "Tools"\n    }`, list = (...names) => `{\n  "plugins": [\n${names.map(entry).join(',\n')}\n  ]\n}\n`
    const root = project({ 'plugins.json': list('alpha', 'beta', 'gamma', 'delta') }), t = await open(root); await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'plugins.json', lines: '21-24', expect: 'gamma', fact: 'f' }, { id: 'E2', path: 'plugins.json', lines: '21-23', expect: 'gamma', fact: 'f' }] })
    put(root, 'plugins.json', list('new', 'alpha', 'beta', 'gamma', 'delta')); const moved = await t.do('recheck'); assert.match(moved, /^E1 moved: plugins\.json:21-24 -> plugins\.json:30-33$/m); assert.match(moved, /^E2 moved: plugins\.json:21-23 -> plugins\.json:30-32$/m); assert.match(moved, /^no claim is affected/m)
    put(root, 'plugins.json', list('new', 'alpha', 'beta', 'other', 'delta')); assert.match(await t.do('recheck'), /^E1 changed: plugins\.json:21-24$/m)
  })

  test('a search that nobody can compare is named with the claims that rest on it, and one that guards the answer is named although another claim cites it', async () => {
    const js = 'function a() {\n  return fee(1)\n}\n', root = project({ 'a.js': js }), scan = (id, find) => ({ id, q: 'Q1', find }), claim = (id, ...supports) => ({ id, q: 'Q1', role: 'absent', text: `${id} says none`, supports }), start = more => ({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'impact', text: 'Is it used?', answer: 'C1' }], ...more })
    const t = await open(root); await t.add(start({ scans: [scan('S1', 'fee('), scan('S2', 'return fee')], sort: [{ q: 'Q1', match: '**', as: 'out', reason: 'r' }], claims: [claim('C1', 'S1', 'S2')] })); age(t, 3); put(root, 'a.js', js.replace('  return', '  if (off) return 0\n  return')); const old = await t.do('recheck'); assert.match(old, /^S1 was recorded by an older version of the plugin/m); assert.match(old, /^not compared: C1 \(S1, S2\)\. These rest on .+ an older version of the plugin recorded/m); assert.match(old, /^no claim is affected by the files/m)
    const u = await open(root); await u.add(start({ scans: [scan('S1', 'oldFee'), scan('S2', 'old_fee'), scan('S3', 'legacyFee')], claims: [claim('C1', 'S1', 'S2'), claim('C2', 'S3')] })); put(root, 'b.js', 'legacyFee(3)\n'); const now = await u.do('recheck'); assert.match(now, /^C2 needs another look: S3 changed$/m); assert.match(now, /^Q1 needs another look: S3 changed\. The answer does not cite it, but it guards the answer$/m)
    // Once the answer itself is named, nothing more has to be said about its question.
    put(root, 'c.js', 'oldFee(3)\n'); const both = await u.do('recheck'); assert.match(both, /^C1 needs another look: S1 changed$/m); assert.doesNotMatch(both, /guards the answer/)
  })

  test('a search that is added again keeps no verdict about a place that changed', async () => {
    const old = 'function old() {\n  return freeLimit\n}\n', root = project({ 'src/a.js': 'use(freeLimit)\n', 'src/b.js': old + 'run(1)\n' }), t = await open(root), scans = [{ id: 'S1', q: 'Q1', find: 'freeLimit' }], unsorted = async count => assert.match(await t.add({ scans }), new RegExp(`^S1 2 hit\\(s\\), \\d+ file\\(s\\) searched, ${count} new`, 'm'))
    const sort = [{ q: 'Q1', match: 'src/a.js', as: 'in', label: 'use' }, { q: 'Q1', match: 'src/b.js', as: 'out', reason: 'nobody calls it' }]; await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'impact', text: 'Where?' }], scans, sort })
    await unsorted(0)
    // Both lines stay, and somebody calls the old function now.
    put(root, 'src/b.js', old + 'old()\n'); put(root, 'src/a.js', 'use(freeLimit)\nrun(2)\n'); await unsorted(1); assert.match(await t.do('show', '--q', 'Q1'), /^src\/b\.js \(1\)$/m); await t.add({ sort }); commit(root, 'call it'); await unsorted(0)
    // A remark is no reason to sort again.
    put(root, 'src/b.js', old + 'old() // twice\n'); await unsorted(0); put(root, 'src/b.js', old + 'old()\n'); await unsorted(0)
    // What an older version of the plugin sorted stays sorted as long as the file is the one that was searched.
    age(t, 3); await unsorted(0); age(t, 3); put(root, 'src/b.js', old + 'old()\nold()\n'); await unsorted(1)
  })

  test('a file with secrets that turns up later may hold the word', async () => {
    const root = project(), t = await open(root), claim = { id: 'C1', q: 'Q1', role: 'absent', text: 'legacyFee is not used', supports: ['S1', 'S2'] }
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'impact', text: 'Is it used?', answer: 'C1' }], scans: [{ id: 'S1', q: 'Q1', find: 'legacyFee' }, { id: 'S2', q: 'Q1', find: 'legacy_fee' }], claims: [claim] }); await t.do('brief', '--for', 'claim-refuter'); assert.match(await t.add({ reviews: [result('B1', 'C1', 'upheld')] }), /C1 confirmed/)
    put(root, 'k8s/secret.yaml', 'a: legacyFee\n'); put(root, 'k8s/server.pem', 'x\n'); const out = await t.do('recheck')
    assert.match(out, /^S1 did not open 1 new file\(s\) that may hold secrets: k8s\/secret\.yaml$/m); assert.match(out, /^C1 needs another look: S1 changed; S2 changed$/m)
  })

  test('a version that was searched without being committed is not taken for the committed one, and a renamed file is still compared', async () => {
    const value = n => ['s3cr', 'etValue', n].join(''), text = (n, extra = '') => `export const conf = {\n  apiKey: "${value(n)}",\n  a: 1,\n  b: 1,\n  c: 1,\n  d: 1,\n  limit: 5000\n}\n${extra}`, root = project({ 'conf.js': text(1) }); put(root, 'conf.js', text(2)); const t = await open(root)
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], scans: [{ id: 'S1', q: 'Q1', find: 'limit' }] }); put(root, 'conf.js', text(1))
    assert.match(await t.do('recheck'), /^S1 finds its lines unchanged in 1 file\(s\) that changed around them: conf\.js$/m)
    assert.match(await t.do('history', '--since', 'S1', '--path', 'conf.js'), /^Whatever was not committed when S1 was recorded is shown here as well\nrecorded in S1:\n {6}7 limit: 5000\nnothing in it is different from \w{10}\. Whatever was not committed then is gone$/m)
    // The commit names the file as it was called then. The ledger remembers what it was called when it was quoted.
    put(root, 'conf.js', text(1).replace('5000', '6000')); const sha = commit(root, 'raise'); git(root, 'mv', 'conf.js', 'settings.js'); commit(root, 'rename'); await t.add({ evidence: [{ id: 'E1', kind: 'commit', commit: sha, path: 'conf.js', expect: 'limit: 6000', fact: 'f' }] })
    assert.deepEqual([t.ledger().evidence[0].named, t.ledger().evidence[0].seen], ['settings.js', git(root, 'rev-parse', 'HEAD')]); assert.doesNotMatch(await t.do('recheck'), /^E1|E1$/m)
    // The first formats did not record which rows of the change they quoted.
    rewrite(t, ledger => { delete ledger.evidence[0].rows }); assert.doesNotMatch(await t.do('recheck'), /^E1|E1$/m)
    const now = text(1).replace('5000', '6000'); put(root, 'settings.js', now + 'run()\n'); assert.match(await t.do('recheck'), /^settings\.js changed outside the function or section around E1$/m); assert.match(await t.do('history', '--since', 'E1'), /^settings\.js, \w{10} -> the file as it is now\n@@ line 7\n/)
    put(root, 'settings.js', now.replace(value(1), value(2))); const out = await t.do('recheck'); assert.match(out, /^settings\.js holds another hidden value than before, outside E1$/m)
  })

  test('what could not be read from the start is no news, and an older record says nothing certain about hidden values', async () => {
    const value = n => ['s3cr', 'etValue', n].join(''), text = n => `export const conf = {\n  apiKey: "${value(n)}",\n  limit: 5000\n}\n`, broken = Buffer.from([0x66, 0x81, 0xff, 0xfe, 0xa0, 0xff, 0x0a]), root = project({ 'conf.js': text(1) }); writeFileSync(join(root, 'old.cs'), broken); commit(root, 'broken'); const t = await open(root)
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'impact', text: 'Where?' }], scans: [{ id: 'S1', q: 'Q1', find: '限度' }, { id: 'S2', q: 'Q1', find: 'limit' }], sort: [{ q: 'Q1', match: '**', as: 'in', label: 'use' }] }); assert.match(await t.do('recheck'), /^nothing changed$/m)
    writeFileSync(join(root, 'new.cs'), broken); assert.match(await t.do('recheck'), /^S1 cannot read 1 more file\(s\): new\.cs \(unknown encoding\)$/m); assert.match(await t.do('history', '--since', 'S1', '--path', 'new.cs'), /^S1 finds nothing in the file as it is now, as far as it can be read$/m); rmSync(join(root, 'new.cs'))
    age(t, 3); assert.match(await t.do('recheck'), /^nothing changed$/m)
    for (const now of [text(2), text(1).replace('  limit', '  other: 1,\n  limit')]) { put(root, 'conf.js', now); assert.match(await t.do('recheck'), /^S2 was recorded by an older version of the plugin, and nobody can tell here whether something around its lines changed in 1 file\(s\): conf\.js$/m) }
  })

  test('a file in an encoding that nobody named is compared sign by sign', async () => {
    const value = n => ['s3cr', 'etValue', n].join(''), php = n => Buffer.from(`<?php\n// caf\xe9\xa0\n$conf = [\n  'password' => '${value(n)}',\n  'a' => 1,\n  'b' => 2,\n  'limit' => 5000,\n];\n`, 'latin1'), root = project(); writeFileSync(join(root, 'conf.php'), php(1)); commit(root, 'conf'); const t = await open(root)
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'impact', text: 'Where?' }], scans: [{ id: 'S1', q: 'Q1', find: "'limit'" }], sort: [{ q: 'Q1', match: '**', as: 'in', label: 'use' }] }); assert.match(await t.do('recheck'), /^nothing changed$/m)
    writeFileSync(join(root, 'conf.php'), php(2)); assert.match(await t.do('recheck'), /^S1 finds its lines unchanged in 1 file\(s\) that changed around them: conf\.php$/m)
    const out = await t.do('history', '--since', 'S1', '--path', 'conf.php'); assert.match(out, /^\+ {5}4 {3}'password' => '\*{4}', \(a hidden value in it is new or changed\)$/m); assert.ok(!out.includes(value(1)) && !out.includes(value(2)) && !out.includes('What was not committed'))
  })

  test('a remark that changed beside values that nobody can compare is told by every command', async () => {
    const value = ['s3cr', 'etValue'].join(''), text = remark => `// ${remark}\nexport const conf = {\n  apiKey: "${value}"\n}\nexport function fee(total) {\n  return total >= 5000 ? 0 : 550\n}\n`, root = project(); put(root, 'conf.js', text('old')); const t = await open(root)
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'explain', text: 'q' }], evidence: [{ id: 'E1', path: 'conf.js', lines: 6, expect: '5000', fact: 'f' }], scans: [{ id: 'S1', q: 'Q1', find: 'total >=' }] }); handOn(t)
    const told = [/^conf\.js has other remarks, blanks or looks than before, as far as anybody can tell, outside E1$/m, /^S1 finds its lines unchanged in 1 file\(s\) with other remarks, blanks or looks than before, as far as anybody can tell: conf\.js$/m], unsure = [/^conf\.js holds hidden values, and nobody can tell here whether one of them changed, outside E1$/m, /^S1 finds lines in 1 file\(s\) with hidden values, and nobody can tell here whether one of the values changed: conf\.js$/m]
    let out = await t.do('recheck'); for (const pattern of unsure) assert.match(out, pattern); for (const pattern of told) assert.doesNotMatch(out, pattern); assert.doesNotMatch(await t.do('show'), told[0])
    put(root, 'conf.js', text('new')); out = await t.do('recheck'); for (const pattern of [...told, ...unsure]) assert.match(out, pattern); assert.match(await t.do('show'), told[0]); out = await t.do('report'); for (const pattern of told) assert.match(out, pattern); for (const pattern of unsure) assert.doesNotMatch(out, pattern)
  })

  test('a hidden value that changed is told, in the line that was found, beside it and near a commit', async () => {
    const value = n => ['s3cr', 'etValue', n].join(''), text = (a, b) => `export const conf = {\n  apiKey: "${value(a)}",\n  limit: 5000,\n  a: 1,\n  b: 2,\n  c: 3,\n  password: "${value(b)}"\n}\n`, root = project({ 'conf.js': text(1, 1).replace('5000', '6000') })
    put(root, 'conf.js', text(1, 1)); const sha = commit(root, 'lower the limit'), t = await open(root)
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'impact', text: 'Where?' }], evidence: [{ id: 'E1', kind: 'commit', commit: sha, path: 'conf.js', expect: 'limit: 5000', fact: 'f' }], scans: [{ id: 'S1', q: 'Q1', find: 'apiKey' }], sort: [{ q: 'Q1', match: '**', as: 'in', label: 'use' }] })
    assert.match(await t.do('recheck'), /^nothing changed$/m)
    put(root, 'conf.js', text(1, 2)); let out = await t.do('recheck'); assert.match(out, /^conf\.js holds another hidden value than before, outside E1$/m); assert.match(out, /^S1 finds its lines unchanged in 1 file\(s\) that changed around them: conf\.js$/m)
    put(root, 'conf.js', text(2, 1)); out = await t.do('recheck'); assert.match(out, /^S1 1 -> 1 hit\(s\)\n {2}~ conf\.js:2 apiKey: "\*\*\*\*", \(a hidden value in it changed\)$/m); assert.match(out, /^Q1 needs another look: S1 changed/m); assert.ok(!out.includes(value(2)))
    // The same search, added again, still knows the version. A line that also went to another place is named once.
    put(root, 'conf.js', text(1, 1)); await t.add({ scans: [{ id: 'S1', q: 'Q1', find: 'apiKey' }], sort: [{ q: 'Q1', match: '**', as: 'out', reason: 'a setting' }] }); put(root, 'conf.js', text(2, 1)); assert.match(await t.do('recheck'), /^ {2}~ conf\.js:2 .+ \(a hidden value in it changed\)$/m)
    put(root, 'conf.js', text(2, 1).replace('conf =', 'settings =')); out = await t.do('recheck'); assert.equal(out.match(/^ {2}~ conf\.js:2 /gm).length, 1); put(root, 'conf.js', text(2, 1))
    // Searched before it was committed, and handed on: nobody can tell what stood there, and nobody claims to know.
    const later = await open(root); await later.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'impact', text: 'Where?' }], evidence: [{ id: 'E1', kind: 'commit', commit: sha, path: 'conf.js', expect: 'limit: 5000', fact: 'f' }], scans: [{ id: 'S1', q: 'Q1', find: 'apiKey' }], sort: [{ q: 'Q1', match: '**', as: 'in', label: 'use' }] })
    assert.match(await later.do('recheck'), /^nothing changed$/m); put(root, 'conf.js', text(3, 1)); out = await later.do('recheck'); assert.match(out, /^conf\.js holds another hidden value than before, outside E1$/m); assert.match(out, /^ {2}~ conf\.js:2 .+ \(a hidden value in it changed\)$/m); handOn(later)
    for (const now of [text(2, 1), text(3, 1)]) { put(root, 'conf.js', now); out = await later.do('recheck'); assert.match(out, /^S1 finds lines in 1 file\(s\) with hidden values, and nobody can tell here whether one of the values changed: conf\.js$/m); assert.match(out, /^conf\.js holds hidden values, and nobody can tell here whether one of them changed, outside E1$/m); assert.doesNotMatch(out, /needs another look/) }
    put(root, 'conf.js', text(3, 1).replace('c: 3', 'c: 4')); out = await later.do('recheck'); assert.match(out, /^S1 finds its lines unchanged in 1 file\(s\) that changed around them: conf\.js\nS1 finds lines in 1 file\(s\) with hidden values, and nobody can tell here whether one of the values changed: conf\.js$/m); put(root, 'conf.js', text(2, 1))
    // Searched again on that machine, the line has a seal of its own there. The quotation still has the old one.
    await later.add({ scans: [{ id: 'S1', q: 'Q1', find: 'apiKey' }] }); out = await later.do('recheck'); assert.doesNotMatch(out, /^S1/m); assert.match(out, /^conf\.js holds hidden values, and nobody can tell here whether one of them changed, outside E1$/m)
    // A file that no commit holds
    put(root, 'more.js', `const more = { apiKey: "${value(4)}" }\n`); await later.add({ scans: [{ id: 'S2', q: 'Q1', find: 'const more' }], sort: [{ q: 'Q1', match: 'more.js', as: 'in', label: 'use' }] }); assert.doesNotMatch(await later.do('recheck'), /^S2/m); put(root, 'more.js', `const more = { apiKey: "${value(5)}" }\n`); assert.match(await later.do('recheck'), /^ {2}~ more\.js:1 .+ \(a hidden value in it changed\)$/m); handOn(later); assert.match(await later.do('recheck'), /^S2 finds lines in 1 file\(s\) with hidden values, .+: more\.js$/m)
    assert.match(await later.do('show'), /^Q1 /m)
  })

  test('of many new lines the first ones are shown, and the files of the others are named', async () => {
    const root = project({ 'a.js': 'fee()\n' }), t = await open(root); await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'impact', text: 'Where?' }], scans: [{ id: 'S1', q: 'Q1', find: 'fee' }] })
    put(root, 'b.js', 'fee()\n'.repeat(39)); assert.doesNotMatch(await t.do('recheck'), / more/); put(root, 'c.js', 'fee()\n'.repeat(4)); put(root, 'd.js', 'fee()\n')
    assert.match(await t.do('recheck'), /^S1 1 -> 45 hit\(s\)\n(?: {2}\+ b\.js:\d+ fee\(\)\n){39} {2}\+ c\.js:1 fee\(\)\n {2}\.\.\. 4 more in c\.js, d\.js\n/m)
  })

  test('a file whose lines changed is not named a second time, and a long list of files is cut', async () => {
    const files = Object.fromEntries(['a', 'b', 'c', ...Array.from({ length: 20 }, (_, i) => 'd' + String(i).padStart(2, '0'))].map(name => [`${name}.js`, 'function run() {\n  use(freeLimit)\n  use(freeLimit + 1)\n}\nlog(1)\n'])), root = project(files), t = await open(root)
    await t.add({ title: 't', request: 'r', questions: [{ id: 'Q1', type: 'impact', text: 'Where?', answer: 'C1' }], scans: [{ id: 'S1', q: 'Q1', find: 'freeLimit' }], sort: [{ q: 'Q1', match: '**', as: 'in', label: 'use' }, { q: 'Q1', match: 'c.js', as: 'out', reason: 'never runs' }], claims: [{ id: 'C1', q: 'Q1', role: 'complete', text: 'here', supports: ['S1'] }] })
    for (const [name, text] of Object.entries(files)) put(root, name, text.replace('log(1)', 'log(2)')); let out = await t.do('recheck'); assert.match(out, /^S1 finds its lines unchanged in 23 file\(s\) that changed around them: a\.js, b\.js, c\.js, d00\.js, .+, d16\.js and 3 more$/m)
    assert.match(await t.do('report'), /^S1 finds its lines unchanged in 23 file/m); assert.match(t.read('report.md'), /ほかの所（すぐ隣の行のこともある）が変わっている: `a\.js`（S1）、.+、`d04\.js`（S1） ほか 15 件。/)
    put(root, 'a.js', files['a.js'] + 'use(freeLimit)\n'); put(root, 'b.js', files['b.js'].replace('  use(freeLimit + 1)\n', '')); put(root, 'c.js', files['c.js'].replace('function run', 'function walk')); out = await t.do('recheck'); assert.match(out, /^S1 finds its lines unchanged in 20 file\(s\) that changed around them: d00\.js, .+, d19\.js$/m); assert.equal(out.match(/^ {2}[+~-] /gm).length, 4)
  })

  test('a quotation that fits several places names none, and a search that finds too much says so', async () => {
    const text = 'a one\nvalue = 1\nb two\n', root = project({ 'a.ini': text }), t = await open(root)
    await t.add({ ...base, evidence: [fee, { id: 'E2', path: 'a.ini', lines: 2, expect: 'value', fact: 'f' }], scans: [{ id: 'S1', q: 'Q1', find: 'value =' }], sort: [{ q: 'Q1', match: '**', as: 'in', label: 'use' }] })
    put(root, 'a.ini', 'x\n' + text + text); assert.match(await t.do('recheck'), /^E2 ambiguous: a\.ini:2$/m)
    put(root, 'a.ini', 'value = 1\n'.repeat(2100)); const out = await t.do('recheck'); assert.match(out, /^S1 failed: finds too many lines now \(2100\)$/m); assert.match(out, /^Q1 needs another look: S1 failed\. No claim cites it, but it guards the answer$/m)
  })
})
