#!/usr/bin/env bash
# Isolated fixtures only. No network or DNS.
set -euo pipefail
cd "$(dirname "$0")/../.."
node --input-type=module <<'NODE'
import assert from 'node:assert/strict'
import {resolveDocument} from './plugins/deep-code-review/references/scripts/scope/document.mjs'
assert.match(resolveDocument('.', 'plugins/coding/README.md'), /README\.md$/)
for (const invalid of ['../README.md','/README.md','C:\\README.md','plugins','missing.md','plugins/../README.md','.git/config','file:stream']) {
  assert.throws(() => resolveDocument('.', invalid))
}
import {pin} from './plugins/deep-code-review/references/scripts/fetch/pin.mjs'
const url = 'https://docs.example/path'
const resolve = (...ips) => async () => ips.map(address => ({ address }))
assert.equal(await pin(url, 'docs.example', resolve('93.184.216.34')), 'docs.example:443:93.184.216.34')
assert.equal(await pin('https://docs.example:8443', 'docs.example', resolve('2606:4700::1')), 'docs.example:8443:[2606:4700::1]')
for (const address of ['127.0.0.1','::1','::ffff:10.0.0.1','fe80::1','169.254.169.254','FD00::1','bad']) {
  await assert.rejects(pin(url, 'docs.example', resolve('93.184.216.34', address)))
}
for (const target of ['http://docs.example','https://docs.example:444:443','https://docs.example@other.example','https://x.docs.example']) {
  await assert.rejects(pin(target, 'docs.example', resolve('93.184.216.34')))
}
NODE
unset https_proxy HTTPS_PROXY all_proxy ALL_PROXY
node() { echo 'docs.example:443:93.184.216.34'; }
curl() {
  [[ "$1" == -q && "$*" == *'--globoff'* && "$*" == *'--resolve docs.example:443:93.184.216.34'* ]] || return 2
  while (($#)); do
    case "$1" in
      -L|--location*) return 2 ;;
      -o) printf private > "$2" ;;
    esac
    shift
  done
  printf '%s' "$STATUS"
}
export -f node curl
fetch() { STATUS="$1" bash plugins/deep-code-review/references/scripts/fetch/safe_fetch.sh https://docs.example/ docs.example; }
[[ "$(fetch 200)" == private ]]
for status in 301 302 307 401 500; do
  if result=$(fetch "$status" 2>&1); then exit 1; fi
  [[ "$result" != *private* && "$result" == *ERROR* ]]
done
echo 'Public URL, DNS pin and response checks OK'
