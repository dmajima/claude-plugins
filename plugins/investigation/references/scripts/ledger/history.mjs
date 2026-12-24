// What "git log" and "git show" tell, read without the programs that the settings of a repository can start. Hosts ask before every
// such command in a copy, and this one is allowed already. Secrets and the addresses of people are hidden, and nobody is named.
import { changeOf } from './change.mjs'
import { cleanPath, decode, InputError, isSecretFile, LIMITS, locate, need, parseRange, readFile, toLines } from './files.mjs'
import { mask, maskPatch } from './mask.mjs'

const EDGE = ' (the history of this copy begins here, so this commit seems to have written everything)'
const read = bytes => decode(bytes)?.text ?? bytes.toString('latin1')
const most = (rows, limit, rest) => rows.length > limit ? [...rows.slice(0, limit), `... ${rest ?? rows.length - limit + ' more'}`] : rows

export function listCommits(repo, { path, lines, find, at, limit = 30 }, known) {
  need(!lines || (path && !find), '--lines goes with --path, and without --find')
  need(find === undefined || (find.trim() && find.length <= 200 && !/[\r\n]/.test(find)), 'give --find one short word')
  const start = repo.commitOf(at ?? 'HEAD'), wish = path && cleanPath(path), range = lines && parseRange(lines), shifted = range && !at && isEdited(repo, wish)
  // Only the history of a single file goes on under its earlier name.
  const follow = wish && !range && repo.blob(start, wish) ? ['--follow'] : []
  const out = repo.raw('log', `--max-count=${limit + 1}`, '--format=%H%x09%cI%x09%s', '--no-ext-diff', '--no-textconv', ...(find ? ['-S' + find] : []), ...(range ? ['-s', `-L${range[0]},${range[1]}:${wish}`] : follow), start, ...(wish && !range ? ['--', wish] : []))
  const rows = toLines(read(out)).filter(Boolean).map(row => {
    const [id, date, ...subject] = row.split('\t')
    return `${id.slice(0, 10)} ${date.slice(0, 10)} ${mask(subject.join(' '), { known, people: true })}${repo.isEdge(id) ? EDGE : ''}`
  })
  const told = rows.length ? most(rows, limit, 'there are older ones. Raise --limit, or narrow it with --path') : ['no commit fits' + reasonFor(repo, start, wish, find)]
  return shifted ? [`${wish} has changes that are not committed. These numbers count in the last commit, where other words may stand at ${lines}`, ...told] : told
}

function isEdited(repo, path) {
  try { return !repo.isCommitted(path, decode(readFile(locate(repo.root, path).full, LIMITS.fileBytes))?.text ?? '', undefined) } catch (error) { if (error instanceof InputError) return false; throw error }
}

// Nothing found can mean that the question was put in the wrong way.
function reasonFor(repo, version, path, find) {
  const names = () => read(repo.raw('ls-tree', '-r', '-z', '--name-only', '--full-tree', version)).split('\0'), isThere = path && repo.raw('ls-tree', version, '--', path).length > 0
  if (path && !isThere) {
    const near = names().find(name => (name + '/').toLowerCase().startsWith(path.toLowerCase() + '/'))
    return near ? `. Upper and lower case matter: ${near.slice(0, path.length)}` : `. There is no ${path} in this version`
  }
  if (!/[^\x00-\x7f]/.test(find ?? '')) return ''
  const bytes = path && repo.blob(version, path), encoding = bytes && decode(bytes)?.encoding
  return encoding === 'utf-8' ? '' : `. Git looks for "${find}" in UTF-8 only, and ${encoding ? `${path} is written in ${encoding}` : 'a file in Shift_JIS or EUC-JP never matches'}. Search for a word of ASCII letters, or list the commits of the file with --path and read them`
}

export function showCommit(repo, name, path, known) {
  const commit = repo.commitOf(name), [date, ...message] = toLines(read(repo.raw('show', '-s', '--format=%cI%n%B', commit)))
  const head = `${commit.slice(0, 10)} ${date.slice(0, 10)}`
  if (path) {
    const wish = cleanPath(path)
    need(!isSecretFile(wish), 'files that hold secrets are not shown: ' + wish)
    const change = changeOf(repo, commit, wish)
    return [head, ...most(toLines(maskPatch(change.text, { ...change, known })), 200)]
  }
  const words = most(toLines(mask(message.join('\n').trim(), { known, people: true })), 60)
  if (repo.isEdge(commit)) return [head + EDGE, ...words]
  const files = read(repo.raw('show', '--format=', '--name-status', '-M', '-m', '--first-parent', '--no-ext-diff', '--no-textconv', commit)).split('\n').filter(Boolean).map(row => '  ' + row.replaceAll('\t', ' '))
  return [head, ...words, 'changed:', ...most(files, 60)]
}
