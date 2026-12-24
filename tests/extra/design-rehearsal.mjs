// Until the design skills have moved, "design.mjs plugins/project-harness" checks this stand-in for the merged
// package: a copy of project-harness with the design files of design-bridge at the same places, and with manifests,
// catalogs and README.md to match. As soon as project-harness holds one of the skills, or design-bridge is gone,
// the real package is checked. This file and its calls in design.mjs can go then.
import { cpSync, existsSync, readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { designSkills } from './design-profiles.mjs'

const parts = [...designSkills.map(name => 'skills/' + name), 'references/local-design.md', 'references/git-check.md',
  'references/capture-environment.md', 'references/scripts/local-design.mjs', 'references/scripts/git-boundary.mjs',
  'references/scripts/setup']
// Both packages have these, so the text of one follows the text of the other.
const shared = ['README.md', 'references/README.md', 'references/CLAUDE.md', 'references/scripts/CLAUDE.md']
const manifests = ['.claude-plugin/plugin.json', '.codex-plugin/plugin.json']

const read = (dir, file) => readFileSync(join(dir, file), 'utf8')
const renamed = text => text.replaceAll(/([/$])design-bridge:/g, '$1project-harness:')

export function pending(harness, design) {
  return existsSync(design) && JSON.parse(read(harness, manifests[0])).name === 'project-harness' &&
    !designSkills.some(name => existsSync(join(harness, 'skills', name)))
}

// The merged package below the folder, and the catalogs that would list it.
export function assemble(harness, design, catalogs, folder) {
  const plugin = join(folder, 'project-harness')
  const write = (file, text) => writeFileSync(join(plugin, file), text)
  cpSync(harness, plugin, { recursive: true })
  // project-harness must not have any of them yet.
  for (const part of parts) cpSync(join(design, part), join(plugin, part), { recursive: true, force: false, errorOnExist: true })
  for (const name of designSkills) write('skills/' + name + '/README.md', renamed(read(design, 'skills/' + name + '/README.md')))
  for (const file of shared) write(file, read(harness, file) + '\n' + renamed(read(design, file)))
  write('README.md', read(plugin, 'README.md') + '\n| 旧名 | 新名 |\n|---|---|\n' +
    designSkills.map(name => '| `design-bridge:' + name + '` | `project-harness:' + name + '` |\n').join(''))

  const [claude, codex] = manifests.map(file => {
    const [own, moved] = [harness, design].map(dir => JSON.parse(read(dir, file)))
    own.description += '。' + moved.description
    own.keywords?.push(...moved.keywords.filter(word => word !== 'design-bridge'))
    own.interface?.defaultPrompt.push(...moved.interface.defaultPrompt)
    write(file, JSON.stringify(own, null, 2) + '\n')
    return own
  })
  const lists = structuredClone(catalogs)
  for (const list of lists) {
    list.plugins = list.plugins.filter(entry => entry.name !== 'design-bridge')
    const entry = list.plugins.find(entry => entry.name === codex.name)
    if (entry.keywords) Object.assign(entry, { description: claude.description, keywords: claude.keywords })
  }
  return { plugin, catalogs: lists }
}
