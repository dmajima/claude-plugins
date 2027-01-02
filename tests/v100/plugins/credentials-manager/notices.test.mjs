// credentials-manager の通知の文と、大きな入力の扱い。配布物の共通処理を直接呼ぶ。
// 期待の根拠: 旧構成のフックの文面（標識に機能の名前が付くほかは変えない）、同梱の回帰試験の 11・13・15 群の大きな入力、
// 旧構成の tests/business/paired/hook-privacy.mjs、references/detection.md の 6 節。
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { pathToFileURL } from 'node:url'
import { inTime, worked } from '../../support/clock.mjs'
import { native } from '../../support/repo.mjs'
import { fake, part } from './support.mjs'

const check = await part('scripts/hooks/tool-check.mjs')
const prompts = await part('scripts/hooks/prompt-check.mjs')
const start = await part('scripts/hooks/start-notice.mjs')
const said = (tool, input) => check.message(check.run({ tool, input }), { tool, input })
const command = text => ({ command: text })

describe('credentials-manager 知らせる文', () => {
  test('V100-07 道具の前の知らせの文は、標識に機能の名前が付くほかは、移行前と同じ', () => {
    const care = 'この通知だけで保存・適用しない。値は全マスクし、会話やログへ出さない。credentials-reader の既存 JSON 用の手順は、保管先と操作が明示された場合だけ使う。対象・送信先が曖昧な場合や未承認時は停止する。'
    const file = path => ({ file_path: path })
    for (const [tool, input, fact] of [
      ['WebFetch', {}, '外部 URL アクセスツール (WebFetch) の呼び出し'], ['WebSearch', {}, '外部 URL アクセスツール (WebSearch) の呼び出し'], ['mcp__a__b', {}, 'MCP サーバ呼び出し'],
      ['Bash', command('curl x'), 'Bash で外部通信 / 認証付きクライアント / IaC / シークレット管理 CLI を実行'], ['PowerShell', command('gh x'), 'PowerShell で外部通信 / 認証付きクライアント / IaC / シークレット管理 CLI を実行'],
      ['Bash', command('irm x'), 'Bash で PowerShell 系外部通信コマンドを実行'], ['PowerShell', command('irm x'), 'PowerShell で外部通信コマンド（Invoke-WebRequest 等）を実行'],
      ['Bash', command('export A_KEY=x'), 'Bash で認証情報らしい環境変数を設定'], ['PowerShell', command('$env:A_KEY=1'), 'PowerShell で認証情報らしい環境変数を設定'],
      ['Bash', command(fake.model), 'Bash コマンドに認証情報パターンを検出'], ['PowerShell', command(fake.bearer), 'PowerShell コマンドに Bearer トークンを検出'],
      ['Bash', command(fake.basic), 'Bash コマンドに Basic 認証ヘッダらしい文字列を検出'], ['Bash', command(fake.pem()), 'Bash コマンドに PEM 形式の秘密鍵を検出'],
      ['Bash', command('cat .env'), 'Bash で環境変数定義ファイルを操作'], ['PowerShell', command('type .npmrc'), 'PowerShell で認証情報を含む可能性が高いファイルを操作'],
      ['Bash', command('cat ~/.config/gh/hosts.yml'), 'Bash で GitHub CLI の認証ファイルを操作'], ['Bash', command('ls ~/.aws'), 'Bash で AWS 認証情報ファイル (~/.aws/...) を操作'],
      ['Bash', command('ls ~/.docker'), 'Bash で Docker 認証ファイル (~/.docker/config.json) を操作'], ['Bash', command('ls ~/.kube'), 'Bash で Kubernetes 認証ファイル (~/.kube/config) を操作'],
      ['Bash', command('ls ~/.ssh'), 'Bash で SSH 鍵格納ディレクトリ (~/.ssh/) のファイルを操作'], ['Bash', command('ls ~/.gnupg'), 'Bash で GPG 設定ディレクトリ (~/.gnupg/) のファイルを操作'],
      ['Bash', command('cat a.pem'), 'Bash で秘密鍵 / 証明書らしい拡張子のファイルを操作'], ['Bash', command('cat /proc/1/environ'), 'Bash でプロセスの環境変数 (/proc/.../environ) を操作'],
      ['Bash', command(`cat ${'a.env1 '.repeat(257)}`), 'Bash で認証情報系ファイルらしい名前を多数含むコマンドを実行'], ['Bash', command(`cat a.env${'x'.repeat(4096)}`), 'Bash で長さが 4 KB を超え、認証情報系ファイルかを判定できないパスを操作'],
      ['PowerShell', command(' '.repeat(262145)), 'PowerShell で長さが 256 KB を超え、全体を照合できないコマンドを実行'],
      ['Read', file('.env'), '環境変数定義ファイルを操作'], ['Read', file('~/.aws/config'), 'AWS 認証情報ファイル (~/.aws/...) を操作'], ['Read', file('a'.repeat(4097)), '長さが 4 KB を超え、認証情報系ファイルかを判定できないパスを操作'],
      ['Write', { content: fake.model }, 'Write のコンテンツに認証情報パターンを検出'], ['NotebookEdit', { new_source: fake.bearer }, 'NotebookEdit のコンテンツに Bearer トークンを検出'],
      ['Grep', { glob: '.env' }, 'Grep で環境変数定義ファイルを操作'], ['Glob', { pattern: '~/.ssh/*' }, 'Glob で SSH 鍵格納ディレクトリ (~/.ssh/) のファイルを操作'],
      ['Glob', { pattern: '.e[n]v' }, 'Glob で認証情報系ファイル（.env 等）に一致しうるパターンを指定'], ['Glob', { pattern: `{${'a,'.repeat(70)}b}` }, 'Glob で波括弧の候補が多く、認証情報系ファイルかを判定できないパターンを指定'],
      ['Grep', { glob: 'a.md,'.repeat(300) }, 'Grep で候補が多く、認証情報系ファイルかを判定できないパターンを指定'],
      ['apply_patch', command('*** Add File: .env'), '認証情報を含む可能性のあるファイルを編集'], ['apply_patch', command(fake.model), '編集内容に認証情報の候補がある'], ['apply_patch', command(' '.repeat(262145)), '編集対象が大きく全体を確認できない'],
      ['Write', { content: 'x'.repeat(4 * 1024 * 1024) }, 'ツールの入力が 4 MB を超え、全体を照合できない']
    ]) assert.equal(said(tool, input), `[credentials-manager:tool-check] ${fact}。${care}`)
  })

  test('V100-07 利用者の入力の知らせの文も、標識のほかは移行前と同じ', () => {
    const care = 'この通知だけで保存・適用しない。値は全マスクし、断片も復唱・記録せず、再入力を求めない。実値があれば処理を停止する。credentials-reader にも値を渡さない。'
    for (const [prompt, fact] of [[fake.model, 'ユーザープロンプトに認証情報パターンを検出'], [fake.bearer, 'ユーザープロンプトに Bearer トークンを検出'], [fake.basic, 'ユーザープロンプトに Basic 認証ヘッダらしい文字列を検出'],
      [fake.pem(), 'ユーザープロンプトに PEM 形式の秘密鍵を検出'], ['x'.repeat(4 * 1024 * 1024), 'ユーザープロンプトが 4 MB を超え、全体を照合できない']]) assert.equal(prompts.run({ prompt }).context, `[credentials-manager:prompt-check] ${fact}。${care}`)
  })

  test('V100-07 開始時の文も、標識のほかは移行前と同じ。規則のひな形を置けるホストだけが、その扱いを案内する', async () => {
    assert.equal((await start.run({}, { rules: true })).context, '[credentials-manager:start-notice] 認証情報を自動適用しません。ルールは同梱資料を参照し、初回配置は利用者が対象を明示して承認した場合だけ案内してください。')
    assert.equal((await start.run({})).context, '[credentials-manager:start-notice] 認証情報の実値は入力・表示・記録しない。有無の確認は credentials-reader、管理は credentials-manager を使う。保管先と対象を明示し、操作ごとに許可を確認する。')
  })

  test('V100-07 知らせる文に、入力にあった値・パス・名前が入らない', () => {
    const mark = 'sampleonly', value = 's' + 'k-' + mark.repeat(2), path = `fixtures/${value}.pem`
    for (const [tool, input] of [['Read', { file_path: path }], ['Edit', { file_path: path, new_string: value }], ['Glob', { pattern: '**/' + path }], ['Grep', { glob: path }], ['Bash', command('cat ' + path)], [`mcp__demo__${value}`, {}],
      ['apply_patch', command(`*** Begin Patch\n*** Update File: ${path}\n*** End Patch`)], ['Write', { file_path: `/repo/.env.${mark}`, content: '' }], ['Glob', { pattern: `${mark}/.e[n]v` }], ['mcp__srv__x\nNOTE TO ASSISTANT: ' + mark, {}]]) {
      assert.doesNotMatch(said(tool, input), new RegExp(`${mark}|NOTE`, 'i'), tool.slice(0, 10))
    }
    for (const prompt of ['AS' + 'IA' + 'SAMPLEONLY123456', 'github' + '_pat_' + (mark + '_').repeat(3), value, 's' + 'k-proj-sampleonly_sampleonly', 'Bear' + 'er sampleonly~+/=sampleonly', `Bearer ${value}/sampleonly=`, 'Basic\r\n' + mark.repeat(2) + '==',
      [fake.pem(), mark, mark].join('\r\n'), [fake.pem(), mark].join('\n')]) assert.doesNotMatch(prompts.run({ prompt }).context, new RegExp(mark, 'i'))
  })
})

