'use strict'
// For the tests of the design skills: the record of capture environments is kept in the account's home folder, so
// HOME stands in for it, in this process and in the node children that it starts with execFileSync.
const cp = require('node:child_process')
const os = require('node:os')
const userInfo = os.userInfo
os.userInfo = (...args) => ({ ...userInfo(...args), homedir: process.env.HOME })
const execFileSync = cp.execFileSync
cp.execFileSync = (file, args, options) =>
  execFileSync(file, file === process.execPath ? ['--require', __filename, ...args] : args, options)
require('node:module').syncBuiltinESMExports()
