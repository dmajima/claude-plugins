// Isolated process. The installed updater receives this in-memory transport, never a real CLI.
import assert from 'node:assert/strict'
import { pathToFileURL } from 'node:url'
import { readFileSync } from 'node:fs'

const { run } = await import(pathToFileURL(process.argv[2]))
const { argv, names, installed, apply, reject, unavailable } = JSON.parse(readFileSync(0, 'utf8'))
const calls = []
function transport(...args) {
  calls.push(args)
  if (unavailable) throw Error('CLI unavailable')
  if (args[0] === 'marketplace' && args[1] === 'list') return { marketplaces: names.map(name => ({ name })) }
  if (args[0] === 'list') return { installed }
  if (args[0] === 'marketplace' && args[1] === 'upgrade') return {}
  if (args[0] === 'add') {
    const entry = installed.find(item => item.pluginId === args[1])
    entry.version = '1.1.0'
    return entry
  }
  throw Error('Unexpected command')
}
if (reject || unavailable) {
  assert.throws(() => run(argv, transport), unavailable ? /CLI unavailable/ : /Invalid scope, selection or inventory/)
  console.log(JSON.stringify({ calls }))
} else {
  const { digest, ...plan } = run(argv, transport)
  assert.match(digest, /^[a-f0-9]{64}$/)
  assert.deepEqual(calls, [['marketplace', 'list'], ['list']])
  const result = apply ? run([...argv, '--apply', digest], transport) : null
  console.log(JSON.stringify({ plan, result, calls }))
}
