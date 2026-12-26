// ランナーの中で動く小さなレポーター。入口が外からは知れないことを、生の出力の置き場に控える。
//   values   設定ファイルが読み込んだ後の環境変数（.env など）と、使っているログイン状態にある、伏せる値
//   running  途中のテスト。時間切れで止めたときに、どこまで進んでいたかを答えるため
// 控えには秘密の値が入るので、入口は、読んだらすぐに消す。
import { readFileSync, writeFileSync } from 'node:fs'
import { isSecret } from './secret-values.mjs'

const decoded = text => { try { return decodeURIComponent(text) } catch { return text } }
const strings = item => typeof item === 'string' ? [item] : item && typeof item === 'object' ? Object.values(item).flatMap(strings) : []

export default class {
  values = new Map()
  running = new Map()
  states = new Set()

  keep(name, value) { if (typeof value === 'string' && value && isSecret(name, value)) this.values.set(`${name} ${value}`, [name, value]) }

  // ログイン状態の値。JSON なら、中の文字列。表示の設定のような短い値と、保管した文面や場所は、ふつうの文と区別できないので除く。
  state({ cookies = [], origins = [] }) {
    for (const { value } of [...cookies, ...origins.flatMap(origin => origin.localStorage ?? [])]) {
      let inner = value
      try { inner = JSON.parse(decoded(value)) } catch { /* JSON でない */ }
      const texts = typeof inner === 'object' && inner ? strings(inner).filter(text => text.length >= 16) : [value, decoded(value)]
      for (const text of texts) if (/^[!-~]{8,}$/.test(text) && !/^https?:/.test(text)) this.keep('SESSION', text)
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
