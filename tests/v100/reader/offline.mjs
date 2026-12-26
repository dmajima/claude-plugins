// ネットワークへの出口を塞いだ子プロセスで、指定したプラグインを読む（V100-01）。
// 使い方: node offline.mjs <読込器のパス> <プラグイン>...
// 標準出力に { results, attempts, control } を出す。attempts は読込の間に試みた接続、control は塞いだことの確認。
import childProcess from 'node:child_process'
import dgram from 'node:dgram'
import dns from 'node:dns'
import http from 'node:http'
import https from 'node:https'
import { syncBuiltinESMExports } from 'node:module'
import net from 'node:net'
import tls from 'node:tls'
import { pathToFileURL } from 'node:url'

const attempts = []
const close = (target, names, label) => {
  for (const name of names) target[name] = () => { attempts.push(`${label}.${name}`); throw new Error(`塞いだ出口: ${label}.${name}`) }
}
const functions = target => Object.keys(target).filter(name => /^(?:lookup|resolve|reverse)/.test(name))
close(net, ['connect', 'createConnection'], 'net')
close(net.Socket.prototype, ['connect'], 'Socket')
close(tls, ['connect'], 'tls')
close(http, ['request', 'get'], 'http')
close(https, ['request', 'get'], 'https')
close(dgram, ['createSocket'], 'dgram')
close(dns, functions(dns), 'dns')
close(dns.promises, functions(dns.promises), 'dns.promises')
// 別のプロセスに頼って接続することも塞ぐ
close(childProcess, ['spawn', 'spawnSync', 'exec', 'execSync', 'execFile', 'execFileSync', 'fork'], 'child_process')
close(globalThis, ['fetch', 'WebSocket'], 'global')
syncBuiltinESMExports()

const [, , reader, ...directories] = process.argv
const { loadPlugin } = await import(pathToFileURL(reader).href)
const results = directories.map(directory => loadPlugin(directory))
const during = attempts.splice(0)

// 塞いだ出口が、本当に記録されることを確かめる
const { request } = await import('node:http')
const { lookup } = await import('node:dns')
const { spawn } = await import('node:child_process')
for (const attempt of [() => fetch('http://127.0.0.1:9/'), () => request('http://127.0.0.1:9/'), () => lookup('localhost', () => {}), () => new net.Socket().connect(9, '127.0.0.1'), () => spawn('node')]) {
  try { attempt() } catch { /* 塞いである */ }
}
process.stdout.write(JSON.stringify({ results, attempts: during, control: attempts }))
