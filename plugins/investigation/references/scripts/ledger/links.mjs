// The address of a quotation on the server that holds the repository. It names the version, so it shows the same words tomorrow,
// and it opens on any machine, also after the copy that was investigated is gone.
const encode = path => path.split('/').map(part => encodeURIComponent(part).replaceAll('(', '%28').replaceAll(')', '%29')).join('/')
const rows = ([from, to], mark, join) => mark + from + (to > from ? join + to : '')

// For each kind of server: the part of an address that names the repository, and the pages of a file and of a commit.
const SERVERS = [
  { is: at => /(?:^|\/)_git\/[^/]/.test(at.path), whole: /^(?:.*?\/)?_git\/[^/]+/, commit: (base, id) => `${base}/commit/${id}`,
    file: (base, id, path, [from, to]) => `${base}?path=/${encode(path)}&version=GC${id}&line=${from}&lineEnd=${to + 1}&lineStartColumn=1&lineEndColumn=1` },
  { is: at => /(?:^|\.)github\b/.test(at.host), whole: /^[^/]+\/[^/]+/, commit: (base, id) => `${base}/commit/${id}`, file: (base, id, path, lines) => `${base}/blob/${id}/${encode(path)}${rows(lines, '#L', '-L')}` },
  { is: at => /(?:^|\.)gitlab\b/.test(at.host), whole: /^.+?(?=\/-\/|$)/, commit: (base, id) => `${base}/-/commit/${id}`, file: (base, id, path, lines) => `${base}/-/blob/${id}/${encode(path)}${rows(lines, '#L', '-')}` },
  { is: at => at.host === 'bitbucket.org', whole: /^[^/]+\/[^/]+/, commit: (base, id) => `${base}/commits/${id}`, file: (base, id, path, lines) => `${base}/src/${id}/${encode(path)}${rows(lines, '#lines-', ':')}` },
  { is: at => at.host === 'codeberg.org' || /(?:^|\.)(?:gitea|forgejo)\b/.test(at.host), whole: /^[^/]+\/[^/]+/, commit: (base, id) => `${base}/commit/${id}`, file: (base, id, path, lines) => `${base}/src/commit/${id}/${encode(path)}${rows(lines, '#L', '-L')}` }
]

// Read an address as Git or a browser writes it. A name or a password in it is dropped. `rest` is what a page adds to its repository.
export function readAddress(text) {
  const [, scheme, host, port, tail] = /^(?:([a-z][a-z0-9+.-]*):\/\/)?(?:[^@/\s]+@)?([a-z0-9][a-z0-9.-]+)(?::(\d+)(?=\/))?[/:]\/?([^\s?#]+)/i.exec(text ?? '') ?? []
  if (!host || (scheme && !/^(?:https?|ssh)$/i.test(scheme))) return null
  let at = { host: host.toLowerCase(), path: tail.split('/').map(part => { try { return decodeURIComponent(part) } catch { return part } }).join('/').replace(/\/+$/, '') }
  // Azure DevOps has another address for ssh.
  const [, owner, project, name] = /^(?:ssh\.dev\.azure|vs-ssh\.visualstudio)\.com$/.test(at.host) ? /^v3\/([^/]+)\/([^/]+)\/([^/]+)$/.exec(at.path) ?? [] : []
  if (name) at = { host: 'dev.azure.com', path: `${owner}/${project}/_git/${name}` }
  const server = SERVERS.find(({ is }) => is(at)), path = (server?.whole.exec(at.path)?.[0] ?? at.path)
  // The port of ssh is not the one of the pages.
  const web = `${/^http/i.test(scheme ?? '') ? scheme.toLowerCase() : 'https'}://${at.host}${/^http/i.test(scheme ?? '') && port ? ':' + port : ''}/${encode(path.replace(/\.git$/, ''))}`
  return { host: at.host, path: path.replace(/\.git$/, ''), rest: at.path.slice(path.length).replace(/^\/(?:-\/)?/, ''), web, server }
}

// Null when the server is of an unknown kind. A guessed address would lead nowhere.
function linkTo(address, { kind, commit, path, lines }) {
  const at = readAddress(address)
  if (!at?.server || !commit) return null
  return kind === 'commit' ? at.server.commit(at.web, commit) : at.server.file(at.web, commit, path, lines)
}

// Only what the server holds can be opened there. `page` is given when the settings of the clone do not name the server.
export function linkOf(item, repo, page) {
  if (!repo?.git || !['file', 'commit'].includes(item.kind) || !item.commit) return null
  const known = repo.address(item.commit)
  return linkTo(page && (known || !repo.origin()) ? page : known, item)
}
