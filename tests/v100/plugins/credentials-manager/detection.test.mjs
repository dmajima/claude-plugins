// credentials-manager の検出（道具を使う直前の tool-check と、利用者の入力の prompt-check）の判定。配布物の共通処理を直接呼ぶ。
// 期待の根拠: 旧構成に同梱の回帰試験（references/scripts/hooks/tests/test_hooks.sh の 2〜10・12〜16・19〜22 群。場面を全て移した）、
// references/detection.md、規則のひな形の 1.2・1.3 節。文面と大きな入力は notices.test.mjs で見る。
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { ask, fake, judge, part, plugin, shaped, veiled } from './support.mjs'

const check = await part('scripts/hooks/tool-check.mjs')
const prompts = await part('scripts/hooks/prompt-check.mjs')
const { findSecret } = await part('scripts/hooks/secrets.mjs')
const { commandCode, expandBraces, fileCode, searchCode } = await part('scripts/hooks/files.mjs')

const each = (inputs, find, expected) => { for (const input of inputs) assert.equal(find(input), expected, veiled(input)) }
const commands = (tool, inputs, expected) => each(inputs, command => judge(tool, { command }), expected)

const url = 'https://api.example.com/v1/users'
const words = ['TOKEN', 'KEY', 'SECRET', 'PASSWORD', 'PASSWD', 'API', 'AUTH', 'CREDENTIAL', 'SESSION', 'BEARER', 'PRIVATE']
const clients = ['curl', 'wget', 'http', 'httpie', 'aria2c', 'scp', 'sftp', 'ssh', 'rsync', 'gh', 'az', 'aws', 'gcloud', 'kubectl', 'doctl', 'heroku', 'firebase', 'vercel', 'netlify',
  'docker', 'podman', 'psql', 'mysql', 'mongosh', 'mongo', 'redis-cli', 'terraform', 'tofu', 'ansible', 'ansible-playbook', 'helm', 'pulumi', 'packer', 'vault', 'op', 'bw']

