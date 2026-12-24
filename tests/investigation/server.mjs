// A Git server for the tests. It listens on this machine only, and speaks the protocol that a real one speaks.
import { execFileSync, spawn } from 'node:child_process'
import { createServer } from 'node:http'
import { env, git } from './helper.mjs'

// `moved` names the place where a repository is now.
export async function serve(folder, { refuse = () => 0, moved = () => null } = {}) {
  const asked = [], server = createServer((request, response) => {
    const { pathname, search } = new URL(request.url, 'http://localhost')
    asked.push({ path: pathname + search, name: Buffer.from((request.headers.authorization ?? '').replace('Basic ', ''), 'base64').toString() })
    const status = refuse(pathname)
    if (status) return response.writeHead(status, status === 401 ? { 'WWW-Authenticate': 'Basic realm="test"' } : {}).end()
    const place = moved(pathname)
    if (place) return response.writeHead(301, { Location: place + search }).end()
    const backend = spawn('git', ['http-backend'], { env: { ...env, GIT_PROJECT_ROOT: folder, GIT_HTTP_EXPORT_ALL: '1', PATH_INFO: decodeURIComponent(pathname), QUERY_STRING: search.slice(1), REQUEST_METHOD: request.method,
      CONTENT_TYPE: request.headers['content-type'] ?? '', REMOTE_ADDR: '127.0.0.1', ...(request.headers['content-encoding'] && { HTTP_CONTENT_ENCODING: request.headers['content-encoding'] }), ...(request.headers['git-protocol'] && { GIT_PROTOCOL: request.headers['git-protocol'] }) } })
    const parts = []
    backend.stdout.on('data', part => parts.push(part))
    backend.on('close', () => {
      const all = Buffer.concat(parts), at = all.indexOf('\r\n\r\n'), fields = Object.fromEntries(all.subarray(0, at).toString().split('\r\n').map(line => line.split(': ')))
      const { Status = '200', ...headers } = fields
      response.writeHead(Number(Status.split(' ')[0]), headers).end(all.subarray(at + 4))
    })
    request.pipe(backend.stdin)
  })
  await new Promise(done => server.listen(0, '127.0.0.1', done))
  return { url: `http://127.0.0.1:${server.address().port}`, asked, close: () => new Promise(done => { server.closeAllConnections(); server.close(done) }) }
}

// A bare repository, as a server keeps it.
export function publish(root, bare) {
  execFileSync('git', ['-c', 'protocol.file.allow=always', 'clone', '-q', '--bare', root, bare], { env, stdio: 'ignore' })
  git(bare, 'config', 'uploadpack.allowReachableSHA1InWant', 'true')
  return (...refs) => git(root, 'push', '-q', '--force', bare, ...(refs.length ? refs : ['main']))
}
