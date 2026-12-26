// Resolve only known inputs. Markdown links and configuration files are never executed.
import { spawnSync } from 'node:child_process'
import { lstatSync, readFileSync, realpathSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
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

// 対象の指定が無いときに使う、今の作業ツリーのルート。開いたリポジトリは信頼できないものとして扱う。
// - Windows は、作業ディレクトリの実行ファイルを PATH より先に探す。git はこのファイルの場所から起こし、対象は -C で渡す
// - GIT_ で始まる変数は、別の作業ツリーを指せるので外す。fsmonitor は、案件の設定が決める命令を動かせるので止める
function worktree() {
  const env = Object.fromEntries(Object.entries(process.env).filter(([name]) => !/^GIT_/i.test(name)))
  const { error, status, stdout, stderr } = spawnSync('git',
    ['--no-optional-locks', '-C', process.cwd(), '-c', 'core.fsmonitor=false', 'rev-parse', '--show-toplevel'],
    { cwd: dirname(fileURLToPath(import.meta.url)), env, encoding: 'utf8', windowsHide: true, timeout: 30_000 })
  if (error || status !== 0) throw Error(`Specify --root: ${error?.code ?? stderr.trim().split('\n')[0]}`)
  return stdout.replace(/\r?\n$/, '')
}

function run() {
  const { values } = parseArgs({ options: {
    root: { type: 'string' }, language: { type: 'string' }, document: { type: 'string' }
  } })
  const language = values.language
  if (!languages.includes(language)) throw Error(`Specify --language ${languages.join('|')}`)
  const target = values.root ?? worktree()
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
  const plugin = realpathSync.native(fileURLToPath(new URL('../../', import.meta.url)))
  const profile = read(plugin, `skills/coding-${language}/references/conventions.md`)
  console.log(JSON.stringify({ language, documents, profile }))
}

try { run() } catch (error) {
  console.error(error.message)
  process.exitCode = 1
}