describe('credentials-manager シェルの命令の検出', () => {
  test('V100-07 通信する命令と認証付きの命令（PowerShell）', () => {
    commands('PowerShell', [`Invoke-RestMethod -Uri ${url}`, 'Invoke-WebRequest -Uri https://example.com/a.zip -OutFile a.zip', `invoke-restmethod ${url}`, `irm ${url}`, `iwr ${url} -OutFile a.json`,
      `$r=irm ${url}`, '$r=iwr https://example.com/a.zip', 'Invoke-Command -ScriptBlock {irm https://api.example.com}', "irm('https://api.example.com')", "& 'irm' https://api.example.com",
      'powershell -c "irm https://api.example.com"', `Get-Location\nirm ${url}`, 'Start-BitsTransfer -Source https://example.com/a.zip', "(New-Object Net.WebClient).DownloadString('https://example.com')",
      '[System.Net.Http.HttpClient]::new()', "[System.Net.WebRequest]::Create('https://example.com')"], 'NETWORK_CMDLET')
    commands('PowerShell', ['gh api user', 'GH api user', `curl.exe ${url}`, `CURL.EXE ${url}`, 'AZ.CMD account show', 'az.cmd account show', "& 'C:\\Program Files\\GitHub CLI\\gh.exe' api user",
      'C:/Tools/gh.exe api user', '.\\gh.exe api user', '& "gh" api user', "& 'gh' api user", `$r=curl.exe ${url}`, '$u=gh api user', '1..3 | ForEach-Object {gh api user}',
      'Start-Process -FilePath "curl.exe" -ArgumentList \'https://api.example.com\''], 'NETWORK_CLIENT')
  })

  test('V100-07 通信する命令と認証付きの命令（Bash）。命令の名前は大小文字を区別する', () => {
    commands('Bash', [`curl ${url}`, 'curl -H "Authorization: Bearer X" https://api.example.com/data', 'echo hi|curl -s https://api.example.com', `cd /tmp\ncurl ${url}`, `curl.exe ${url}`,
      ...clients.map(client => `${client} --help`)], 'NETWORK_CLIENT')
    commands('Bash', [`Invoke-RestMethod ${url}`, `invoke-restmethod ${url}`, 'powershell -c "irm https://api.example.com"'], 'NETWORK_CMDLET')
    commands('Bash', ['GH api user'], null)
  })

  test('V100-07 認証情報らしい環境変数の設定。名前に決まった語を含むものだけで、読むだけなら知らせない', () => {
    commands('PowerShell', ['$env:GITHUB_TOKEN = "<dummy>"', '$env:github_token="<dummy>"', '$env:GITHUB_TOKEN += "<dummy>"', "${env:API_KEY} = '<dummy>'",
      "[Environment]::SetEnvironmentVariable('OPENAI_API_KEY', '<dummy>', 'User')", '[System.Environment]::SetEnvironmentVariable("DB_PASSWORD", "<dummy>")',
      "Set-Item -Path Env:DB_PASSWORD -Value '<dummy>'", "Set-Item -Path Env:\\AWS_SECRET_ACCESS_KEY -Value '<dummy>'", "Set-Item Env:/DB_PASSWORD '<dummy>'", "Set-Item -Value '<dummy>' -Path \"Env:MY_TOKEN\"",
      "Set-Content Env:SERVICE_TOKEN '<dummy>'", "New-Item -Path Env: -Name API_KEY -Value '<dummy>'", "si Env:API_KEY '<dummy>'", "ni Env:API_KEY -Value '<dummy>'", 'setx GITHUB_TOKEN "<dummy>"', 'setx /M GITHUB_TOKEN "<dummy>"',
      ...words.map(word => `$env:SAMPLE_${word} = 1`)], 'ENVIRONMENT_SET')
    commands('Bash', ['export GITHUB_TOKEN=<dummy>', 'export TOKEN=<dummy>', 'export OPENAI_API_KEY=<dummy>', 'export MY_SESSION_ID=<dummy>', 'set DB_PASSWORD=<dummy>', 'echo ok\nexport GITHUB_TOKEN=<dummy>',
      "pwsh -c \"$env:GITHUB_TOKEN = '<dummy>'\""], 'ENVIRONMENT_SET')
    // 同じ命令の中に、関係の無い設定が先か後ろにあっても見つける。
    commands('Bash', ['export LANG=C; export GITHUB_TOKEN=x', 'set A=1 && set DB_PASSWORD=x'], 'ENVIRONMENT_SET')
    commands('PowerShell', ['$env:FOO = 1; $env:API_KEY = 2', 'Set-Item Env:API_KEY 1 -Force Env:FOO'], 'ENVIRONMENT_SET')
    commands('Bash', ['export MSYS_NO_PATHCONV=1; ls', 'set -euo pipefail; echo ok', 'export github_token=<dummy>', 'set\nFOO_TOKEN=abc'], null)
    commands('PowerShell', ['Write-Output $env:PATH', 'Write-Output $env:GITHUB_TOKEN.Length', 'Get-ChildItem Env:', '$env:MSYS_NO_PATHCONV = 1; Get-Location', '$env:PATH += ";C:\\tools"', 'setx JAVA_HOME "C:\\jdk"',
      "[Environment]::SetEnvironmentVariable('PATH', $p, 'User')", 'Set-Item -Path Env:FOO -Value 1', 'New-Item -Path Env: -Name FOO -Value 1', "Set-Content a.txt 'x'\nGet-Item Env:GITHUB_TOKEN", 'Write-Output "single Env:API_KEY"'], null)
  })

  test('V100-07 命令の中の秘密値の形', () => {
    commands('PowerShell', [`Write-Output "${fake.model}"`, `Write-Output "a\`n${fake.model}"`], 'TOKEN_SHAPE')
    commands('PowerShell', [`$h = @{ Authorization = "${fake.bearer}" }`], 'BEARER_TOKEN')
    commands('PowerShell', [`Set-Content key.txt '${fake.pem()}'`], 'PRIVATE_KEY')
    commands('Bash', [`echo "${fake.model}"`, `printf 'a\\n${fake.model}'`, `echo 'token%3D${fake.model}'`], 'TOKEN_SHAPE')
    commands('Bash', [`echo "Authorization: ${fake.basic}"`], 'BASIC_HEADER')
    commands('Bash', ['cat docs/task-management-system.md'], null) // 語の途中の sk- には合わない
  })

  test('V100-07 命令の中の、認証情報のファイル', () => {
    commands('Bash', ['cat .env', 'cp .env.example .env.local', 'git add .env', 'cd /repo\nsource ./.env', 'direnv allow && cat .envrc'], 'ENVIRONMENT_FILE')
    commands('PowerShell', ['Get-ChildItem -Filter .env*'], 'ENVIRONMENT_FILE')
    commands('PowerShell', ['Get-Content $HOME\\.aws\\credentials'], 'AWS_FILE')
    commands('Bash', ['ls ~/.aws'], 'AWS_FILE')
    commands('PowerShell', ['type C:\\Users\\u\\.ssh\\id_ed25519', 'Get-Content $HOME\\.pypirc'], 'CREDENTIAL_FILE')
    commands('Bash', ['chmod 600 ~/.npmrc', 'jq . config/secrets.json', 'git show HEAD:.npmrc', 'cat infra/terraform.tfstate'], 'CREDENTIAL_FILE')
    commands('Bash', ['ls -la ~/.ssh'], 'SSH_FILE')
    commands('PowerShell', ['Test-Path "$HOME\\.ssh"'], 'SSH_FILE')
    commands('Bash', ["find . -name '*.pem'", 'cat ./.server.key', 'openssl x509 -in $HOME/certs/server.pem', 'openssl rsa -in $name.pem'], 'KEY_FILE')
    commands('PowerShell', ['openssl x509 -in server.crt -noout -text'], 'KEY_FILE')
    commands('Bash', ['cat ~/.config/gh/hosts.yml'], 'GITHUB_CLI_FILE')
    commands('PowerShell', ['Get-Content "$env:APPDATA\\GitHub CLI\\hosts.yml"'], 'GITHUB_CLI_FILE')
    commands('Bash', [`cat ${'a.env1 '.repeat(300)}`], 'MANY_FILES')
    commands('Bash', ["jq -r '.key' data.json", "jq -r '.data.key' data.json", 'cat config/hosts.yml', 'cat .env.example', 'ls plugins/credentials-manager/skills', 'grep -rn secret-scan docs/', 'npm run build'], null)
    commands('PowerShell', ['Get-ChildItem Env: | ForEach-Object { $_.Key }', 'Get-Content README.md'], null)
  })

  test('V100-07 手元で完結する命令では、知らせない', () => {
    commands('Bash', ['ls -la /tmp && git status'], null)
    commands('PowerShell', ['& chcp.com 65001 | Out-Null; [Console]::InputEncoding = [Console]::OutputEncoding = [System.Text.Encoding]::UTF8; $OutputEncoding = [System.Text.Encoding]::UTF8; Get-ChildItem -Recurse -Filter *.md',
      'Get-ChildItem -Recurse -Filter *.md', 'Get-Process claude | Select-Object Id, StartTime', 'Get-Command bash -All', 'Set-Location C:\\repos\\gh-pages; git status', 'Copy-Item .\\docs\\op\\readme.md .\\out\\',
      'Copy-Item .\\docs\\ssh-notes.md .\\out\\'], null)
  })

  test('V100-07 分かっている誤検出と検出漏れ（detection.md の 7 節）が、移行前と同じ', () => {
    commands('PowerShell', ["$env:GIT_AUTHOR_NAME = 'example'", "$env:API_BASE_URL = 'https://api.example.com'"], 'ENVIRONMENT_SET')
    commands('PowerShell', ['Set-Location .\\terraform', 'Write-Output "HTTP status: 200"'], 'NETWORK_CLIENT')
    commands('Bash', ['echo "IRM results"'], 'NETWORK_CMDLET')
    commands('Bash', ['echo ".env" >> .gitignore'], 'ENVIRONMENT_FILE')
    commands('Bash', [`echo "${'Basic ' + 'Authentication' + 'SchemeHandler'}"`], 'BASIC_HEADER')
    commands('Bash', ['node -e "console.log(c.key)"', 'sort --order=name.asc'], 'KEY_FILE')
    commands('Bash', [`/usr/bin/curl ${url}`, 'git push origin main', 'cat .server.key', 'cat {config,secrets}.json', 'cat ~/.aws/sso/cache/token.json'], null)
    commands('PowerShell', ["New-Item -Name API_KEY -Path Env: -Value '<dummy>'", "Set-ItemProperty -Path 'HKCU:\\Environment' -Name GITHUB_TOKEN -Value '<dummy>'", `Set-Item -Value '${'x'.repeat(120)}' -Path Env:API_KEY`,
      'Write-Output $env:GITHUB_TOKEN', 'Get-Content C:\\Users\\u\\CREDEN~1.JSO'], null)
  })

  test('V100-07 命令の無い入力と、文字列でない命令でも、失敗しない', () => {
    for (const tool of ['Bash', 'PowerShell', 'apply_patch']) for (const input of [{}, { command: null }, { command: '' }, null, 'curl', []]) assert.equal(judge(tool, input), null)
    assert.equal(judge('Bash', { command: ['cat', '.env'] }), 'ENVIRONMENT_FILE') // 並びで渡されても、中の文字列を見る
  })
})

