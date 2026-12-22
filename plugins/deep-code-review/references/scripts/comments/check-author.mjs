// Compare identifiers from the connector. Never write the identities to the log.
import { readFileSync } from 'node:fs'

const service = process.argv[2]
let record
try { record = JSON.parse(readFileSync(0, 'utf8')) } catch { process.exit(2) }
const me = record?.current_user
const author = record?.author
if (![me, author].every(v => typeof v === 'string' && v.trim() && !/\s/.test(v))) process.exit(2)
if (!['ntlm', 'azure', 'github'].includes(service)) process.exit(2)
function normalize(value) {
  const normalized = value.toLowerCase()
  if (service !== 'ntlm') return { id: normalized, domain: '' }
  const downlevel = /^([^\\@]+)\\([^\\@]+)$/.exec(normalized)
  if (downlevel) return { id: downlevel[2], domain: downlevel[1] }
  const principal = /^([^\\@]+)(?:@([^\\@]+))?$/.exec(normalized)
  if (!principal) process.exit(2)
  return { id: principal[1], domain: principal[2] || '' }
}
const self = normalize(me)
const owner = normalize(author)
if (self.domain !== owner.domain && (self.domain && owner.domain || record.same_domain !== true)) process.exit(2)
process.exitCode = self.id === owner.id ? 0 : 1
