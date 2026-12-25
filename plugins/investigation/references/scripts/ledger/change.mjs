// What one commit changed in one file, and whether that change is still there.
import { decode, InputError, LIMITS, locate, natureOf, need, readFile, toLines, unify } from './files.mjs'
import { aroundOf, fileOf, isSetting, isVeiled, NOWHERE, scopeOf, sectionOf } from './outline.mjs'
import { compare, describe, findLoosely, isAlive, isTelling, linesOf, secretsOf } from './place.mjs'

export function changeOf(repo, commit, path, encoding) {
  need(!repo.isEdge(commit), `the history of this copy begins with ${commit.slice(0, 8)}, which seems to add every line. What it changed cannot be told without the whole history`)
  // A merge is shown as what it brought into the branch.
  const show = (...options) => repo.raw('show', '--format=', '-m', '--first-parent', '--no-ext-diff', '--no-textconv', '--no-color', ...options, '--end-of-options', commit, '--', path)
  // The rules for secret files look at one name, so a folder must not bring in others.
  const changed = show('--name-only', '-z')?.toString('utf8').split('\0').filter(Boolean) ?? []
  if (!changed.length) {
    const others = repo.raw('show', '--format=', '-m', '--first-parent', '--no-ext-diff', '--no-textconv', '--name-only', '-z', '--end-of-options', commit).toString('utf8').split('\0').filter(Boolean), near = others.find(name => name.toLowerCase() === path.toLowerCase())
    need(false, `commit ${commit.slice(0, 8)} does not change ${path}. ${near ? `Upper and lower case matter: ${near}` : `It changes ${others.slice(0, 5).join(', ')}${others.length > 5 ? ` and ${others.length - 5} more` : ''}`}`)
  }
  need(changed.length === 1 && changed[0] === path, `"path" must be one file. Below it this commit changes ${changed.slice(0, 5).join(', ')}`)
  // Git writes the path as UTF-8 above the change, which has the encoding of the file.
  const bytes = show('-U2'), body = bytes.indexOf('\n@@') + 1
  const side = version => { try { const all = repo.blob(version, path); return all && all.length <= LIMITS.fileBytes ? decode(all, encoding) : null } catch (error) { if (error instanceof InputError) return null; throw error } }
  const old = body ? side(commit + '^1') : null, now = body ? side(commit) : null, sure = [now, old].find(text => text && !text.lossy)
  let patch = body ? decode(bytes.subarray(body), encoding) : { text: '' }
  // A few lines may fit another encoding by chance. The whole file tells which one it is.
  if (!encoding && sure && patch?.encoding !== sure.encoding) { const again = decode(bytes.subarray(body), sure.encoding); if (!again.lossy) patch = again }
  need(patch, 'cannot decode this change. Give "encoding"')
  const head = unify(bytes.subarray(0, body || bytes.length).toString('utf8')), text = head + unify(patch.text), lines = toLines(text)
  // The sign of each line, and its number in the file: after the commit for "+", before it for "-". `places` tells for both where that is after the commit.
  const signs = [], numbers = [], places = []
  let before = 0, after = 0
  for (const [i, line] of lines.entries()) {
    const hunk = body && i >= toLines(head).length
    const start = hunk && /^@@ -(\d+)(?:,\d+)? \+(\d+)/.exec(line)
    if (start) [before, after] = [Number(start[1]), Number(start[2])]
    signs.push(hunk && !start && /^[+-]/.test(line) ? line[0] : '')
    numbers.push(signs[i] === '+' ? after : signs[i] === '-' ? before : 0)
    places.push(after)
    if (hunk && !start && /^[+ ]/.test(line)) after++
    if (hunk && !start && /^[- ]/.test(line)) before++
  }
  return { commit, path, encoding, text, lines, signs, numbers, places, before: old && unify(old.text), after: now && unify(now.text) }
}

// The line that holds the expected words. What was added says more than what was removed, and both say more than an equal word in the lines around them.
export function lineOf({ lines, signs }, expect) {
  if (!expect) return 0
  return ['+', '-', null].map(sign => lines.findIndex((line, i) => (sign === null || signs[i] === sign) && line.includes(expect))).find(i => i >= 0) ?? -1
}

// Quote as much around the expected words as is still there: a page, a few lines, or the line itself. A removed line stands together with what took its place.
export function settle(repo, change, hit, memory) {
  const pages = [[12, 24], [5, 6], [0, 1]].map(([up, down]) => [Math.max(0, hit - up), Math.min(change.lines.length, hit + down)])
  if (change.signs[hit] === '-') {
    let to = hit + 1
    while (change.signs[to]) to++
    pages[2] = [hit, Math.min(to, hit + 24)]
  }
  let first
  for (const rows of pages) {
    const result = { rows, ...follow(repo, change, rows, hit, memory) }
    if (result.stands) return result
    first ??= result
  }
  return first
}

