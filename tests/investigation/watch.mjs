// Loaded into a command with --import. Writes down which programs it starts, and which places of the far computer of the tests it touches.
import child from 'node:child_process'
import fs from 'node:fs'
import { syncBuiltinESMExports } from 'node:module'

const { appendFileSync } = fs, note = (...words) => appendFileSync(process.env.WATCHED, JSON.stringify(words) + '\n')
for (const name of ['spawnSync', 'execFileSync', 'execSync', 'spawn', 'execFile', 'exec']) {
  const real = child[name]
  child[name] = (program, ...rest) => { note('run', program, ...(Array.isArray(rest[0]) ? rest[0] : [])); return real(program, ...rest) }
}
const told = real => (path, ...rest) => { if (/files\.invalid/i.test(String(path))) note('touch', String(path)); return real(path, ...rest) }
for (const [name, real] of Object.entries(fs)) if (name.endsWith('Sync') && typeof real === 'function' && real !== appendFileSync) fs[name] = Object.assign(told(real), real.native && { native: told(real.native) })
syncBuiltinESMExports()
