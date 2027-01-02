import { lookup } from 'node:dns/promises'
import { existsSync, realpathSync } from 'node:fs'
import { BlockList, isIP } from 'node:net'
import { fileURLToPath } from 'node:url'

const deny = new BlockList()
for (const range of ['0.0.0.0/8','10.0.0.0/8','100.64.0.0/10','127.0.0.0/8','169.254.0.0/16',
  '172.16.0.0/12','192.0.0.0/24','192.0.2.0/24','192.88.99.0/24','192.168.0.0/16',
  '198.18.0.0/15','198.51.100.0/24','203.0.113.0/24','224.0.0.0/3',
  '2001::/23','2001:db8::/32','2002::/16','3fff::/20']) {
  const [address, bits] = range.split('/')
  deny.addSubnet(address, Number(bits), isIP(address) === 6 ? 'ipv6' : 'ipv4')
}

export async function pin(url, allowed, resolve = lookup) {
  const match = /^https:\/\/([a-z0-9.-]+)(?::([1-9]\d{0,4}))?(?:[/?#]|$)/i.exec(url)
  if (!match || /[\s\\\x00-\x1f\x7f]/.test(url)) throw Error()
  const { hostname, port } = new URL(url)
  if (hostname !== match[1].toLowerCase() || isIP(hostname) ||
      ['localhost','metadata.google.internal','metadata.azure.com'].includes(hostname) ||
      hostname.length > 253 || hostname.split('.').some(label => !/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(label)) ||
      !allowed.split(',').some(value => value.trim().toLowerCase() === hostname)) throw Error()
  const records = await resolve(hostname, { all: true, verbatim: true })
  if (!records.length) throw Error()
  for (const { address } of records) {
    const family = isIP(address)
    if (!family || (family === 6 && (!/^[23]/.test(address) || address.includes('%'))) ||
        deny.check(address, family === 6 ? 'ipv6' : 'ipv4')) throw Error()
  }
  const ip = records[0].address
  return hostname + ':' + (port || '443') + ':' + (isIP(ip) === 6 ? '[' + ip + ']' : ip)
}

// 置き場所がリンクを通ると、起こされたときの綴りと、このファイルの実際のパスが違う。
if (process.argv[1] && existsSync(process.argv[1]) && realpathSync(process.argv[1]) === realpathSync(fileURLToPath(import.meta.url))) {
  try {
    console.log(await pin(process.argv[2], process.argv[3]))
  } catch {
    console.error('ERROR: 接続先または名前解決を確認できないため取得しません')
    process.exitCode = 1
  }
}
