import { existsSync, readdirSync } from 'node:fs'
import { join, resolve } from 'node:path'

if (!process.argv[2]) throw Error('Supply a plugin directory')
const plugin = resolve(process.argv[2])
function validate(dir, allowed) {
  for (const name of readdirSync(dir)) {
    if (!allowed.includes(name)) {
      console.error('Unexpected entry', join(dir, name))
      process.exitCode = 1
    }
  }
  const scripts = join(dir, 'references/scripts')
  if (existsSync(scripts)) {
    for (const name of ['knowledge', 'lib', 'bin', 'py', 'sh']) {
      if (existsSync(join(scripts, name))) {
        console.error('Use a task name', join(scripts, name))
        process.exitCode = 1
      }
    }
  }
}
validate(plugin, '.claude-plugin .codex-plugin adapters commands skills agents hooks mcp references assets evals README.md LICENSE'.split(' '))
const skills = join(plugin, 'skills')
if (existsSync(skills)) for (const name of readdirSync(skills)) {
  validate(join(skills, name), 'SKILL.md README.md references agents evals assets'.split(' '))
}
