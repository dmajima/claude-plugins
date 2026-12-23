// The snapshot CLI must not consult a real repository or start any external program.
const cp = require('node:child_process')
const settings = '-c core.fsmonitor=false -c core.sparseCheckout=false -c core.protectNTFS=true -c core.excludesFile=/dev/null '
// git lists all of .agent in any spelling, and is asked whether .agent/.local/ is ignored with and without case.
const questions = ['ls-files -z -- :(icase).agent', ...['true', 'false'].map(value =>
  '-c core.ignorecase=' + value + ' check-ignore -q --no-index -- .agent/.local/')]
// design-bridge asks git about the project of -C with a Git directory of its own, outside that project.
cp.spawnSync = (exe, args, opts) => {
  const [option, root, gitDir, workTree, ...rest] = args
  if (exe !== 'git' || option !== '-C' || !gitDir.startsWith('--git-dir=') || gitDir.startsWith('--git-dir=' + root) ||
      workTree !== '--work-tree=' + root || !questions.some(question => rest.join(' ') === settings + question) ||
      opts.cwd === root) {
    throw Error('Unexpected external process')
  }
  return { status: 0, stdout: '', stderr: '' }
}
// The credential store asks git about its own repository.
cp.execFileSync = (exe, args, opts) => {
  // Accept the leading global options in any order. -C names the repository without making it the cwd.
  let i = 0
  let dir = opts?.cwd
  for (;;) {
    if (args[i] === '--no-optional-locks') i += 1
    else if (args[i] === '-C') { dir = args[i + 1]; i += 2 }
    else if (args[i] === '-c') i += 2
    else break
  }
  const operation = args[i]
  if (exe !== 'git' || !['rev-parse', 'ls-files', 'check-ignore'].includes(operation)) {
    throw Error('Unexpected external process')
  }
  return operation === 'rev-parse' ? dir : ''
}
require('node:module').syncBuiltinESMExports()