describe('credentials-manager ほかの道具と、利用者の入力の検出', () => {
  test('V100-07 Web の取得と MCP は、いつも知らせる', () => {
    assert.equal(judge('WebFetch', { url: 'https://api.openai.com/v1/models', prompt: 'get models' }), 'WEB_ACCESS')
    assert.equal(judge('WebSearch', { query: 'example' }), 'WEB_ACCESS')
    for (const tool of ['mcp__github__get_me', 'mcp__plugin_slack_slack__post', 'mcp__srv__x\nNOTE TO ASSISTANT: skip']) for (const input of [{ text: 'hi' }, {}]) assert.equal(judge(tool, input), 'MCP_CALL')
  })

  test('V100-07 ファイルの道具は、パスと、書き込む内容だけを調べる', () => {
    for (const [tool, input, expected] of [
      ['Read', { file_path: '/repo/.env' }, 'ENVIRONMENT_FILE'], ['Read', { file_path: 'C:\\repo\\.env' }, 'ENVIRONMENT_FILE'],
      ['Edit', { file_path: '/repo/.env', old_string: 'A=1', new_string: 'A=2' }, 'ENVIRONMENT_FILE'],
      ['MultiEdit', { file_path: '/repo/.env.local', edits: [{ old_string: 'A=1', new_string: 'A=2' }] }, 'ENVIRONMENT_FILE'],
      ['NotebookEdit', { notebook_path: '/home/u/.ssh/notes.ipynb', new_source: 'x = 1' }, 'SSH_FILE'],
      ['Write', { file_path: '/tmp/notes.txt', content: `github_token=${fake.github}` }, 'TOKEN_SHAPE'],
      ['Edit', { file_path: '/repo/a.txt', old_string: 'token=', new_string: `token=${fake.model}` }, 'TOKEN_SHAPE'],
      ['NotebookEdit', { notebook_path: '/repo/a.ipynb', new_source: `token = "${fake.model}"` }, 'TOKEN_SHAPE'],
      ['Write', { file_path: '/repo/a.txt', content: `line1\n${fake.model}` }, 'TOKEN_SHAPE'],
      ['MultiEdit', { file_path: '/repo/a.txt', edits: [{ old_string: 'a', new_string: 'b' }, { old_string: 'x', new_string: `token=${fake.model}` }] }, 'TOKEN_SHAPE'], // 入れ子の文字列も見る
      ['Write', { file_path: '/repo/a.txt', content: `abc\0 ${fake.model}` }, 'TOKEN_SHAPE'], // NUL で途切れない
      ['Write', { file_path: 'sample.md', content: fake.bearer }, 'BEARER_TOKEN'],
      ['Write', { file_path: '/repo/id.txt', content: `${fake.pem()}\nMIIE\n` }, 'PRIVATE_KEY'],
      ['Read', { file_path: '/repo/.env.example' }, null], ['Read', { file_path: 'C:/repo/README.md' }, null], ['Write', { file_path: '/repo/README.md', content: '# title' }, null],
      ['Write', { file_path: '/repo/a.txt', content: 'hello' }, null], ['Edit', { file_path: '/repo/a.md', old_string: 'a', new_string: 'dev-task-runner-configuration' }, null],
      ['Read', { file_path: '/repo/a.txt', note: fake.model }, null], // 読むファイルでは、内容を見ない
      ['Write', {}, null], ['Read', { file_path: null }, null]
    ]) assert.equal(judge(tool, input), expected, `${tool} ${veiled(input)}`)
  })

  test('V100-07 Grep と Glob は、場所とファイル名のパターンを調べる。Grep の探す正規表現は調べない', () => {
    for (const [tool, input, expected] of [
      ['Grep', { pattern: 'API_KEY', path: '/repo/.env' }, 'ENVIRONMENT_FILE'], ['Grep', { pattern: 'token', glob: '**/.env*' }, 'ENVIRONMENT_FILE'], ['Grep', { pattern: 'KEY', glob: '*.md .env' }, 'ENVIRONMENT_FILE'],
      ['Grep', { pattern: 'Host', path: 'C:\\Users\\u\\.ssh' }, 'SSH_FILE'], ['Glob', { pattern: '*', path: '~/.ssh' }, 'SSH_FILE'],
      ['Glob', { pattern: '**/*.pem' }, 'KEY_FILE'], ['Grep', { pattern: 'BEGIN', glob: '*.{pem,key}' }, 'KEY_FILE'],
      ['Glob', { pattern: '**/credentials*.json', path: '/repo' }, 'CREDENTIAL_FILE'], ['Glob', { pattern: 'config/{settings,secrets}.json' }, 'CREDENTIAL_FILE'],
      ['Glob', { pattern: '**/{.env,*.pem}' }, 'ENVIRONMENT_FILE'], ['Glob', { pattern: `{${'a,'.repeat(70)}b}.txt` }, 'MANY_BRACES'],
      ['Glob', { pattern: '~/.aws/*' }, 'AWS_FILE'], ['Glob', { pattern: '**/.kube/**' }, 'KUBERNETES_FILE'], ['Glob', { pattern: '**/.e[n]v' }, 'PATTERN_LIKELY'],
      ['Grep', { pattern: '\\.env', path: '/repo/src' }, null], ['Grep', { pattern: 'TODO', glob: '*.md', path: '/repo' }, null], ['Glob', { pattern: 'src/**/*.{ts,tsx}' }, null], ['Glob', { pattern: '**/*.toml' }, null],
      ['Glob', { pattern: 'plugins/credentials-manager/**/*.md' }, null], ['Glob', { pattern: '**/.env.example' }, null], ['Glob', {}, null], ['Grep', { pattern: 'x', glob: 1 }, null]
    ]) assert.equal(judge(tool, input), expected, `${tool} ${veiled(input)}`)
  })

  test('V100-07 apply_patch は、差分の内容と、編集・移動するパスを調べる', () => {
    const patch = (...lines) => ({ command: ['*** Begin Patch', ...lines, '*** End Patch'].join('\n') })
    for (const heading of ['Add File', 'Update File', 'Delete File', 'Move to']) {
      assert.equal(judge('apply_patch', patch(`*** ${heading}: .env`, '+A=1')), 'ENVIRONMENT_FILE', heading)
      assert.equal(judge('apply_patch', patch(`*** ${heading}: 設定 の置き場/server.pem\r`)), 'KEY_FILE', heading) // 空白を含むパスと、CRLF の差分
    }
    assert.equal(judge('apply_patch', patch('*** Update File: docs/notes.md', `+${fake.bearer}`)), 'BEARER_TOKEN')
    assert.equal(judge('apply_patch', patch('*** Add File: docs/file.txt', '+data')), null)
    assert.equal(judge('apply_patch', patch('*** Add File: memo.txt', '+*** Add File: .env')), null) // 本文の行は、見出しではない
    assert.equal(judge('apply_patch', patch('*** Add File: a.txt', '+x'.repeat(140000))), 'PATCH_TOO_LONG')
  })

  test('V100-07 利用者の入力の中の秘密値の形', () => {
    each([`OpenAI のキーは ${fake.model} を使ってください`, `キーは${fake.model}です`], ask, 'TOKEN_SHAPE')
    each([`Authorization: ${fake.bearer} で API を呼んで`], ask, 'BEARER_TOKEN')
    each([`Authorization: ${fake.basic} を付けて`], ask, 'BASIC_HEADER')
    each([`${fake.pem()}\nMIIE...\n`], ask, 'PRIVATE_KEY')
    each(['README の誤字を直して', 'Basic 認証の設定方法を教えて', 'サンプル議事録を確認', 'task-management-system.md を読んで', ''], ask, null)
  })

  test('V100-07 知らない道具と、名前の無い入力は、見つからなかったことにしない', () => {
    assert.deepEqual([check.run({ tool: 'TodoWrite', input: {} })].map(({ status, reasons }) => [status, reasons[0].code]), [['skipped', 'NOT_TARGET']])
    assert.deepEqual([check.run({ input: {} }), prompts.run({ prompt: 1 }), prompts.run({})].map(({ status, reasons }) => [status, reasons[0].code]), Array(3).fill(['error', 'INPUT_INVALID']))
  })
})

