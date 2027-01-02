// V100-14・V100-12　ロック。期限と利用者の確認、所有者の記録、中断からの復旧。期待値は、設計書の 7.2 節・7.3 節と、9.2 節の
// V100-14 の行（期限を過ぎたロックを、確認なしに解除しない）と V100-12 の行（進捗が失われない）による。
import assert from 'node:assert/strict'
import { existsSync, mkdirSync, rmSync, utimesSync } from 'node:fs'
import { test } from 'node:test'
import { beforeCreation, beforeReplacement, beforeUnlock, clockAt, each, handed, install, place, project, record,
  work } from './bench.mjs'

const limit = '2026-12-26T00:10:00.000Z'

test('V100-14 ロックに記録のほかのものが入っていれば、解けない命令を案内せず、中身を確かめてもらう', async () => {
  // 前の版の台帳のスクリプトは、ロックの中に、プロセスの番号だけを書いたファイルを置く。
  const sample = project()
  const { task, sha } = await sample.start('作業')
  const lock = `${work}/${task}/progress.md.lock`
  sample.put(`${lock}/pid`, '99999 host')
  const past = new Date(Date.now() - 20 * 60_000)
  utimesSync(sample.at(lock), past, past)
  const { message } = await sample.refuse('PROGRESS_LOCKED', sample.update(task, sha, '--apply'))
  assert.match(message, /中身を確かめて/)
  assert.doesNotMatch(message, /unlock で解ける$/)
})

test('V100-14 10 分を超えて残ったロックは、利用者が確かめた場合に限って解く', async () => {
  const sample = project()
  const { task, sha, folder } = await sample.start('作業')
  const script = install(clockAt(limit))
  const locks = [[task, `${folder}/progress.md.lock`], ['20261226_07', `${work}/20261226_07_.lock`]]
  await each(locks, async ([target, lock]) => {
    const unlock = (...more) => ['unlock', '--target', target, ...more]
    await sample.refuse('LOCK_NOT_FOUND', unlock('--confirmed', '--apply'), { script })
    // ちょうど 10 分は、超えていない。
    for (const time of ['2026-12-26T00:09:59.000Z', '2026-12-26T00:00:00.000Z']) {
      sample.put(`${lock}/owner.json`, record(time, target))
      for (const more of [[], ['--apply'], ['--confirmed'], ['--confirmed', '--apply']]) {
        const { lock: facts, message } = await sample.refuse('LOCK_RECENT', unlock(...more), { script })
        assert.deepEqual([facts.owner, facts.pid, facts.acquiredAt, facts.target], ['codex の作業', 4321, time, target])
        for (const shown of ['codex の作業', time, target]) assert.ok(message.includes(shown))
      }
    }
    const time = '2026-12-25T23:59:59.999Z'
    sample.put(`${lock}/owner.json`, record(time, target))
    for (const more of [[], ['--apply']]) {
      const { lock: facts, message } = await sample.refuse('LOCK_UNCONFIRMED', unlock(...more), { script })
      assert.deepEqual([facts.owner, facts.acquiredAt, facts.target], ['codex の作業', time, target])
      for (const shown of ['codex の作業', time, target]) assert.ok(message.includes(shown))
    }
    assert.equal((await sample.pass(unlock('--confirmed'), { script })).preview, true)
    assert.deepEqual(sample.list(lock), ['owner.json'], 'プレビューで解けた')
    await sample.pass(unlock('--confirmed', '--apply'), { script })
    assert.ok(!existsSync(sample.at(lock)))
  })
  await sample.pass(sample.update(task, sha, '--apply'))
})

