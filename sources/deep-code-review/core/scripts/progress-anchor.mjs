// Both plugins ship this reader so either can resume a task without the other.
import { lstatSync, realpathSync } from 'node:fs'
import { join } from 'node:path'

function check(ok, reason) {
  if (!ok) throw Error(reason)
}

export function safe(root, relative, allowMissing = false) {
  let path = root
  for (const part of relative.split('/')) {
    check(part && part !== '.' && !/[\\:\x00-\x1f<>|"*?]|[. ]$/.test(part) &&
      !/^(con|prn|aux|nul|com\d|lpt\d)(\.|$)/i.test(part), 'Invalid relative path')
    path = join(path, part)
    const st = lstatSync(path, { throwIfNoEntry: false })
    if (!st && allowMissing) continue
    check(st && !st.isSymbolicLink() && realpathSync.native(path) === path &&
      (st.isDirectory() || (st.isFile() && st.nlink === 1)), 'Missing or linked path: ' + relative)
  }
  return path
}

function artifactsIn(dir, contents) {
  const paths = []
  for (let i = contents.indexOf(']('); i >= 0; i = contents.indexOf('](', i)) {
    const start = i + 2
    let depth = 1
    i = start
    while (i < contents.length && depth && !/[\r\n]/.test(contents[i])) {
      if (contents[i] === '(') depth++
      if (contents[i] === ')') depth--
      i++
    }
    check(depth === 0, 'Unclosed progress link')
    const raw = contents.slice(start, i - 1)
    if (raw.startsWith('#')) continue
    const path = decodeURIComponent(raw.split('#')[0])
    safe(dir, path.replace(/\/$/, ''))
    paths.push(path)
  }
  return paths
}

export function readProgress(data, dir, branch, git) {
  // Keep the byte order mark and original line endings when appending to an old task.
  const contents = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(data)
  const targets = contents.split(/\r\n?|\n/).map(line => line.trim())
    .filter(line => /^(?:- +)?(?:対象ブランチ／基準コミット|対象)(?:\s|$)/.test(line))
  check(targets.length === 1, 'Expected exactly one task branch and base commit')
  const metadata = targets[0].match(/^(?:- +)?(?:対象ブランチ／基準コミット|対象)[ 　]+(\S+) \/ (?:基準コミット )?([a-f0-9]{7,64})$/)
  check(branch && metadata?.[1] === branch, 'Review branch or legacy progress metadata')
  const prefix = metadata[2]
  const oid = git('rev-parse', '--disambiguate=' + prefix)
  check(/^(?:[a-f0-9]{40}|[a-f0-9]{64})$/.test(oid) && oid.startsWith(prefix) &&
    git('cat-file', '-t', oid) === 'commit', 'Missing or ambiguous base commit')
  git('merge-base', '--is-ancestor', oid, 'HEAD')
  return { contents, artifacts: artifactsIn(dir, contents) }
}
