// What one commit changed in one file, and whether that change is still there.
import { contentOf, decode, hideValues, InputError, isEnvFile, LIMITS, locate, natureOf, need, readFile, toLines, unify } from './files.mjs'

// Lines of the change that stand this close to the expected words are followed.
const NEAR = 5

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
  const head = unify(bytes.subarray(0, body || bytes.length).toString('utf8')), text = head + unify(patch.text)
  const lines = toLines(text), first = body ? toLines(head).length : lines.length
  const signs = lines.map((line, i) => i >= first && /^[+-]/.test(line) ? line[0] : '')
  const own = lines.filter((_, i) => signs[i]).map(line => line.slice(1))
  // A picture, a workbook or a changed file mode has no lines. Such a commit says that something changed, not what.
  return { text, lines, signs, nature: own.some(line => line.trim()) ? natureOf(path, own) : 'other' }
}

// The line that holds the expected words. Prefer one that was changed to an equal word in the lines around it.
export function lineOf({ lines, signs }, expect) {
  if (!expect) return 0
  const changed = lines.findIndex((line, i) => signs[i] && line.includes(expect))
  return changed >= 0 ? changed : lines.findIndex(line => line.includes(expect))
}

// Added lines must still be in the file, and removed lines must not be back. Count the places, because a line may occur twice.
export function follow(repo, path, { lines, signs }, hit, encoding) {
  const changed = lines.flatMap((_, i) => signs[i] ? [i] : [])
  const start = changed.toSorted((a, b) => Math.abs(a - hit) - Math.abs(b - hit))[0]
  const group = changed.filter(i => Math.abs(i - start) <= NEAR && lines.slice(Math.min(i, start), Math.max(i, start)).every((_, k) => signs[Math.min(i, start) + k]))
  const pick = sign => group.filter(i => signs[i] === sign && lines[i].slice(1).trim()).map(i => lines[i].slice(1))
  const added = pick('+').length > 0, block = pick(added ? '+' : '-').join('\n')
  const wanted = (isEnvFile(path) ? hideValues(block) : block).split('\n').map(line => line.trim())
  const present = presentLines(repo, path, encoding), rows = present.flatMap((line, i) => line.trim() ? [[line.trim(), i + 1]] : [])
  // A line that was put into a comment is gone, although its text is still there.
  const places = rows.filter((_, at) => wanted.every((line, i) => rows[at + i]?.[0] === line) && natureOf(path, present, rows[at][1], rows[at + wanted.length - 1][1]) !== 'comment').length
  return { added, places, stands: added ? places > 0 : places === 0 }
}

function presentLines(repo, path, encoding) {
  try {
    const bytes = readFile(locate(repo.root, path).full, LIMITS.fileBytes)
    try { return toLines(contentOf(path, bytes).text) } catch { return toLines(contentOf(path, bytes, encoding).text) }
  } catch (error) {
    if (error instanceof InputError) return []
    throw error
  }
}
