// The snapshot CLI must not consult a real repository or start any external program.
require('node:child_process').execFileSync = (exe, args, opts) => {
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
