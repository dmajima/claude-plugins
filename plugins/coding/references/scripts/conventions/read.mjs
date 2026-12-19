// Resolve only known inputs. Markdown links and configuration files are never executed.
import { execFileSync } from 'node:child_process'
import { lstatSync, readFileSync, realpathSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { parseArgs } from 'node:util'

const languages = ['csharp', 'python', 'javascript', 'typescript', 'html', 'css', 'php', 'sql']
const decode = new TextDecoder('utf-8', { fatal: true })

function read(root, path, optional = false) {
  let file = root
  for (const part of path.split('/')) {
    file = join(file, part)
    const stat = lstatSync(file, { throwIfNoEntry: false })
    if (!stat && optional) return null
    if (!stat) throw Error(`Missing document: ${path}`)
    if (stat.isSymbolicLink() || realpathSync.native(file) !== file) {
      throw Error(`Link or path alias: ${path}`)
    }
  }
  const stat = lstatSync(file)
  if (!stat.isFile() || stat.nlink !== 1) throw Error(`Expected regular unlinked file: ${path}`)
  const text = decode.decode(readFileSync(file))
  if (!text.trim() || text.includes('\0')) throw Error(`Invalid document: ${path}`)
  return { path, text }
}

function run() {
  const { values } = parseArgs({ options: {
    root: { type: 'string' }, language: { type: 'string' }, document: { type: 'string' }
  } })
  const language = values.language
  if (!languages.includes(language)) throw Error(`Specify --language ${languages.join('|')}`)
  const target = values.root ?? execFileSync('git', ['rev-parse', '--show-toplevel'], { encoding: 'utf8' }).trim()
  if (!target.trim()) throw Error('Specify --root')
  const root = resolve(target)
  if (realpathSync.native(root) !== root) throw Error('Unexpected root link or alias')
  const refs = '.agent/references'
  const documents = [
    read(root, '.agent/project.md'),
    read(root, `${refs}/README.md`),
    read(root, `${refs}/conventions/README.md`, true),
    read(root, `${refs}/conventions/common.md`, true),
    read(root, `${refs}/conventions/${language}.md`, true)
  ].filter(Boolean)
  if (values.document !== undefined) {
    if (!/^[\p{Letter}\d][\p{Letter}\p{Mark}\d _.-]*\.md$/u.test(values.document) ||
        /^(con|prn|aux|nul|com\d|lpt\d)\./i.test(values.document)) {
      throw Error('Expected a Markdown filename within conventions')
    }
    const path = `${refs}/conventions/${values.document}`
    if (!documents.some(doc => doc.path === path)) documents.push(read(root, path))
  }
  const plugin = realpathSync.native(fileURLToPath(new URL('../../../', import.meta.url)))
  const profile = read(plugin, `skills/coding-${language}/references/conventions.md`)
  console.log(JSON.stringify({ language, documents, profile }))
}

try { run() } catch (error) {
  console.error(error.message)
  process.exitCode = 1
}
