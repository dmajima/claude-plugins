// ランナーの中で動く小さなレポーター。入口が外からは知れないことを、生の出力の置き場に控える。
//   values   設定ファイルが読み込んだ後の環境変数（.env など）と、使っているログイン状態にある、伏せる値
//   running  途中のテスト。時間切れで止めたときに、どこまで進んでいたかを答えるため
// 控えには秘密の値が入るので、入口は、読んだらすぐに消す。
import { readFileSync, writeFileSync } from 'node:fs'
import { isSecret } from './secret-values.mjs'

const decoded = text => { try { return decodeURIComponent(text) } catch { return text } }
// 保管された値の中の文字列と、その項目の名前。JSON でなければ、値そのもの（名前は null）。
function strings(value, name = null) {
  if (value && typeof value === 'object') return Object.entries(value).flatMap(([key, item]) => strings(item, Array.isArray(value) ? name : key))
  if (typeof value !== 'string') return []
  const texts = [...new Set([value, decoded(value)])]
  for (const text of texts) if (/^\s*[[{"]/.test(text)) try { return strings(JSON.parse(text), name) } catch { /* JSON でない */ }
  return texts.map(text => [name, text])
}
const secretKey = /sess|sid(?![a-z])|token|auth(?!or)|jwt|[cx]srf|key(?!b)|secret|pass|access|refresh/i
// 語と数を区切りでつないだものと、日時。表示の設定・場所・版など、ふつうの文にも出る。
const ordinary = /^(?:[a-z]+|\d+)(?:[-_./:+](?:[a-z]+|\d+))*$|^\d{4}-\d\d-\d\dT/i

export default class {
  values = new Map()
  running = new Map()
  states = new Set()

  keep(name, value) { if (typeof value === 'string' && value && isSecret(name, value)) this.values.set(`${name} ${value}`, [name, value]) }

  // ログイン状態の値。名前か httpOnly で秘密と分かる値は 8 文字から、ほかは 16 文字からを使う。表示の設定・日時・場所・文面のような
  // 値は、ふつうの文と区別できないので除く（場所は isSecret が除く）。
  state({ cookies = [], origins = [] }) {
    for (const { name = '', value, httpOnly } of [...cookies, ...origins.flatMap(origin => origin.localStorage ?? [])]) {
      const sure = httpOnly || secretKey.test(name)
      for (const [key, text] of strings(value)) {
        const least = (key === null ? sure : secretKey.test(key)) ? 8 : 16
        if (/^[!-~]+$/.test(text) && text.length >= least && (sure || least === 8 || !ordinary.test(text))) this.keep('SESSION', text)
      }
    }
  }

  save() {
    for (const [name, value] of Object.entries(process.env)) this.keep(name, value)
    for (const file of this.states) try { this.state(JSON.parse(readFileSync(file, 'utf8'))) } catch { /* まだ無いか、もう消えた */ }
    writeFileSync(process.env.DEEP_TEST_NOTES, JSON.stringify({ values: [...this.values.values()], running: [...this.running.values()] }), { mode: 0o600 })
  }

  onBegin({ projects }) {
    for (const { use } of projects) {
      if (typeof use.storageState === 'string') this.states.add(use.storageState)
      else if (use.storageState) this.state(use.storageState)
      for (const [name, value] of Object.entries(use.extraHTTPHeaders ?? {})) this.keep(name, value)
      for (const value of [use.httpCredentials?.password, use.proxy?.password, ...(use.clientCertificates ?? []).map(item => item.passphrase)]) this.keep('PASSWORD', value)
    }
    this.save()
  }

  onTestBegin(test) {
    const [, project, file, ...titles] = test.titlePath()
    this.running.set(test.id, { file, line: test.location.line, title: titles.join(' › '), project })
    this.save()
  }

  onTestEnd(test, { status }) {
    if (status !== 'interrupted') this.running.delete(test.id)
    this.save()
  }

  onEnd() { this.save() }
  printsToStdio() { return false }
}
