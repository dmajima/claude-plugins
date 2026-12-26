// What each kind of evidence must carry and how far it can be trusted. The other modules ask here, so a kind is defined once.
import { need } from './files.mjs'

export const hostOf = url => { try { return new URL(url).hostname.toLowerCase().replace(/^www\./, '') } catch { return '' } }

// The question names the official places before anyone opens a page. A page cannot call itself official.
export function isOfficial(url, question) {
  const path = (() => { try { return new URL(url).pathname } catch { return '' } })()
  // GitHub serves the files of a repository from another host, under the same owner.
  const host = hostOf(url).replace(/^raw\.githubusercontent\.com$/, 'github.com')
  const listed = [...(question?.official ?? []), ...(question?.matrix?.options ?? []).flatMap(option => option.official ?? [])]
  return listed.some(entry => {
    const [name, ...rest] = entry.toLowerCase().replace(/^https?:\/\//, '').replace(/^www\./, '').split('/')
    const prefix = rest.filter(Boolean).join('/')
    return (host === name || host.endsWith('.' + name)) && (!prefix || (path.toLowerCase() + '/').startsWith('/' + prefix + '/'))
  })
}

const yes = () => true
// The date and the subject say that something was committed. Only a quoted change that is still in the file shows what the code does.
const stands = item => Boolean(item.path) && item.nature === 'code' && item.stands !== false
const lines = ['path', 'lines', 'expect']

// needs: must be written. takes: may be added.
// direct: shows by itself that a claim holds. mechanism and observed: the two halves that a cause needs.
// own: a file saved in the task folder. It shows what was true when it was taken. typed: words copied by hand, which the script cannot compare with their source.
const KINDS = {
  file: { label: 'ファイル', needs: lines, takes: ['at', 'repo', 'encoding'], direct: (item, claim) => item.nature === 'code' || claim.role === 'documented', mechanism: item => item.nature === 'code' },
  commit: { label: 'コミット', needs: ['commit'], takes: ['path', 'expect', 'repo', 'encoding'], direct: (item, claim) => claim.role === 'documented' || stands(item), mechanism: stands },
  run: { label: '実行結果', needs: [...lines, 'command', 'where', 'approved'], takes: ['encoding'], direct: yes, observed: true, own: true },
  log: { label: 'ログ', needs: [...lines, 'origin'], takes: ['encoding'], direct: yes, observed: true, own: true },
  data: { label: 'データ', needs: [...lines, 'origin'], takes: ['encoding'], direct: yes, observed: true, own: true },
  // A specification that somebody handed over says what was meant, like a document in the repository.
  doc: { label: '渡された文書', needs: [...lines, 'origin'], takes: ['encoding'], direct: (item, claim) => claim.role === 'documented', own: true },
  web: { label: 'Web', needs: ['url', 'title', 'quote', 'accessed'], takes: ['published', 'version'], direct: (item, claim, question) => isOfficial(item.url, question), typed: true },
  person: { label: '証言', needs: ['who', 'when', 'quote'], takes: [], direct: () => false, typed: true }
}
export const KIND_NAMES = Object.keys(KINDS)
export const isWritten = path => /\.(?:md|markdown|mdx|rst|adoc|asciidoc|org|docx?|pdf|rtf|tex)$/i.test(path)
export function kindOf(item) {
  const name = item.kind ?? 'file'
  need(Object.hasOwn(KINDS, name), 'unknown kind of evidence: ' + name)
  return KINDS[name]
}