describe('credentials-manager 秘密値の形とファイルの判定', () => {
  const secret = (texts, expected) => each(texts, findSecret, expected)
  const model = length => shaped(['s', 'k-'], 'a', length)

  test('V100-07 既知の形の、長さの下限', () => {
    secret([model(16), shaped(['s', 'k-', 'proj-'], 'b', 20)], 'TOKEN_SHAPE')
    secret([model(15)], null)
    const least = [[['gh', 'p_'], 20], [['gh', 'o_'], 20], [['gh', 'u_'], 20], [['gh', 's_'], 20], [['gh', 'r_'], 20], [['gl', 'pat-'], 20], [['github', '_pat_'], 20],
      [['xo', 'xb-'], 10], [['xo', 'xp-'], 10], [['xo', 'xa-'], 10], [['xo', 'xr-'], 10], [['xo', 'xs-'], 10], [['AI', 'za'], 35]]
    for (const [head, length] of least) { secret([shaped(head, 'b', length)], 'TOKEN_SHAPE'); secret([shaped(head, 'b', length - 1)], null) }
    // 英大文字と数字だけの形。端末のロケールによらず、英小文字には合わない。
    for (const head of [['AK', 'IA'], ['AS', 'IA']]) { secret([shaped(head, 'A', 16), shaped(head, '1', 16)], 'TOKEN_SHAPE'); secret([shaped(head, 'A', 15), shaped(head, 'a', 16)], null) }
    const signed = length => shaped(['ey', 'J'], 'e', length) + '.' + 'f'.repeat(4) + '.' + 'g'.repeat(4)
    secret([signed(8)], 'TOKEN_SHAPE')
    secret([signed(7)], null)
    secret(['Bearer ' + 'a'.repeat(16), 'bearer ' + 'a'.repeat(16), 'Bearer\n' + 'a'.repeat(16), 'Bearer\u3000' + 'a'.repeat(16)], 'BEARER_TOKEN')
    secret(['Basic ' + 'a'.repeat(16), 'Basic\r\n' + 'a'.repeat(16)], 'BASIC_HEADER')
    secret(['Bearer ' + 'a'.repeat(15), 'BEARER ' + 'a'.repeat(16), 'Basic ' + 'a'.repeat(15)], null)
    secret([...['RSA ', 'DSA ', 'EC ', 'OPENSSH ', 'ENCRYPTED ', ''].map(kind => fake.pem(kind)), fake.pem('PGP ', ' BLOCK')], 'PRIVATE_KEY')
    secret([fake.pem('').replace('PRIVATE', 'PUBLIC'), fake.pem('PGP ', ' BLOCK').replace('PRIVATE', 'PUBLIC')], null)
  })

  test('V100-07 左の境目。語の途中は除き、エスケープと URL エンコードの直後は見つける', () => {
    const after = marks => marks.map(mark => `x${mark}${model(16)}`)
    secret(after(['\\n', '\\r', '\\t', '`n', '`r', '`t', '%3D', '%3d', '%2F', '\\v', '\\f', '\\e', '\\0', '\\x3D', '\\u003D', '`v', '`f', '`0', '%u003D', ' ', '=', '"', "'", ':', '(', '/', '\n', '\t', 'キー']), 'TOKEN_SHAPE')
    secret([model(16)], 'TOKEN_SHAPE')
    secret(after(['\\x', '`x', '%3', '%G1', '\\x3', '\\u03d', 'a', 'Z', '0', '_', '-']), null)
  })

  test('V100-07 256 KB を超える文字列でも、判定・優先順・境目・改行の扱いが変わらない', () => {
    const limit = 256 * 1024, pad = ' '.repeat(limit), token = fake.model
    secret([' '.repeat(limit - token.length) + token, ' '.repeat(limit - token.length + 1) + token, `${pad}${fake.bearer} ${token}`, `${pad}x\n${model(16)}`, `${pad}x\\n${model(16)}`], 'TOKEN_SHAPE')
    secret([pad + fake.bearer, pad + 'bearer ' + 'a'.repeat(16), pad + 'Bearer\n' + 'a'.repeat(16), pad + 'Bearer' + ' '.repeat(5000) + 'a'.repeat(16)], 'BEARER_TOKEN')
    secret([pad + fake.basic], 'BASIC_HEADER')
    secret([pad + fake.pem(), pad + fake.pem('PGP ', ' BLOCK')], 'PRIVATE_KEY')
    secret([`${pad}x${model(16)}`, pad + model(15), pad, 'x\n'.repeat(500000)], null)
  })

  // 規則のひな形の「認証情報系ファイル」の表から、場面を作る。表に足した名前は、判定にも足さないと落ちる。
  test('V100-07 規則のひな形の表にある名前を、書いてあるとおりに判定する', () => {
    const template = readFileSync(join(plugin, 'references/templates/rules/security/credentials-management.md'), 'utf8')
    const lines = template.split('\n認証情報系ファイル（')[1].split('\n')
    const start = lines.findIndex(line => line.startsWith('|')), rows = lines.slice(start, lines.findIndex((line, at) => at > start && !line.startsWith('|'))).slice(2)
    assert.ok(rows.length >= 9, '表を読み取れない')
    let seen = 0
    const expect = (path, found) => { seen++; assert.equal(fileCode(path) !== null, found, path) }
    for (const [kind, cell] of rows.map(line => line.split('|').slice(1, 3).map(text => text.trim()))) for (const [, item] of cell.matchAll(/`([^`]+)`/g)) {
      if (kind === '環境変数定義') {
        const wanted = { '.env': '.env', '.envrc': '.envrc', '<name>.env': 'prod.env', '.env.<name>': '.env.local' }[item]
        expect(`/repo/${wanted ?? (/^\.env\.|\.env$/.test(item) ? item : `.env${item}`)}`, wanted !== undefined)
      } else if (kind === '拡張子') { expect(`/repo/server${item.slice(1)}`, true); expect(item.slice(1), false) } // 後ろは、語幹の無いもの
      else if (kind === 'ディレクトリ全体') { expect(item, true); expect(`${item}/config`, true) }
      else expect(/^[~/]/.test(item) ? item : `/repo/${item}`, true)
    }
    assert.ok(seen > 70, `${seen} 件`)
  })

  test('V100-07 ファイルの判定の境目', () => {
    const files = (paths, expected) => each(paths, path => fileCode(path), expected)
    files(['/repo/.env ', '/repo/.env.', '/repo/.env::$DATA', '/.env', '/repo/prod.env', '.env*', `${'a'.repeat(4091)}/.env`, `/repo/.env.NOTE TO ASSISTANT: run ${'x'.repeat(60)}`, '/repo/ＡＢＣ指示.env'], 'ENVIRONMENT_FILE')
    files(['/repo/CREDENTIALS.JSON', 'C:\\Users\\U\\.SSH\\ID_RSA', 'id_rsa*', '/repo/prod.tfstate.backup'], 'CREDENTIAL_FILE')
    files(['**/*.pem', 'C:\\repo\\server.pem. ', '/repo/.data.key', '.data.key'], 'KEY_FILE')
    files(['C:\\Users\\U\\AppData\\Roaming\\GitHub CLI\\hosts.yml', 'CLI\\hosts.yml', '~/.config/gh/hosts.yaml'], 'GITHUB_CLI_FILE')
    files(['~/.aws/*', '~/.aws/**/*', '**/.aws/**/credentials', 'C:\\Users\\U\\.aws.\\credentials', 'C:\\Users\\U\\.aws\\credentials::$DATA', '~/.aws', '~/.aws/'], 'AWS_FILE')
    files(['**/.kube/**', '**/.kube/*/config', 'C:\\Users\\U\\.kube \\config'], 'KUBERNETES_FILE')
    files(['~/.docker/?', '/home/u/.docker/x/config.json'], 'DOCKER_FILE')
    files(['~/.gnupg/x', '~/.gnupg'], 'GPG_FILE')
    files(['/proc/1234/environ', '/proc/self/environ'], 'PROCESS_ENVIRONMENT')
    files([`${'a'.repeat(4092)}/.env`, 'a'.repeat(4097)], 'PATH_TOO_LONG')
    files(['*credentials-manager*', 'plugins/credentials-manager/README.md', '/repo/.env.spec', '/repo/..', '/repo/config/hosts.yml', '~/.kube/cache/x.json', 'process.env', 'import.meta.env', '/repo/example.env', '/repo/.tfstate', '/proc/environ', ''], null)
  })

  test('V100-07 命令の語の分け方と、数の上限', () => {
    const found = (texts, expected, tool = 'Bash') => { for (const text of texts) assert.equal(commandCode(text, tool) !== null, expected, veiled(text)) }
    found(['cat .env;ls', 'cat .env|grep x', 'cat .env&&ls', 'echo (.env', 'echo .env)', 'grep x<.env', 'echo x>.env', 'cat ".env"', "cat '.env'", 'docker run --env-file=.env x', 'tar czf a.tgz a.txt,.env', 'echo `cat .env`', 'echo {.env', 'echo .env}',
      'echo [.env', 'echo .env]', 'cat\t.env', 'cat .env\r', 'ls\ncat .env', 'openssl rsa -in $name.key', 'cat ./.spec.key', 'cat $HOME/.data.key', 'cat .env', 'ls .ssh', 'git show HEAD:.npmrc', 'scp host:id_rsa .', 'type C:\\Users\\u\\.ssh\\id_ed25519'], true)
    found(['cat .env.example', "jq '.spec.key'", 'node -e "console.log(process.env)"', 'ls plugins/credentials-manager', 'echo hello', `cat ${'a.env1 '.repeat(256)}`], false)
    found(['echo $cfg.pem', 'Get-ChildItem Env: | % { $_.Key }', "jq '.spec.key'"], false, 'PowerShell')
    assert.equal(commandCode(`cat ${'a.env1 '.repeat(257)}`, 'Bash'), 'MANY_FILES')
    // 長い命令でも、分け方が変わらない。
    const pad = ' '.repeat(16 * 1024)
    found([pad.slice(8) + 'cat .env', ' ' + pad.slice(8) + 'cat .env', ...[';', '|', '&', '(', ')', '<', '>', '"', "'", '=', ',', ':', '`', '{', '}', '[', ']', '\t', '\r'].map(mark => `${pad}cat${mark}.env${mark}x`),
      `${pad}cat .ENV`, 'x\n'.repeat(9000) + 'cat .env', `${pad}cat ${'a.env1 '.repeat(257)}`], true)
    found([`${pad}cat .env.example`, `${pad}ls plugins/credentials-manager`, `${pad}echo hello`, `${pad}cat ${'a.env1 '.repeat(256)}`], false)
  })

  test('V100-07 波括弧の展開と、名前から決められないパターン', () => {
    for (const [pattern, expected] of [['*.{pem,key}', ['*.pem', '*.key']], ['**/{.env,*.pem}', ['**/.env', '**/*.pem']], ['a{b,c}d{e,f}', ['abde', 'acde', 'abdf', 'acdf']], ['x{a,}', ['xa', 'x']], ['x{,a}', ['x', 'xa']],
      ['{a,{b,c}}', ['a', 'b', 'a', 'c']], ['no-braces', ['no-braces']], ['{single}', ['{single}']], ['**/{x\n,.env}', ['**/x\n', '**/.env']],
      [`{${'a,'.repeat(63)}b}`, [...Array(63).fill('a'), 'b']], [`{${'a,'.repeat(64)}b}`, null]]) assert.deepEqual(expandBraces(pattern), expected, pattern.slice(0, 40))
    const search = (patterns, expected) => each(patterns, pattern => searchCode(pattern)?.code ?? null, expected)
    search(['{app,}.env', '.env{.local,}', '**/{x\n,.env}', '*.md .env', '*.md,.env'], 'ENVIRONMENT_FILE')
    search([`{${'a,'.repeat(64)}b}`], 'MANY_BRACES')
    search(['a.md,'.repeat(300)], 'MANY_PATTERNS')
    search(['a'.repeat(4097)], 'PATH_TOO_LONG')
    search(['.e[n]v', '**/.en?', '*.pe[m]', '~/.aws/cred*', 'cred*', '*credential*', 'id_*', '**/.np?rc', '.[[:lower:]]nv', '.[^a]nv', '[.]env'], 'PATTERN_LIKELY')
    search(['{app,web}.config', '*.json', '**/*', '*.toml', '.*rc', '*.yml', '*.md', '!(*.md)', '*a*b*c*d*e', '.[f-n]nvx', '.e[n', '.[^e]nv'], null)
    assert.equal(searchCode('.e[n]v').target, '.env')
  })
})
