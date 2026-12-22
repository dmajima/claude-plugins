import { spawnSync } from 'node:child_process'
import { closeSync, openSync, readFileSync, unlinkSync, writeFileSync } from 'node:fs'
import { randomUUID } from 'node:crypto'
import { join } from 'node:path'

// Avoid reliance on socketpair EOF or flushing of nonblocking streams in nested CLI sandboxes.
export function capture(bin,args,options) {
  const {input, ...opts} = options
  const prefix = join(opts.env.TMP,randomUUID())
  const files = []
  const fds = []
  function stream(ext,data) {
    const name = prefix+ext
    writeFileSync(name,data,{flag:'wx',mode:0o600})
    files.push(name)
    const fd = openSync(name,ext==='.in'?'r':'w')
    fds.push(fd)
    return fd
  }
  try {
    const stdio = [input == null?'ignore':stream('.in',input),stream('.out',''),stream('.err','')]
    const child = spawnSync(bin,args,{...opts,stdio})
    return {...child,stdout:readFileSync(prefix+'.out','utf8'),stderr:readFileSync(prefix+'.err','utf8')}
  } finally {
    for (const fd of fds) closeSync(fd)
    for (const file of files) unlinkSync(file)
  }
}
