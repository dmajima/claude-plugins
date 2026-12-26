// Only publish a new archive after comparing every extracted file with its source.
import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import {
  chmodSync, closeSync, copyFileSync, constants, linkSync, lstatSync, mkdirSync, mkdtempSync,
  openSync, readSync, readdirSync, realpathSync, rmSync
} from 'node:fs'
import { basename, dirname, isAbsolute, join, relative, resolve, sep } from 'node:path'
import { parseArgs } from 'node:util'
import { fileURLToPath } from 'node:url'
import { localPath, requireValid } from './local-path.mjs'
import { privateKind, recording } from './private-files.mjs'

function contained(root, child) {
  const name = relative(root, child)
  return !isAbsolute(name) && name !== '..' && !name.startsWith('..' + sep)
}

function digest(path) {
  const hash = createHash('sha256')
  const buffer = Buffer.allocUnsafe(65536)
  const fd = openSync(path, 'r')
  try {
    let n
    while ((n = readSync(fd, buffer)) > 0) hash.update(buffer.subarray(0, n))
    return hash.digest('hex')
  } finally {
    closeSync(fd)
  }
}

// Use the same inventory for staging and for round-trip verification. Files that may hold passwords or a login
// state are left out unless the caller asked for them, and are listed in withheld. A recording that a person has
// checked is named one by one.
function inventory(inputs, stage, { everything, recordings = [], withheld = new Map() } = {}) {
  const files = new Map()
  function add(file, name) {
    const stat = lstatSync(file)
    requireValid(!stat.isSymbolicLink() && realpathSync.native(file) === file, 'リンクは格納できません')
    if (stat.isDirectory()) {
      if (stage) mkdirSync(join(stage, name), { recursive: true })
      for (const child of readdirSync(file).sort()) add(join(file, child), join(name, child))
      return
    }
    requireValid(stat.isFile() && stat.nlink === 1 && !files.has(name), '通常ファイル以外または格納名の重複です')
    const kind = everything || recordings.includes(file) ? null : privateKind(file)
    if (kind) return void withheld.set(name, kind)
    files.set(name, digest(file))
    if (stage) copyFileSync(file, join(stage, name), constants.COPYFILE_EXCL)
  }
  for (const [path, name] of inputs) add(path, name)
  return files
}

function compressAndVerify(tmp, zip, inputs, python, wanted) {
  const stage = join(tmp, 'input')
  const check = join(tmp, 'verify')
  mkdirSync(stage)
  mkdirSync(check)
  const withheld = new Map(), expected = inventory(inputs, stage, { ...wanted, withheld })
  requireValid(expected.size, withheld.size ? 'パスワードやログイン状態が入り得る物のほかに、入れる物がありません' : '空のアーカイブは作成できません')
  const name = zip ? 'evidence.zip' : 'evidence.tar.gz'
  const options = { cwd: tmp, stdio: ['ignore', 'ignore', 'pipe'], windowsHide: true }
  const env = { ...process.env }
  for (const key of ['TAR_OPTIONS', 'ZIPOPT', 'ZIP', 'UNZIP', 'UNZIPOPT']) delete env[key]
  function run(phase, command, args, cwd = tmp) {
    try {
      execFileSync(command, args, { ...options, env, cwd })
    } catch (error) {
      const hint = !python && process.platform === 'win32' ? ' 作業用の --python を指定してください。' : ''
      const failure = Error(name + ' の' + phase + 'に失敗しました (' + (error.status ?? error.code ?? 'unknown') + ')。' + hint)
      failure.code = error.code
      throw failure
    }
  }
  if (python) {
    const helper = fileURLToPath(new URL('./archive_unicode.py', import.meta.url))
    env.PYTHONUTF8 = '1'
    env.PYTHONIOENCODING = 'utf-8'
    const args = ['-I', '-B', '-X', 'utf8', helper, name]
    run('作成', python, [...args, 'create'])
    run('展開', python, [...args, 'verify'])
  } else if (zip && process.platform !== 'win32') {
    run('作成', 'zip', ['-qr', '../' + name, '.'], stage)
    run('展開', 'unzip', ['-q', name, '-d', 'verify'])
  } else {
    const tar = process.platform === 'win32' ? join(process.env.SystemRoot, 'System32', 'tar.exe') : 'tar'
    run('作成', tar, [zip ? '-acf' : '-czf', name, '-C', 'input', '.'])
    run('展開', tar, ['-xf', name, '-C', 'verify'])
  }
  // The extracted files are checked as they are, so nothing withheld can hide in the archive.
  for (const actual of [inventory([[check, '']], null, { everything: true }), inventory(inputs, null, wanted)]) {
    requireValid(actual.size === expected.size && [...expected].every(([file, sha]) => actual.get(file) === sha),
      '原本またはアーカイブの内容が一致しません')
  }
  const archive = join(tmp, name)
  chmodSync(archive, 0o600)
  return { archive, size: expected.size, withheld }
}