test('V100-14 所有者の記録が無いか、当てにならないロックは、ディレクトリの更新時刻で判断する', async () => {
  const sample = project()
  const place = i => [`20260101_0${i + 1}`, `${work}/20260101_0${i + 1}_.lock`]
  const cases = [null, '', '{', '[]', '{"owner":{},"pid":"x","acquiredAt":"2020-01-01T00:00:00Z"}', record('いつか', 'x'), record('2999-01-01T00:00:00Z', 'x'),
    record('2020-01-01T00:00:00Z', 'x'.repeat(5000))]
  await each(cases, async (contents, i) => {
    const [target, lock] = place(i)
    const unlock = ['unlock', '--target', target, '--confirmed', '--apply']
    mkdirSync(sample.at(lock), { recursive: true })
    if (contents !== null) sample.put(`${lock}/owner.json`, contents)
    const { lock: facts } = await sample.refuse('LOCK_RECENT', unlock)
    assert.ok(facts.ageSeconds >= 0 && facts.ageSeconds < 60)
    const old = new Date(Date.now() - 11 * 60_000)
    utimesSync(sample.at(lock), old, old)
    const { lock: seen } = await sample.refuse('LOCK_UNCONFIRMED', unlock.filter(word => word !== '--confirmed'))
    assert.equal(Math.round((Date.parse(seen.acquiredAt) - old) / 1000), 0)
    await sample.pass(unlock)
    assert.ok(!existsSync(sample.at(lock)))
  })
  const [target, lock] = place(cases.length)
  // 記録のほかに何か入っていれば、記録も含めて何も消さない。何度試しても、同じ理由と所有者を示す。
  sample.put(`${lock}/owner.json`, record('2020-01-01T00:00:00Z', target))
  sample.put(`${lock}/memo.txt`, '利用者のメモ')
  for (const more of [['--confirmed'], ['--confirmed', '--apply'], ['--confirmed', '--apply']]) {
    const { lock: facts } = await sample.refuse('LOCK_OCCUPIED', ['unlock', '--target', target, ...more])
    assert.equal(facts.owner, 'codex の作業')
  }
  assert.deepEqual([sample.list(lock), sample.load(`${lock}/memo.txt`)], [['memo.txt', 'owner.json'], '利用者のメモ'])
})

test('V100-14 解除は、detached HEAD でもできる。確かめた後に入れ替わったロックは解かない', async () => {
  const { sample, task, folder } = await handed('作業')
  const lock = `${folder}/progress.md.lock`
  const unlock = ['unlock', '--target', task, '--confirmed', '--apply']
  sample.git('switch', '-q', '--detach')
  sample.put(`${lock}/owner.json`, record('2026-01-01T00:00:00Z', task))
  const taken = record(new Date().toISOString(), task).replace('その回の目印', '次の回の目印')
  const { result } = await sample.during(unlock, install(beforeUnlock), () => {
    rmSync(sample.at(lock), { recursive: true })
    sample.put(`${lock}/owner.json`, taken)
  })
  assert.deepEqual([result.ok, result.reason, sample.load(`${lock}/owner.json`)], [false, 'LOCK_CHANGED', taken])
  sample.put(`${lock}/owner.json`, record('2026-01-01T00:00:00Z', task))
  await sample.pass(unlock)
})