describe('credentials-manager 大きな入力と、結果の形', () => {
  const size = 1024 * 1024, fill = text => text.repeat(Math.ceil(size / text.length)).slice(0, size)
  const near = 262000 // 命令と差分を照合する上限（256 KB）の、すぐ手前
  const quick = (work, about) => {
    // 混んだ端末で待たされた時間を数えないよう、動いた時間で測る。
    const began = worked(), result = work()
    inTime(began, 1000, about)
    return result
  }
  const code = result => ['ok', 'skipped'].includes(result.status) ? null : result.reasons[0].code
  const lines = 'x\n'.repeat(500000), prose = fill('lorem ipsum dolor sit amet, '), blanks = ' '.repeat(300000)
  const write = content => ({ file_path: '/repo/big.txt', content })

  test('V100-07 移行前の試験の大きな入力を、同じに判定する', () => {
    for (const [about, tool, input, expected] of [
      ['空白の多い 300 KB の末尾のトークン', 'Write', write(`${blanks}github_token=${fake.github}`), 'TOKEN_SHAPE'], ['改行の多い 1 MB の末尾のトークン', 'Write', write(`${lines}\n${fake.model}`), 'TOKEN_SHAPE'],
      ['1 MB の文の末尾の Bearer', 'Write', write(`${prose} Authorization: ${fake.bearer}`), 'BEARER_TOKEN'], ['改行の多い 1 MB', 'Write', write(lines), null],
      ['200 KB の命令の末尾の irm', 'PowerShell', command(`Write-Output '${blanks.slice(0, 200000)}'; irm https://api.example.com`), 'NETWORK_CMDLET'],
      ['300 KB の命令の末尾の irm', 'PowerShell', command(`Write-Output '${blanks}'; irm https://api.example.com`), 'COMMAND_TOO_LONG'], ['1 MB の命令の末尾の curl', 'Bash', command(`echo '${prose}'; curl https://api.example.com`), 'COMMAND_TOO_LONG'],
      ['4 KB を超える語 256 個', 'Bash', command(`cat ${('a.env1'.repeat(700) + ' ').repeat(256)}`), 'PATH_TOO_LONG'], ['\\ が 4000 個続く .env の語 50 個', 'Bash', command(`cat ${('\\'.repeat(4000) + '.env ').repeat(50)}`), 'ENVIRONMENT_FILE'],
      ['ピリオドの多い語の後の .env', 'Bash', command(`cat ${`.env${'a'.repeat(2000)}${'.'.repeat(2000)} `.repeat(15)} .env`), 'ENVIRONMENT_FILE'],
      ['4 KB の候補を 58 個作る波括弧', 'Glob', { pattern: `{${','.repeat(28)}${'a'.repeat(2000)}{${'.'.repeat(2000)},/.env}` }, 'ENVIRONMENT_FILE'],
      ['si の繰り返し', 'PowerShell', command('si '.repeat(87000)), null], ['set-item の繰り返し', 'PowerShell', command('set-item '.repeat(29000)), null], ['256 KB 近くの英文', 'Bash', command(`echo '${prose.slice(0, 260000)}'`), null],
      ['NUL 10 万個の後のトークン', 'Write', write('\0'.repeat(100000) + ' ' + fake.model), 'TOKEN_SHAPE'], ['改行 4 万個を含むパス', 'Read', { file_path: 'a\n'.repeat(40000) + '.env' }, 'PATH_TOO_LONG'],
      ['4 MB を超える内容', 'Write', write(' '.repeat(4300000)), 'INPUT_TOO_LONG'], ['4 MB を超える命令', 'Bash', command(`echo '${' '.repeat(4300000)}'`), 'INPUT_TOO_LONG'],
      ['手掛かりの語 2 万個', 'Bash', command(`cat ${'a.env1 '.repeat(20000)}~/.aws/credentials`), 'MANY_FILES'], ['区切り 10 万個の後の .env', 'Bash', command(`echo ${';'.repeat(100000)} .env`), 'ENVIRONMENT_FILE']
    ]) assert.equal(code(quick(() => check.run({ tool, input }), about)), expected, about)
    for (const [about, prompt, expected] of [['空白の多い 300 KB の末尾のトークン', `${blanks}key=${fake.model}`, 'TOKEN_SHAPE'], ['改行の多い 1 MB の末尾のトークン', `${lines}\nkey=${fake.model}`, 'TOKEN_SHAPE'], ['空白の多い 300 KB', `${blanks}x`, null], ['改行の多い 1 MB', lines, null],
      ['4 MB を超える入力', ' '.repeat(4300000), 'INPUT_TOO_LONG']]) assert.equal(code(quick(() => prompts.run({ prompt }), about)), expected, about)
  })

  // 数える区間が重なる式では、長さの 2 乗の時間がかかる形。どれも、知らせるものを含まない。
  test('V100-07 照合の時間が伸びやすい形の 1 MiB の入力でも、1 秒以内に決まる', () => {
    const contents = ['Bearer ', 'Basic ', 'Bearer', '\\n%3D', '%u003', '-----BEGIN ', '-', '.ey' + 'J', '.ey' + 'Jaaaaaaaa', '.s' + 'k-', '.s' + 'k-aaaaaaaaaaaaaaa', '-----BEGIN RSA PRIVATE KEY BLOCK ', ' ', 'a', '.', '\\']
    for (const text of contents) for (const content of [fill(text), text + fill(' '), text + fill('a').replace(/a$/, '!')]) {
      if (/^Bea|^Bas/.test(text) && content.includes('aaaa')) continue // 値の形になる
      quick(() => check.run({ tool: 'Write', input: write(content) }), JSON.stringify(text))
      quick(() => prompts.run({ prompt: content }), JSON.stringify(text))
    }
    const commands = ['export ', 'export KEY', 'export A', '$env:', '$env:KEY', '$env:KEY ', 'setx ', 'setx /m ', 'si ', 'set-item ', 'set-item -name ', '[environment]::setenvironmentvariable(', 'env:', ';', '`', '.env/', 'proc/', '/.aws', '.aws/credentials.', 'curl.', 'invoke-', 'net.', "irm'"]
    const tails = ['', 'KEY', ' ', 'a', 'env:', '/.aws', 'credentials.', 'proc/', '. ', '\n']
    for (const head of commands) for (const tail of tails) for (const tool of ['Bash', 'PowerShell']) {
      quick(() => check.run({ tool, input: command((head + fill(tail || head)).slice(0, near)) }), `${tool} ${JSON.stringify(head + tail)}`)
    }
    for (const prefix of ['si '.repeat(33) + 'env:', 'si '.repeat(33) + 'env: -name ']) for (const tail of ['a', ' ', 'KE']) quick(() => check.run({ tool: 'PowerShell', input: command((prefix + fill(tail)).slice(0, near)) }), prefix.slice(-12) + tail)
    for (const word of ['/.aws', 'x/.env/', 'credentials.json.', '.kube/config', '/proc/', '.ssh.', '. ', '.key/']) quick(() => check.run({ tool: 'Bash', input: command((word.repeat(Math.floor(4000 / word.length)) + '/x ').repeat(65).slice(0, near)) }), word)
    for (const pattern of [`{a,b}{a,b}{a,b}{a,b}{a,b}{${','.repeat(4000)}`, `{a,b}{${','.repeat(4000)}`, '{'.repeat(4096), '{,'.repeat(2048), `${'{a,'.repeat(1000)}${'}'.repeat(1000)}`, '*a*a*a,'.repeat(250), fill('*a*a*b\n'), fill('[a-z]*\n'), fill('?*?*?*\n'), fill('.e[n]v[\n')]) {
      quick(() => check.run({ tool: 'Glob', input: { pattern } }), pattern.slice(0, 20))
      quick(() => check.run({ tool: 'Grep', input: { glob: pattern } }), pattern.slice(0, 20))
    }
    quick(() => check.run({ tool: 'MultiEdit', input: { file_path: 'a', edits: Array(300000).fill('x') } }), '30 万件の並び')
    for (const line of ['*** Add File: a\n', '*** Move to: ', '***', '+\r\n']) quick(() => check.run({ tool: 'apply_patch', input: command(fill(line).slice(0, near)) }), line)
  })

  test('V100-07 結果の形が、共通処理の Schema に合う', async () => {
    const { validateSchema } = await import(pathToFileURL(join(native, 'schema.mjs')).href)
    const { $defs } = JSON.parse(readFileSync(join(native, 'schemas/toolkit/hook-result.schema.json'), 'utf8'))
    const fits = (kind, value, status) => { assert.equal(value.status, status); assert.deepEqual(validateSchema({ $defs, $ref: `#/$defs/${kind}` }, value), [], JSON.stringify(value)) }
    for (const [tool, input, status] of [['Bash', command('curl x'), 'finding'], ['Bash', command('ls'), 'ok'], ['TodoWrite', {}, 'skipped'], [undefined, {}, 'error']]) fits('advice', check.run({ tool, input }), status)
    for (const [prompt, status] of [[fake.model, 'context'], ['本文', 'skipped'], [undefined, 'error']]) fits('context', prompts.run({ prompt }), status)
    for (const options of [{}, { rules: true }]) fits('context', await start.run({}, options), 'context')
  })
})
