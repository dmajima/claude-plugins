// 作業の新規作成・再開・更新と、残ったロックの解除。
import { Refusal, check } from './report.mjs'
import { addUpdate, answerIn, checkNumber, checkTask, checkTopic, dayIn, firstContents, readProgress, stateIn, zoneIn } from './progress.mjs'
import { area, openProject } from './repository.mjs'
import { settingsPlace } from './settings.mjs'
import { describeLock, digest, isInnerPath } from './storage.mjs'

const work = `${area}/work`

export function start({ root, topic, goal, owner, gitignore, apply }, clock) {
  const name = checkTopic(topic)
  const { files, ...project } = openProject(root, 'work')
  const { branch, head } = project.position()
  // Git は全角の空白をブランチの名前に許すが、記録しても、再開のときに読み取れない。
  check(!/\s/.test(branch), 'PROGRESS_INVALID', `空白の入ったブランチの名前は記録できない: ${branch}`)
  const now = clock()
  const day = dayIn(zoneIn(files.read('.agent/project.md')), now)
  const contents = firstContents({ goal, branch, head, now, gitignore })

  if (apply) files.folder(work)
  for (let number = 1; number <= 99; number++) {
    const target = `${day}_${String(number).padStart(2, '0')}`
    const task = `${target}_${name}`
    const folder = `${work}/${task}`
    // 予約（<番号>_.lock）も、その番号の作業フォルダと同じく、使用中とみなす。
    const reservation = `${target}_.lock`
    const taken = () => files.list(work).filter(entry => entry.startsWith(`${target}_`))
    const exclusion = () => ({ ignored: project.ignored(), gitignoreAnswer: gitignore ?? null })
    if (taken().length) continue
    if (!apply) {
      return { preview: true, task, folder, contents, ...exclusion(),
        gitignoreAppend: gitignore === 'add' ? project.addIgnoreLine(false) : null }
    }
    const made = files.exclusive(`${work}/${reservation}`, { owner, target, clock }, () => {
      if (taken().some(entry => entry !== reservation)) return null
      const gitignoreAppend = gitignore === 'add' ? project.addIgnoreLine(true) : null
      files.folder(folder)
      files.create(`${folder}/progress.md`, contents)
      return { task, folder, sha: digest(contents), status: stateIn(contents), branch, base: head, ...exclusion(), gitignoreAppend }
    }, () => null)
    if (made) return made
  }
  throw new Refusal('NUMBERS_EXHAUSTED', day)
}

function findFolder(files, given) {
  const task = checkTask(given)
  const names = files.list(work)
  const name = names.includes(given) ? given : names.find(entry => entry.normalize('NFC') === task)
  check(name && files.stat(`${work}/${name}`)?.isDirectory(), 'TASK_NOT_FOUND', task)
  return { task: name, folder: `${work}/${name}` }
}

function openTask(root, given) {
  const { files, ...project } = openProject(root, 'work')
  const position = project.position()
  const { task, folder } = findFolder(files, given)
  const file = `${folder}/progress.md`
  const data = files.read(file)
  check(data, 'PROGRESS_INVALID', 'progress.md が無い')
  const { branch, commit, ...progress } = readProgress(data)
  check(branch === position.branch, 'BRANCH_MISMATCH', `進捗は ${branch}、今は ${position.branch}`)
  const base = project.ancestor(commit)
  const findArtifact = path => {
    const info = isInnerPath(path) && files.stat(`${folder}/${path}`)
    check(info, 'ARTIFACT_INVALID', path)
    return info
  }
  for (const path of progress.artifacts) findArtifact(path.replace(/\/$/, ''))
  return { ...project, ...position, ...progress, files, task, folder, file, base, sha: digest(data), findArtifact }
}

export function resume({ root, task: given }) {
  const { task, folder, sha, branch, base, head, contents, artifacts, ignored } = openTask(root, given)
  return { task, folder, sha, status: stateIn(contents), branch, base, head, contents, artifacts, ignored: ignored(),
    gitignoreAnswer: answerIn(contents) }
}

export function update({ root, task: given, sha: expected, status, done, next, artifact, owner, gitignore, apply }, clock) {
  const { files, task, folder, file, sha, contents, findArtifact, ignored, addIgnoreLine } = openTask(root, given)
  if (artifact !== undefined) check(findArtifact(artifact).isFile(), 'ARTIFACT_INVALID', artifact)
  const { changes, updated } = addUpdate(contents, { status, done, next, now: clock(), artifact, gitignore })
  check(stateIn(updated) === status, 'PROGRESS_INVALID',
    '閉じていないコードフェンスがあり、追記した状態を読めなくなる。閉じてから、resume で読み直す')
  const report = () => ({ ignored: ignored(), gitignoreAnswer: answerIn(updated) })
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

export function unlock({ root, target, plugin, file, scope, confirmed, apply }, clock) {
  const { files, lock: path } = target === undefined ? settingsPlace({ root, plugin, file, scope }) : workLock(root, target)
  const lock = files.lockAt(path)
  check(lock, 'LOCK_NOT_FOUND', path)
  const { expired, facts, text } = describeLock(lock, clock())
  check(expired, 'LOCK_RECENT', text, { lock: facts })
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