test('V100-14 期限を過ぎたロックがあっても、作成と更新は、勝手に解かない', async () => {
  const sample = project()
  const script = install(clockAt('2026-12-26T03:00:00Z'))
  sample.put(`${work}/20261226_01_.lock/owner.json`, record('2026-12-26T00:00:00Z', '20261226_01'))
  const { task, sha, folder } = await sample.pass(['start', '--topic', '作業', '--goal', '目的', '--apply'], { script })
  assert.equal(task, '20261226_02_作業')
  sample.put(`${folder}/progress.md.lock/owner.json`, record('2026-12-26T00:00:00Z', task))
  const refused = await sample.refuse('PROGRESS_LOCKED', sample.update(task, sha, '--apply'), { script })
  assert.deepEqual([refused.lock.owner, refused.lock.ageSeconds], ['codex の作業', 3 * 3600])
  assert.match(sample.load(refused.draft), /^## 更新\n/)
  for (const lock of [`${work}/20261226_01_.lock`, `${folder}/progress.md.lock`]) assert.deepEqual(sample.list(lock), ['owner.json'])
})

test('V100-14 ロックには、所有者・プロセス番号・取得時刻・対象を書く', async () => {
  const { sample, task, sha, folder } = await handed('作業')
  const script = install(beforeReplacement, beforeCreation)
  const peek = async (args, path) => {
    const from = Date.now()
    const { seen, result } = await sample.during(args, script, () => JSON.parse(sample.load(`${path()}/owner.json`)))
    const { token, acquiredAt, ...facts } = seen
    assert.match(acquiredAt, /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$/)
    assert.ok(token && Date.parse(acquiredAt) >= from && Date.parse(acquiredAt) <= Date.now())
    assert.equal(result.ok, true, result.stdout)
    return { facts, result }
  }
  const lock = () => `${folder}/progress.md.lock`
  const updated = await peek(sample.update(task, sha, '--apply', '--owner', 'claude-1'), lock)
  assert.deepEqual(updated.facts, { owner: 'claude-1', pid: updated.result.pid, target: task })
  const made = await peek(['start', '--topic', '次', '--goal', '目的', '--apply', '--owner', 'codex-1'],
    () => `${work}/${sample.list(work).find(name => name.endsWith('_.lock'))}`)
  assert.deepEqual(made.facts, { owner: 'codex-1', pid: made.result.pid, target: made.result.task.slice(0, 11) })
})

test('V100-12 途中で強制終了しても、進捗は壊れず、残ったロックを確かめて解けば、続けられる', async () => {
  const { sample, task, sha, folder } = await handed('作業')
  const before = sample.load(`${folder}/progress.md`)
  const later = install(clockAt(new Date(Date.now() + 60 * 60_000).toISOString()))
  await sample.during(sample.update(task, sha, '--apply', '--owner', '落ちた AI'), install(beforeReplacement), () => {}, { kill: true })
  assert.equal(sample.load(`${folder}/progress.md`), before)
  const stopped = await sample.refuse('PROGRESS_LOCKED', sample.update(task, sha, '--apply'))
  assert.equal(stopped.lock.owner, '落ちた AI')
  await sample.refuse('LOCK_UNCONFIRMED', ['unlock', '--target', task, '--apply'], { script: later })
  await sample.pass(['unlock', '--target', task, '--confirmed', '--apply'], { script: later })
  await sample.pass(sample.update(task, sha, '--apply'))

  // 予約だけを残して落ちたとき、次の作業は次の番号になり、解いた番号は、また使える。
  const start = ['start', '--topic', '次', '--goal', '目的', '--apply']
  await sample.during(start, install(beforeCreation), () => {}, { kill: true })
  const [left] = sample.list(work).filter(name => name.endsWith('_.lock'))
  const target = left.slice(0, 11)
  const next = await sample.pass(start)
  assert.notEqual(next.task.slice(0, 11), target)
  await sample.pass(['unlock', '--target', target, '--confirmed', '--apply'], { script: later })
  if (next.task.slice(0, 8) === target.slice(0, 8)) assert.equal((await sample.pass(start)).task.slice(0, 11), target)
})

test('V100-12 自分のロックを解けなければ、更新の成功とともに、残ったことを伝える。人のロックは消さない', async () => {
  const script = install(beforeReplacement)
  for (const [name, left, act] of [
    ['中に別のファイルがある', ['memo.txt', 'owner.json'], (sample, lock) => sample.put(`${lock}/memo.txt`, '利用者のメモ')],
    ['別のロックに変わった', ['owner.json'], (sample, lock) => sample.put(`${lock}/owner.json`, record(new Date().toISOString(), 'x'))]
  ]) {
    const { sample, task, sha, folder } = await handed('作業')
    const lock = `${folder}/progress.md.lock`
    const { result } = await sample.during(sample.update(task, sha, '--apply'), script, () => act(sample, lock))
    assert.deepEqual([result.ok, result.lockLeft], [true, lock], name)
    assert.equal((await sample.pass(['resume', '--task', task])).sha, result.sha)
    assert.deepEqual(sample.list(lock), left, name)
  }
  // ロックごと消されていれば、残っていない。
  const { sample, task, sha, folder } = await handed('作業')
  const { result } = await sample.during(sample.update(task, sha, '--apply'), script, () => rmSync(sample.at(`${folder}/progress.md.lock`), { recursive: true }))
  assert.deepEqual([result.ok, result.lockLeft], [true, undefined])
})
