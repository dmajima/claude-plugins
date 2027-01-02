// 作業の新規作成・一覧・再開・更新と、残ったロックの解除。記録を残さない作業のフォルダ。
import { randomUUID } from 'node:crypto'
import { Refusal, check } from './report.mjs'
import { addUpdate, answerIn, checkId, checkNumber, checkTopic, dayIn, firstContents, readProgress, stateIn, unknownState,
  zoneIn } from './progress.mjs'
import { area, openProject, refuseNested } from './repository.mjs'
import { secretKind } from './secrets.mjs'
import { settingsPlace } from './settings.mjs'
import { describeLock, digest, isInnerPath } from './storage.mjs'

const work = `${area}/work`
const listLimit = 100

// 進捗とロックに書く文に、秘密値を入れない。値は説明にも出さない。
function refuseSecrets(texts) {
  for (const [name, text] of Object.entries(texts)) {
    const kind = text === undefined ? undefined : secretKind(text)
    check(!kind, 'SECRET_FOUND', `--${name} に、${kind}の形をした値がある`)
  }
}

export function start({ root, topic, goal, owner, gitignore, apply }, clock) {
  refuseSecrets({ topic, goal, owner })
  const name = checkTopic(topic)
  const { files, ...project } = openProject(root, 'work')
  const { branch, head } = project.position()
  // Git は全角の空白をブランチの名前に許すが、記録しても、再開のときに読み取れない。
  check(!/\s/.test(branch), 'PROGRESS_INVALID', `空白の入ったブランチの名前は記録できない: ${branch}`)
  const now = clock()
  const timezone = zoneIn(files.read('.agent/project.md'))
  const day = dayIn(timezone, now)
  const contents = firstContents({ goal, branch, head, now, gitignore })

  if (apply) files.folder(work)
  for (let number = 1; number <= 99; number++) {
    const target = `${day}_${String(number).padStart(2, '0')}`
    const task = `${target}_${name}`
    const folder = `${work}/${task}`
    // 予約（<番号>_.lock）も、その番号の作業フォルダと同じく、使用中とみなす。
    const reservation = `${target}_.lock`
    const taken = () => files.list(work).filter(entry => entry.startsWith(`${target}_`))
    const report = () => ({ timezone, ignored: project.ignored(...placesOf(folder)), gitignoreAnswer: gitignore ?? null })
    if (taken().length) continue
    if (!apply) {
      return { preview: true, task, folder, contents, ...report(),
        gitignoreAppend: gitignore === 'add' ? project.addIgnoreLine(false) : null }
    }
    const made = files.exclusive(`${work}/${reservation}`, { owner, target, clock }, () => {
      if (taken().some(entry => entry !== reservation)) return null
      const gitignoreAppend = gitignore === 'add' ? project.addIgnoreLine(true) : null
      files.folder(folder)
      files.create(`${folder}/progress.md`, contents)
      return { task, folder, sha: digest(contents), status: stateIn(contents), branch, base: head, ...report(), gitignoreAppend }
    }, () => null)
    if (made) return made
  }
  throw new Refusal('NUMBERS_EXHAUSTED', day)
}

// 作業 ID を採れないリポジトリ（コミットが無い、ブランチの上にいない）で、記録を残さない作業に使うフォルダ。名前は、作業 ID と違う形にして、
// 番号を使わず、一覧と再開の対象にもしない。
export function folder({ root, apply }) {
  const { files, ignored } = openProject(root, 'work')
  let place
  do place = `${work}/no-id-${randomUUID().slice(0, 8)}`
  while (files.stat(place))
  const made = { folder: place, ignored: ignored(...placesOf(place)) }
  if (!apply) return { preview: true, ...made }
  files.folder(place)
  return made
}

// --- 続きの作業 ---------------------------------------------------------------------------------------------

function findFolder(files, given) {
  const task = checkId(given)
  const names = files.list(work)
  const name = names.includes(given) ? given : names.find(entry => entry.normalize('NFC') === task)
  check(name && files.stat(`${work}/${name}`)?.isDirectory(), 'TASK_NOT_FOUND', task)
  refuseNested(files, `${work}/${name}`)
  return { task: name, folder: `${work}/${name}` }
}

function readTask(files, given) {
  const { task, folder } = findFolder(files, given)
  const file = `${folder}/progress.md`
  const data = files.read(file)
  check(data, 'PROGRESS_INVALID', 'progress.md が無い')
  return { task, folder, file, sha: digest(data), ...readProgress(data) }
}

function findArtifact(files, folder, path) {
  const info = isInnerPath(path) && files.stat(`${folder}/${path}`)
  check(info, 'ARTIFACT_INVALID', path)
  return info
}

// 続けてよい作業かどうか。bases は、基準コミットの書き方から、確かめた完全な SHA への対応。
function checkTask({ folder, branch, commit, artifacts }, files, position, bases) {
  check(branch === position.branch, 'BRANCH_MISMATCH', `進捗は ${branch}、今は ${position.branch}`)
  check(bases.has(commit), 'BASE_MISMATCH', commit)
  for (const path of artifacts) findArtifact(files, folder, path.replace(/\/$/, ''))
}

// 作業フォルダと、その中に書くもの。
const placesOf = folder => ['', 'progress.md', 'inputs/x', 'workspace/x'].map(path => `${folder}/${path}`)

function openTask(root, given) {
  const { files, ...project } = openProject(root, 'work')
  const position = project.position()
  const seen = readTask(files, given)
  const bases = project.ancestors([seen.commit])
  checkTask(seen, files, position, bases)
  return { ...project, ...seen, files, head: position.head, base: bases.get(seen.commit) }
}

