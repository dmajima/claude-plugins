// Only synthetic inputs. Exercise an explicit two-file handoff to another checkout.
import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { constants, copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { repo, sandbox } from '../wave0/sandbox.mjs'

const home = sandbox('transfer-')
const source = join(home, '元 repo')
const receiver = join(home, '別 checkout')
const scripts = join(repo, 'plugins/project-harness/references/scripts')
const env = { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, HOME: home,
  USERPROFILE: home, GIT_CONFIG_NOSYSTEM: '1', GIT_ALLOW_PROTOCOL: 'file' }
const options = { cwd: home, env, encoding: 'utf8' }
const git = (...args) => execFileSync('git', ['-c', 'core.hooksPath=disabled', '-C', source, ...args], options)
const commit = () => {
  git('add', '.')
  git('-c', 'user.name=Fixture', '-c', 'user.email=sample@example.invalid', 'commit', '-qm', 'sample')
}
const work = (root, ...args) => JSON.parse(execFileSync(process.execPath,
  [join(scripts, 'work.mjs'), ...args, '--root', root], options))
mkdirSync(source)
git('init', '--quiet', '-b', 'example')
writeFileSync(join(source, 'sample.txt'), 'sample')
commit()
execFileSync(process.execPath, [join(scripts, 'harness.mjs'), 'init', '--host', 'both', '--root', source, '--apply'], options)
commit()
const { task, sha } = work(source, 'start', '--topic', 'review', '--goal', '確認して引き継ぐ', '--apply')
const relative = '.agent/.local/work/' + task
const current = join(source, relative)
const next = join(receiver, relative)
const approved = ['progress.md', 'review-summary.md']
writeFileSync(join(current, approved[1]), '合成レビュー結果')
writeFileSync(join(current, 'internal.log'), 'fixture only')
work(source, 'update', '--task', task, '--sha', sha, '--status', '引き継ぎ待ち',
  '--done', '確認', '--next', 'テスト', '--artifact', approved[1], '--apply')
git('clone', '--no-hardlinks', '-q', source, receiver)
assert.ok(!existsSync(next))
function cannotResume() {
  const attempt = spawnSync(process.execPath, [join(scripts, 'work.mjs'), 'resume',
    '--root', receiver, '--task', task], options)
  assert.equal(attempt.status, 1)
}
cannotResume()
assert.ok(!existsSync(next))
mkdirSync(next, { recursive: true })
for (const file of approved) {
  cannotResume()
  copyFileSync(join(current, file), join(next, file), constants.COPYFILE_EXCL)
}
assert.deepEqual(readdirSync(next).sort(), approved)
const snapshot = work(receiver, 'resume', '--task', task)
assert.equal(snapshot.sha, work(source, 'resume', '--task', task).sha)
assert.equal(readFileSync(join(next, snapshot.artifacts[0]), 'utf8'), '合成レビュー結果')
work(receiver, 'update', '--task', task, '--sha', snapshot.sha, '--status', '完了',
  '--done', 'テスト', '--next', 'なし', '--apply')
assert.notEqual(work(receiver, 'resume', '--task', task).sha, work(source, 'resume', '--task', task).sha)
console.log('PASS independent checkout, missing inputs, allowlisted handoff and independent updates')