// Every added line in the given rows must still be there, and no removed line may be back. "veil" seals the hidden values of the file as it is now.
export function follow(repo, { commit, path, encoding, lines, signs, numbers, places }, [from, to], hit, memory) {
  const runs = []
  for (let i = from; i < to; i++) {
    if (!signs[i] || !lines[i].slice(1).trim()) continue
    const run = runs.at(-1)
    // Blank lines do not end a run, and a run is one block of the file.
    if (run?.sign === signs[i] && lines.slice(run.end, i).every((line, k) => k === 0 || (signs[run.end + k] === signs[i] && !line.slice(1).trim()))) { run.end = i; run.lines[1] = numbers[i] } else runs.push({ sign: signs[i], end: i, lines: [numbers[i], numbers[i]], place: places[i] })
  }
  // A picture, a workbook or a changed file mode has no lines. Such a commit says that something changed, not what.
  if (!runs.length) return { nature: 'other', stands: false }
  // One line of a removed block that came back on its own is enough, when it is the line in question.
  if (signs[hit] === '-' && hit >= from && hit < to) runs.push({ sign: '-', end: hit, lines: [numbers[hit], numbers[hit]], place: places[hit] })
  const read = bytes => { try { return linesOf(path, bytes) } catch (error) { if (error instanceof InputError) return linesOf(path, bytes, encoding); throw error } }
  const after = repo.blob(commit, path), before = runs.some(run => run.sign === '-') ? repo.blob(commit + '^1', path) : null, now = present(repo, commit, path)
  // A submodule or a link has no content of its own.
  if ((!after && runs.some(run => run.sign === '+')) || (!before && runs.some(run => run.sign === '-'))) return { nature: 'other', stands: false }
  const named = now && nameNow(repo, commit, path)
  // Where words were taken away, others may bring back what they did. So the place they stood at is watched as well, by a line above it or below it that is still there.
  const watch = place => {
    const all = read(after).lines, near = [place - 1, place, place - 2, place + 1].filter(n => all[n - 1]?.trim()).sort((a, b) => isTelling(all[b - 1]) - isTelling(all[a - 1]))
    const found = near.map(n => compare({ lines: [n, n], excerpt: all[n - 1], encoding, ...describe(path, all, all, [n, n], all[n - 1]) }, path, now, after)).find(({ state }) => isAlive(state))
    around.push(found ? aroundOf(named, read(now).lines, found.lines) : NOWHERE)
  }
  const natures = [], around = [], stand = runs.map(({ sign, lines: range, place }) => {
    const source = sign === '+' ? after : before, content = read(source), all = content.lines, block = all.slice(range[0] - 1, range[1])
    const item = { lines: range, excerpt: block.join('\n'), encoding: content.encoding, ...describe(path, all, all, range, block.join('\n')) }
    natures.push(item.nature)
    const alive = bytes => Boolean(bytes) && isAlive(compare(item, path, bytes, source).state)
    if (sign === '+') {
      const found = now && compare(item, path, now, source)
      if (!found || !isAlive(found.state)) return false
      around.push(aroundOf(named, read(now).lines, found.lines))
      return true
    }
    if (now && after) watch(place)
    // Some removed words are still there right after the commit, for example where it only indented them. They tell nothing.
    const placesIn = bytes => bytes ? findLoosely(read(bytes).lines, block) : []
    // A setting is known by the names above it. The same words below another name are another setting. In JSON the comma behind it only tells whether another one follows.
    if (isSetting(path) && (item.scope.split(':')[1] || isTelling(item.excerpt) || /^\s*["']?[\w.-]+["']?\s*[:=]/.test(item.excerpt))) {
      const bare = lines => /\.json\w?$/i.test(path) ? lines.map(line => line.replace(/,\s*$/, '')) : lines, section = sectionOf(all, range[0], path)
      const under = bytes => bytes ? findLoosely(bare(read(bytes).lines), bare(block)).filter(from => scopeOf(read(bytes).lines, from, path) === item.scope && sectionOf(read(bytes).lines, from, path) === section).length : 0
      return under(now) <= under(after)
    }
    return alive(after) || !(alive(now) || (isTelling(item.excerpt) && placesIn(now).length > placesIn(after).length))
  })
  // The line in question tells more than the rest of the change around it.
  const own = runs.findIndex(run => run.sign === signs[hit] && numbers[hit] >= run.lines[0] && numbers[hit] <= run.lines[1]), said = signs[hit] && own >= 0 && natureOf(path, read(signs[hit] === '+' ? after : before).lines, numbers[hit], numbers[hit])
  return { nature: said || (natures.find(nature => nature === 'code') ?? natures[0]), stands: stand.every(Boolean), ...(around.length && { near: around.join(' ') }), ...(now && { ...fileOf(read(now).lines, named), ...(isVeiled(read(now).lines, named) && { veil: memory?.seal(secretsOf(named, read(now).lines.join('\n'))) ?? '' }), ...(named !== path && { named }), ...(repo.isCommitted(named, read(now).lines.join('\n'), encoding) && { seen: repo.head }) }) }
}

// The name that a file got between a commit and a later one, when Git can tell.
export function renamedTo(repo, commit, path, later = 'HEAD') {
  const names = repo.attempt('diff', '--no-ext-diff', '--no-textconv', '--name-status', '-z', '-M', '--diff-filter=R', '--end-of-options', commit, later)?.toString('utf8').split('\0') ?? []
  const at = names.findIndex((name, i) => i % 3 === 1 && name === path)
  return at < 0 ? null : names[at + 1]
}

// The file as it is now, also under another name.
const open = (repo, name) => { try { return readFile(locate(repo.root, name).full, LIMITS.fileBytes) } catch (error) { if (error instanceof InputError) return null; throw error } }
export const nameNow = (repo, commit, path) => open(repo, path) ? path : renamedTo(repo, commit, path) ?? path
const present = (repo, commit, path) => open(repo, nameNow(repo, commit, path))
