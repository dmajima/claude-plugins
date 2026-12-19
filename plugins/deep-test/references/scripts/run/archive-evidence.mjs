// Only publish a new archive after comparing every extracted file with its source.
import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import {
  chmodSync, closeSync, copyFileSync, constants, linkSync, lstatSync, mkdirSync, mkdtempSync,
  openSync, readSync, readdirSync, realpathSync, rmSync
} from 'node:fs'
import { basename, dirname, isAbsolute, join, relative, resolve, sep } from 'node:path'
import { parseArgs } from 'node:util'

function requireValid(ok, message) {
  if (!ok) throw new Error(message)
}

function localPath(input) {
  requireValid(input && !/[\x00-\x1f]|(?:^|[\\/])\.\.(?:$|[\\/])/.test(input), '不正なパスです')
  const path = resolve(input)
  // Check existing ancestors before creating any directories.
  let current = path
  while (!lstatSync(current, { throwIfNoEntry: false })) {
    requireValid(dirname(current) !== current, 'パスの起点が見つかりません')
    current = dirname(current)
  }
  requireValid(realpathSync.native(current) === current && !lstatSync(current).isSymbolicLink(),
    'リンクや別名を通るパスは指定できません')
  return path
}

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

// Use the same inventory for staging and for round-trip verification.
function inventory(inputs, stage) {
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
    files.set(name, digest(file))
    if (stage) copyFileSync(file, join(stage, name), constants.COPYFILE_EXCL)
  }
  for (const [path, name] of inputs) add(path, name)
  return files
}

function compressAndVerify(tmp, zip, inputs) {
  const stage = join(tmp, 'input')
  const check = join(tmp, 'verify')
  mkdirSync(stage)
  mkdirSync(check)
  const expected = inventory(inputs, stage)
  requireValid(expected.size, '空のアーカイブは作成できません')
  const name = zip ? 'evidence.zip' : 'evidence.tar.gz'
  const options = { cwd: tmp, stdio: ['ignore', 'ignore', 'pipe'], windowsHide: true }
  const env = { ...process.env }
  for (const key of ['TAR_OPTIONS', 'ZIPOPT', 'ZIP', 'UNZIP', 'UNZIPOPT']) delete env[key]
  if (zip && process.platform !== 'win32') {
    execFileSync('zip', ['-qr', '../' + name, '.'], { ...options, env, cwd: stage })
    execFileSync('unzip', ['-q', name, '-d', 'verify'], { ...options, env })
  } else {
    const tar = process.platform === 'win32' ? join(process.env.SystemRoot, 'System32', 'tar.exe') : 'tar'
    execFileSync(tar, [zip ? '-acf' : '-czf', name, '-C', 'input', '.'], { ...options, env })
    execFileSync(tar, ['-xf', name, '-C', 'verify'], { ...options, env })
  }
  for (const actual of [inventory([[check, '']]), inventory(inputs)]) {
    requireValid(actual.size === expected.size && [...expected].every(([file, sha]) => actual.get(file) === sha),
      '原本またはアーカイブの内容が一致しません')
  }
  const archive = join(tmp, name)
  chmodSync(archive, 0o600)
  return { archive, size: expected.size }
}

function main() {
  const { values, positionals } = parseArgs({
    options: { run: { type: 'string', multiple: true } }, allowPositionals: true
  })
  const [source, destination, ...reports] = positionals
  const run = values.run?.[0]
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
  for (const report of reports) {
    const path = localPath(report)
    requireValid(lstatSync(path).isFile() && basename(path) !== basename(root), '報告書のパスが不正です')
    inputs.push([path, basename(path)])
  }
  const parent = dirname(target)
  mkdirSync(parent, { recursive: true })
  const tmp = mkdtempSync(join(localPath(parent), '.evidence-'))
  try {
    const { archive, size } = compressAndVerify(tmp, /\.zip$/i.test(target), inputs)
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
  } finally {
    if (dirname(tmp) === parent && basename(tmp).startsWith('.evidence-')) rmSync(tmp, { recursive: true })
  }
}

try { main() } catch (error) {
  console.error('[archive_evidence]', error.status ? 'アーカイブ作成・検証に失敗しました' : error.message)
  process.exitCode = error.code === 'ENOENT' ? 66 : 1
}