export function resume({ root, task: given }) {
  const { task, folder, sha, branch, base, head, contents, artifacts, ignored } = openTask(root, given)
  return { task, folder, sha, status: stateIn(contents), branch, base, head, contents, artifacts, ignored: ignored(...placesOf(folder)),
    gitignoreAnswer: answerIn(contents) }
}

// 続きの候補を選ぶための一覧。progress.md の更新時刻の新しい順。条件は resume と同じで、続けられない作業には、resume が
// 止まるときの理由コードを付ける。読めた所までの状態とブランチは、そのまま返す。
export function list({ root }) {
  const { files, ...project } = openProject(root, 'work')
  const position = project.position()
  // 1 つの作業で止まっても、その理由だけを残して、ほかの作業を続ける。
  const attempt = (row, action) => {
    if (row.reason) return
    try { action() } catch (error) {
      if (!(error instanceof Refusal) && !error.syscall) throw error
      row.reason = error.reason ?? 'IO_FAILED'
    }
  }
  const rows = files.list(work).filter(name => /^\d{8}_\d\d_(?!\.lock$)/.test(name)).map(task => {
    const row = { task, status: unknownState, branch: null, updatedAt: null }
    attempt(row, () => { row.updatedAt = files.stat(`${work}/${task}/progress.md`)?.mtime.toISOString() ?? null })
    return row
  })
  rows.sort((a, b) => (b.updatedAt ?? '').localeCompare(a.updatedAt ?? '') || (a.task < b.task ? 1 : -1))
  const tasks = rows.slice(0, listLimit)
  const seen = new Map()
  for (const row of tasks) attempt(row, () => {
    const read = readTask(files, row.task)
    seen.set(row, read)
    Object.assign(row, { status: stateIn(read.contents), branch: read.branch })
  })
  const bases = project.ancestors([...new Set([...seen.values()].map(({ commit }) => commit))])
  for (const row of tasks) attempt(row, () => checkTask(seen.get(row), files, position, bases))
  return { tasks, total: rows.length }
}

export function update({ root, task: given, sha: expected, status, done, decision, next, artifact, owner, gitignore, apply }, clock) {
  refuseSecrets({ done, decision, next, artifact, owner })
  const { files, task, folder, file, sha, contents, ignored, addIgnoreLine } = openTask(root, given)
  if (artifact !== undefined) check(findArtifact(files, folder, artifact).isFile(), 'ARTIFACT_INVALID', artifact)
  const { changes, updated } = addUpdate(contents, { status, done, decision, next, now: clock(), artifact, gitignore })
  check(stateIn(updated) === status, 'PROGRESS_INVALID',
    '閉じていないコードフェンスがあり、追記した状態を読めなくなる。閉じてから、resume で読み直す')
  const report = () => ({ ignored: ignored(...placesOf(folder)), gitignoreAnswer: answerIn(updated) })
  if (!apply) {
    return { preview: true, task, folder, sha, status, changes, conflict: sha !== expected, ...report(),
      gitignoreAppend: gitignore === 'add' ? addIgnoreLine(false) : null }
  }

  const stop = (reason, advice, facts) => {
    const draft = files.keepDraft(file, changes)
    throw new Refusal(reason, `${advice}。書けなかった内容は ${draft} に残した`, { draft, ...facts })
  }
  const conflict = () => stop('PROGRESS_CONFLICT', 'resume で読み直してから、更新をやり直す', { sha: digest(files.read(file)) })
  // 追記の元にした内容も、置き換える直前の内容も、呼び出し元が読んだものと同じであること。
  if (sha !== expected) conflict()
  const lock = `${file}.lock`
  return files.exclusive(lock, { owner, target: task, clock }, () => {
    if (digest(files.read(file)) !== expected) conflict()
    const gitignoreAppend = gitignore === 'add' ? addIgnoreLine(true) : null
    if (!files.replace(file, expected, updated)) conflict()
    return { task, folder, sha: digest(updated), status, ...report(), gitignoreAppend }
  }, () => {
    const { facts, text } = files.blocker(lock, clock())
    stop('PROGRESS_LOCKED', text, { lock: facts })
  })
}

// --- 残ったロック -------------------------------------------------------------------------------------------

export function unlock({ root, target, plugin, file, scope, confirmed, apply }, clock) {
  const { files, lock: path } = target === undefined ? settingsPlace({ root, plugin, file, scope }) : workLock(root, target)
  const lock = files.lockAt(path)
  check(lock, 'LOCK_NOT_FOUND', path)
  const { expired, facts, text } = describeLock(lock, clock())
  check(expired, 'LOCK_RECENT', text, { lock: facts })
  // 利用者が置いたものかもしれないので、消さない。記録も残し、所有者を後から確かめられるようにする。
  check(!lock.occupied, 'LOCK_OCCUPIED', `${text}。中身を確かめて、手で片付ける`, { lock: facts })
  check(confirmed, 'LOCK_UNCONFIRMED', `${text}。持ち主がもう動いていないことを利用者が確かめたら、--confirmed を付ける`, { lock: facts })
  if (!apply) return { preview: true, lock: facts }
  check(files.release(path, lock.mark), 'LOCK_CHANGED', text, { lock: facts })
  return { lock: facts }
}

// 作業 ID なら progress.md のロック、yyyyMMdd_nn なら番号の予約。
function workLock(root, target) {
  checkNumber(target)
  const { files } = openProject(root, 'work')
  return { files, lock: /^\d{8}_\d\d$/.test(target) ? `${work}/${target}_.lock` : `${findFolder(files, target).folder}/progress.md.lock` }
}
