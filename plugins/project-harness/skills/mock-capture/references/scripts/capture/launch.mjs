// Starts capture.py once check-workspace.mjs has verified that the capture environment of the project still
// matches this user's record. Nothing below capture/ runs unless it does. run_via_job.sh is the entry point.
import { execFileSync, spawnSync } from 'node:child_process'
import { readFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { parseArgs } from 'node:util'

const here = dirname(fileURLToPath(import.meta.url))
const setup = join(here, '../../../../../references/scripts/setup')
// Windows searches a bare command name in the working directory before PATH unless this is set in the
// spawning process. Child processes start from this folder, never from the project.
process.env.NoDefaultCurrentDirectoryInExePath = '1'
const windows = process.platform === 'win32'
// Only these variables of the caller reach the check and the capture. Nothing is downloaded, so no proxy.
const inherited = ['PATH', 'SystemRoot', 'SystemDrive', 'TEMP', 'TMP', 'TMPDIR', 'HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'LANG', 'LC_ALL', 'NoDefaultCurrentDirectoryInExePath']
const passed = () => Object.fromEntries(Object.entries(process.env).filter(([key]) => inherited.some(name => windows ? name.toLowerCase() === key.toLowerCase() : name === key)))
// The headless shell in each environment that has a recorded digest.
const shells = { 'win32-x64': 'chrome-headless-shell-win64/chrome-headless-shell.exe', 'linux-x64': 'chrome-headless-shell-linux64/chrome-headless-shell' }
// The check and the capture together end well before the limit of run_via_job.sh (600 s), the last resort.
// On Windows, stopping Python here also ends the browser driver, which reads its input.
const budget = 540000
const started = performance.now()
const left = () => Math.floor(budget - (performance.now() - started))
const options = { 'project-root': { type: 'string' }, task: { type: 'string' }, screen: { type: 'string', multiple: true },
  width: { type: 'string' }, height: { type: 'string' }, 'no-full-page': { type: 'boolean' }, 'settle-ms': { type: 'string' },
  'timeout-ms': { type: 'string' }, replace: { type: 'string', multiple: true } }
const absolute = value => windows ? /^(?:[A-Za-z]:[\\/]|[\\/]{2})/.test(value) : value.startsWith('/')

// The options are checked for form and written out again, so capture.py reads exactly the checked project.
// capture.py checks the values themselves.
function read(args) {
  const { values, tokens } = parseArgs({ args, options, strict: true, allowPositionals: false, tokens: true })
  const given = tokens.filter(token => token.kind === 'option')
  if (given.some(token => token.value?.startsWith('-') || (!options[token.name].multiple && given.filter(other => other.name === token.name).length > 1))) {
    throw Error('Repeated or malformed option')
  }
  if (!values['project-root'] || !absolute(values['project-root'])) throw Error('No absolute project root')
  const root = resolve(values['project-root'])
  const forwarded = given.flatMap(token => token.name === 'project-root' ? ['--project-root', root] :
    token.value === undefined ? ['--' + token.name] : ['--' + token.name, token.value])
  return { root, forwarded }
}

// Its answer is JSON, also when it refuses the environment with exit code 1.
function verify(root) {
  let text
  try {
    text = execFileSync(process.execPath, [join(setup, 'check-workspace.mjs'), 'verify', '--project-root', root], { cwd: here, env: passed(), encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'], timeout: Math.min(300000, left()), windowsHide: true })
  } catch (error) { text = error.stdout }
  try { return JSON.parse(text) } catch { return undefined }
}

function stop(error, reason) {
  console.log(JSON.stringify({ tool: 'mock-capture', exitCode: 2, error, reason: String(reason).slice(0, 1000) }))
  process.exitCode = 2
}

function start(request) {
  const report = verify(request.root)
  if (report?.ok !== true) return stop('environment', report?.reason ?? 'The environment check gave no answer')
  const target = process.platform + '-' + process.arch
  const folder = JSON.parse(readFileSync(join(setup, 'browsers.json'), 'utf8')).environments[target]?.folder
  if (!folder || !shells[target]) return stop('environment', 'No recorded browser for ' + target)
  const remaining = left()
  if (remaining < 60000) return stop('timeout', 'The environment check left too little time for the capture')
  // capture.py stops starting screens 30 seconds before it would be stopped here.
  const run = spawnSync(report.python, ['-I', '-S', '-B', '-X', 'utf8', join(here, 'capture.py'), dirname(dirname(report.python)), join(report.browsers, folder, shells[target]), report.chromium, report.browserSha256, String(Math.floor(remaining / 1000) - 30), ...request.forwarded], { cwd: here, env: { ...passed(), PLAYWRIGHT_BROWSERS_PATH: report.browsers }, stdio: ['ignore', 'inherit', 'inherit'], timeout: remaining, killSignal: 'SIGKILL', windowsHide: true })
  if (run.error?.code === 'ETIMEDOUT') return stop('timeout', 'The capture took too long. capture-log.jsonl lists the screens that were done')
  if (run.error || ![0, 1, 2, 3].includes(run.status)) return stop('capture', 'The capture process ended unexpectedly')
  process.exitCode = run.status
}

function main(args) {
  let request
  try { request = read(args) } catch {
    return stop('usage', 'Give --project-root as an absolute path. Only --screen and --replace may be repeated, and there are no other arguments or values starting with "-"')
  }
  // Nothing of an unexpected error is printed: its message could quote the project.
  try { start(request) } catch { stop('capture', 'The capture could not be run') }
}

main(process.argv.slice(2))
