// What "git log" and "git show" tell, read without the programs that the settings of a repository can start. Hosts ask before every
// such command in a copy, and this one is allowed already. Secrets and the addresses of people are hidden, and nobody is named.
import { changeOf } from './change.mjs'
import { cleanPath, decode, isSecretFile, need, parseRange, toLines } from './files.mjs'
import { mask, maskPatch } from './mask.mjs'

const EDGE = ' (the history of this copy begins here, so this commit seems to have written everything)'
const read = bytes => decode(bytes)?.text ?? bytes.toString('latin1')
const most = (rows, limit, rest) => rows.length > limit ? [...rows.slice(0, limit), `... ${rest ?? rows.length - limit + ' more'}`] : rows

export function listCommits(repo, { path, lines, find, at, limit = 30 }, known) {
  need(!lines || (path && !find), '--lines goes with --path, and without --find')
  need(find === undefined || (find.trim() && find.length <= 200 && !/[\r\n]/.test(find)), 'give --find one short word')
  const start = repo.commitOf(at ?? 'HEAD'), wish = path && cleanPath(path), range = lines && parseRange(lines)
  // Only the history of a single file goes on under its earlier name.
  const follow = wish && !range && repo.blob(start, wish) ? ['--follow'] : []
  const out = repo.raw('log', `--max-count=${limit + 1}`, '--format=%H%x09%cI%x09%s', '--no-ext-diff', '--no-textconv', ...(find ? ['-S' + find] : []), ...(range ? ['-s', `-L${range[0]},${range[1]}:${wish}`] : follow), start, ...(wish && !range ? ['--', wish] : []))
  const rows = toLines(read(out)).filter(Boolean).map(row => {
    const [id, date, ...subject] = row.split('\t')
    return `${id.slice(0, 10)} ${date.slice(0, 10)} ${mask(subject.join(' '), { known, people: true })}${repo.isEdge(id) ? EDGE : ''}`
  })
  return rows.length ? most(rows, limit, 'there are older ones. Raise --limit, or narrow it with --path') : ['no commit fits']
}

export function showCommit(repo, name, path, known) {
  const commit = repo.commitOf(name), [date, ...message] = toLines(read(repo.raw('show', '-s', '--format=%cI%n%B', commit)))
  const head = `${commit.slice(0, 10)} ${date.slice(0, 10)}`
  if (path) {
    const wish = cleanPath(path)
    need(!isSecretFile(wish), 'files that hold secrets are not shown: ' + wish)
    return [head, ...most(toLines(maskPatch(changeOf(repo, commit, wish).text, { path: wish, known })), 200)]
  }
  const words = most(toLines(mask(message.join('\n').trim(), { known, people: true })), 60)
  if (repo.isEdge(commit)) return [head + EDGE, ...words]
  const files = read(repo.raw('show', '--format=', '--name-status', '-M', '-m', '--first-parent', '--no-ext-diff', '--no-textconv', commit)).split('\n').filter(Boolean).map(row => '  ' + row.replaceAll('\t', ' '))
  return [head, ...words, 'changed:', ...most(files, 60)]
}
