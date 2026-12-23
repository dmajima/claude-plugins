// What one commit changed in one file, and whether that change is still there.
import { contentOf, decode, InputError, LIMITS, locate, need, readFile, toLines, unify } from './files.mjs'
import { compare, describe, findLoosely, isAlive, isTelling } from './place.mjs'

export function changeOf(repo, commit, path, encoding) {
  // A merge is shown as what it brought into the branch.
  const show = (...options) => repo.raw('show', '--format=', '-m', '--first-parent', '--no-ext-diff', '--no-textconv', '--no-color', ...options, commit, '--', path)
  // The rules for secret files look at one name, so a folder must not bring in others.
  const changed = show('--name-only', '-z')?.toString('utf8').split('\0').filter(Boolean) ?? []
  need(changed.length, `commit ${commit.slice(0, 8)} does not change ${path}`)
  need(changed.length === 1 && changed[0] === path, `"path" must be one file. Below it this commit changes ${changed.slice(0, 5).join(', ')}`)
  // Git writes the path as UTF-8 above the change, which has the encoding of the file.
  const bytes = show('-U2'), body = bytes.indexOf('\n@@') + 1
  const patch = body ? decode(bytes.subarray(body), encoding) : { text: '' }
  need(patch, 'cannot decode this change. Give "encoding"')
  const head = unify(bytes.subarray(0, body || bytes.length).toString('utf8')), text = head + unify(patch.text), lines = toLines(text)
  // The sign of each line, and its number in the file: after the commit for "+", before it for "-".
  const signs = [], numbers = []
  let before = 0, after = 0
  for (const [i, line] of lines.entries()) {
    const hunk = body && i >= toLines(head).length
    const start = hunk && /^@@ -(\d+)(?:,\d+)? \+(\d+)/.exec(line)
    if (start) [before, after] = [Number(start[1]), Number(start[2])]
    signs.push(hunk && !start && /^[+-]/.test(line) ? line[0] : '')
    numbers.push(signs[i] === '+' ? after : signs[i] === '-' ? before : 0)
    if (hunk && !start && /^[+ ]/.test(line)) after++
    if (hunk && !start && /^[- ]/.test(line)) before++
  }
  return { commit, path, encoding, text, lines, signs, numbers }
}

// The line that holds the expected words. Prefer one that was changed to an equal word in the lines around it.
export function lineOf({ lines, signs }, expect) {
  if (!expect) return 0
  const changed = lines.findIndex((line, i) => signs[i] && line.includes(expect))
  return changed >= 0 ? changed : lines.findIndex(line => line.includes(expect))
}

// Quote as much around the expected words as is still there: a page, a few lines, or the line itself.
export function settle(repo, change, hit) {
  const pages = [[12, 24], [5, 6], [0, 1]].map(([up, down]) => [Math.max(0, hit - up), Math.min(change.lines.length, hit + down)])
  let first
  for (const rows of pages) {
    const result = { rows, ...follow(repo, change, rows, hit) }
    if (result.stands) return result
    first ??= result
  }
  return first
}

// Every added line in the given rows must still be there, and no removed line may be back.
export function follow(repo, { commit, path, encoding, lines, signs, numbers }, [from, to], hit) {
  const runs = []
  for (let i = from; i < to; i++) {
    if (!signs[i] || !lines[i].slice(1).trim()) continue
    const run = runs.at(-1)
    // Blank lines do not end a run, and a run is one block of the file.
    if (run?.sign === signs[i] && lines.slice(run.end, i).every((line, k) => k === 0 || (signs[run.end + k] === signs[i] && !line.slice(1).trim()))) { run.end = i; run.lines[1] = numbers[i] } else runs.push({ sign: signs[i], end: i, lines: [numbers[i], numbers[i]] })
  }
  // A picture, a workbook or a changed file mode has no lines. Such a commit says that something changed, not what.
  if (!runs.length) return { nature: 'other', stands: false }
  // One line of a removed block that came back on its own is enough, when it is the line in question.
  if (signs[hit] === '-' && hit >= from && hit < to) runs.push({ sign: '-', end: hit, lines: [numbers[hit], numbers[hit]] })
  const read = bytes => { try { return contentOf(path, bytes) } catch (error) { if (error instanceof InputError) return contentOf(path, bytes, encoding); throw error } }
  const after = repo.blob(commit, path), before = runs.some(run => run.sign === '-') ? repo.blob(commit + '^1', path) : null, now = present(repo, commit, path)
  const natures = [], stand = runs.map(({ sign, lines: range }) => {
    const source = sign === '+' ? after : before, content = read(source), all = content.text.split('\n'), block = all.slice(range[0] - 1, range[1])
    const item = { lines: range, excerpt: block.join('\n'), encoding: content.encoding, ...describe(path, all, all, range, block.join('\n')) }
    natures.push(item.nature)
    const alive = bytes => Boolean(bytes) && isAlive(compare(item, path, bytes, source).state)
    if (sign === '+') return alive(now)
    // Some removed words are still there right after the commit, for example where it only indented them. They tell nothing.
    const count = bytes => bytes ? findLoosely(read(bytes).text.split('\n'), block).length : 0
    return alive(after) || !(alive(now) || (isTelling(item.excerpt) && count(now) > count(after)))
  })
  return { nature: natures.find(nature => nature === 'code') ?? natures[0], stands: stand.every(Boolean) }
}

// The file as it is now, also under a name that it got after the commit.
function present(repo, commit, path) {
  const open = name => { try { return readFile(locate(repo.root, name).full, LIMITS.fileBytes) } catch (error) { if (error instanceof InputError) return null; throw error } }
  const here = open(path)
  if (here) return here
  const names = repo.attempt('diff', '--no-ext-diff', '--no-textconv', '--name-status', '-z', '-M', '--diff-filter=R', commit, 'HEAD')?.toString('utf8').split('\0') ?? []
  const at = names.findIndex((name, i) => i % 3 === 1 && name === path)
  return at < 0 ? null : open(names[at + 1])
}
