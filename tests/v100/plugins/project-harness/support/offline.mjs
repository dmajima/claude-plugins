// 先に読み込ませて、どの通信も投げるようにする部品。投げた例外を飲み込む呼び出しも見えるように、標準エラー出力に書き、終了コードを 97 にする。
// 子プロセスはそのまま起こす（git はふつうに動く）。
import { writeFileSync } from 'node:fs'
import { join } from 'node:path'

export function offlineGuard(folder) {
  const file = join(folder, 'no-network.cjs')
  writeFileSync(file, `'use strict'
const { writeSync } = require('node:fs')
const block = (target, keys, label) => {
  for (const key of keys) target[key] = function () {
    const message = 'network blocked: ' + label + '.' + key
    writeSync(2, message + '\\n')
    process.exitCode = 97
    throw Error(message)
  }
}
const net = require('node:net')
block(net, ['connect', 'createConnection', 'createServer'], 'net')
block(net.Socket.prototype, ['connect'], 'Socket')
block(net.Server.prototype, ['listen'], 'Server')
block(require('node:tls'), ['connect', 'createServer'], 'tls')
block(require('node:http'), ['request', 'get', 'createServer'], 'http')
block(require('node:https'), ['request', 'get', 'createServer'], 'https')
block(require('node:http2'), ['connect', 'createServer', 'createSecureServer'], 'http2')
block(require('node:dgram'), ['createSocket'], 'dgram')
const dns = require('node:dns')
for (const [target, label] of [[dns, 'dns'], [dns.promises, 'dns.promises'],
  [dns.Resolver.prototype, 'Resolver'], [dns.promises.Resolver.prototype, 'promises.Resolver']]) {
  block(target, Object.getOwnPropertyNames(target).filter(key => /^(lookup|resolve|reverse)/.test(key)), label)
}
block(globalThis, ['fetch', 'WebSocket', 'EventSource'], 'global')
require('node:module').syncBuiltinESMExports()
`)
  return file
}
