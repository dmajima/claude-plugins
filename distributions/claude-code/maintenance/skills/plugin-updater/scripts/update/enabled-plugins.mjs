// Keep settings text and parser diagnostics out of the model and command output.
import { existsSync, lstatSync, readFileSync, realpathSync } from 'node:fs'
import { basename, isAbsolute, join, resolve } from 'node:path'
import { homedir } from 'node:os'
import { fileURLToPath } from 'node:url'

class Invalid extends Error {}
const fail = reason => { throw new Invalid('A-Sec/' + reason) }
const identifier = /^[A-Za-z0-9]([A-Za-z0-9_.-]{0,62}[A-Za-z0-9])?$/

// Resolve both inputs from one CLI profile. Never probe a second profile.
export function profileFiles(config = process.env.CLAUDE_CONFIG_DIR, home = homedir()) {
  const root = config === undefined ? join(home, '.claude') : config
  if (!isAbsolute(root) || !lstatSync(root).isDirectory() || realpathSync.native(root) !== resolve(root)) fail('path')
  return {
    user: join(root, 'settings.json'),
    inventory: join(root, 'plugins', 'installed_plugins.json')
  }
}

export function enabledPlugins(text) {
  // Match entire strings, including escaped quotes, before interpreting delimiters.
  let depth = 0, start, end
  for (const match of text.matchAll(/"(?:[^"\\]|\\.)*"|[{}[\]]/g)) {
    const token = match[0]
    if (token === '{' || token === '[') depth++
    else if (token === '}' || token === ']') {
      if (--depth === 1 && start !== undefined && end === undefined) end = match.index + 1
    } else if (depth === 1 && /^\s*:/.test(text.slice(match.index + token.length)) &&
      JSON.parse(token) === 'enabledPlugins') {
      if (token.includes('\\u')) fail('unicode-escape')
      if (start !== undefined) fail('duplicate-key')
      start = match.index
      if (!/^\s*:\s*\{/.test(text.slice(start + token.length))) fail('invalid-schema')
    }
  }
  if (start !== undefined) {
    const block = text.slice(start, end)
    if (block.split(/\r\n?|\n/).length > 4000) fail('max-rerange-exceeded')
    if (end === undefined) fail('terminator-not-found')
    if (block.includes('\\u')) fail('unicode-escape')
    const keys = [...block.matchAll(/"(?:[^"\\]|\\.)*"\s*:/g)]
    if (new Set(keys.map(m => m[0].split('"')[1])).size !== keys.length) fail('duplicate-key')
  }
  let settings
  try { settings = JSON.parse(text) } catch { fail('invalid-json') }
  if (!settings || typeof settings !== 'object' || Array.isArray(settings)) fail('invalid-schema')
  const enabled = [], disabled = [], invalidValues = []
  let invalid = 0
  for (const [key, value] of Object.entries(settings.enabledPlugins ?? {})) {
    if (!key.includes('@') || (value !== null && typeof value === 'object')) fail('forbidden-key')
    const fields = key.split('@')
    if (fields.length !== 2 || !fields.every(id => identifier.test(id))) invalid++
    else if (value === true) enabled.push(key)
    else if (value === false || value === null) disabled.push(key)
    else { invalidValues.push(key); invalid++ }
  }
  return { enabled, disabled, invalidValues, invalid }
}

// 置き場所がリンクを通ると、起こされたときの綴りと、このファイルの実際のパスが違う。
if (process.argv[1] && existsSync(process.argv[1]) && realpathSync(process.argv[1]) === realpathSync(fileURLToPath(import.meta.url))) {
  try {
    const file = process.argv[2] === '--user' ? profileFiles().user : resolve(process.argv[2])
    if (process.argv.length !== 3 || !['settings.json', 'settings.local.json'].includes(basename(file))) fail('path')
    const s = lstatSync(file)
    if (!s.isFile() || s.nlink !== 1 || realpathSync.native(file) !== file || s.size > 4 * 1024 * 1024) fail('path')
    const text = new TextDecoder('utf-8', { fatal: true }).decode(readFileSync(file))
    console.log(JSON.stringify(enabledPlugins(text)))
  } catch (err) {
    console.error(err instanceof Invalid ? err.message : 'A-Sec/unreadable')
    process.exitCode = 1
  }
}
