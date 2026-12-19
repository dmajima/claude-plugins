// The snapshot CLI must not consult a real repository or start any external program.
require('node:child_process').execFileSync = (exe, args, opts) => {
  const first = args[0] === '--no-optional-locks' ? 1 : 0
  const operation = args[first] === '-c' ? args[first+2] : args[first]
  if (exe !== 'git' || !['rev-parse', 'ls-files', 'check-ignore'].includes(operation)) {
    throw Error('Unexpected external process')
  }
  return operation === 'rev-parse' ? opts.cwd : ''
}
require('node:module').syncBuiltinESMExports()