function main() {
  const { values, positionals } = parseArgs({
    options: { run: { type: 'string', multiple: true }, python: { type: 'string', multiple: true }, 'include-private': { type: 'boolean' }, 'include-recording': { type: 'string', multiple: true, default: [] } },
    allowPositionals: true
  })
  const [source, destination, ...reports] = positionals
  const run = values.run?.[0]
  let python
  if (values.python) {
    const [requested] = values.python
    const suffix = join('workspace', '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python')
    requireValid(values.python.length === 1 && isAbsolute(requested) && !requested.split(/[\\/]/).includes('..')
      && resolve(requested).endsWith(sep + suffix),
    '信頼できる作業用 workspace/.venv の Python を絶対パスで指定してください')
    // The executable itself is normally a symlink on POSIX.
    const bin = localPath(dirname(resolve(requested)))
    requireValid(lstatSync(join(dirname(bin), 'pyvenv.cfg'), { throwIfNoEntry: false })?.isFile(),
      '仮想環境の構成が確認できません')
    python = join(bin, basename(resolve(requested)))
  }
  requireValid(source && destination && (!values.run ||
    (values.run.length === 1 && /^[A-Za-z0-9][A-Za-z0-9_-]*$/.test(run))),
  '引数または run ID が不正です')
  const root = localPath(source)
  const target = localPath(destination)
  const evidence = localPath(join(root, 'evidence', run || ''))
  requireValid(basename(root) && lstatSync(evidence).isDirectory(), 'エビデンスがありません')
  requireValid(!contained(join(root, 'evidence'), target), '証跡の外に出力してください')
  requireValid(!lstatSync(target, { throwIfNoEntry: false }), '既存の出力は上書きできません')
  const inputs = [[evidence, join(basename(root), 'evidence', run || '')]]
  // 実績に書いた形（対象のフォルダからの相対）で受け取る。
  const recordings = values['include-recording'].map(name => {
    const hint = '入れる証跡の中の録画を、evidence/ からのパスで指定してください: ' + name
    requireValid(!isAbsolute(name), hint)
    const path = localPath(root + sep + name)
    requireValid(contained(evidence, path) && lstatSync(path).isFile(), hint)
    requireValid(privateKind(path) === recording, '--include-recording で入れられるのは、録画だけです: ' + name)
    return path
  })
  for (const report of reports) {
    const path = localPath(report)
    requireValid(lstatSync(path).isFile() && basename(path) !== basename(root), '報告書のパスが不正です')
    const kind = values['include-private'] ? null : privateKind(path)
    requireValid(!kind, `報告書に、パスワードやログイン状態が入り得ます（${kind}）: ${basename(path)}`)
    inputs.push([path, basename(path)])
  }
  const parent = dirname(target)
  mkdirSync(parent, { recursive: true })
  const tmp = mkdtempSync(join(localPath(parent), '.evidence-'))
  try {
    const { archive, size, withheld } = compressAndVerify(tmp, /\.zip$/i.test(target), inputs, python, { everything: values['include-private'], recordings })
    // The exclusive link also protects a destination created during compression.
    try {
      linkSync(archive, target)
    } catch (error) {
      if (!['EPERM', 'ENOTSUP', 'EOPNOTSUPP'].includes(error.code)) throw error
      // Some filesystems prohibit hard links. Never replace a concurrent writer.
      copyFileSync(archive, target, constants.COPYFILE_EXCL)
      requireValid(digest(archive) === digest(target), '出力のコピーを確認できません')
    }
    console.log('[archive_evidence] 原本と照合済み ' + size + ' ファイル。原本は保持しました。')
    if (withheld.size) {
      console.log('[archive_evidence] パスワードやログイン状態が入り得るので、入れなかった物 ' + withheld.size + ' ファイル:')
      for (const [name, kind] of withheld) console.log('  - ' + name.replaceAll('\\', '/') + '（' + kind + '）')
    }
    if (recordings.length) console.log('[archive_evidence] 指定の録画を入れました。写っている値は見分けていません: ' + values['include-recording'].join('、'))
    if (values['include-private']) console.log('[archive_evidence] 全てのファイルを入れました。パスワードやログイン状態が入り得るので、共有しないでください。')
  } finally {
    if (dirname(tmp) === parent && basename(tmp).startsWith('.evidence-')) rmSync(tmp, { recursive: true })
  }
}

try { main() } catch (error) {
  console.error('[archive_evidence]', error.message)
  process.exitCode = error.code === 'ENOENT' ? 66 : 1
}
