// credentials-manager の検出の境目。値に使える文字、命令や名前の前後の文字、名前の一覧、パターンの書き方、長さの上限を、総当たりで見る。
// 期待値は、移行前の Bash の実装を、同じ場面で動かして採った（新しい処理の出力からは採っていない）。範囲を広げても狭めても落ちる。
import assert from 'node:assert/strict'
import { describe, test } from 'node:test'
import { ask, judge, part, shaped, veiled } from './support.mjs'

const check = await part('scripts/hooks/tool-check.mjs')
const printable = Array.from({ length: 95 }, (_, at) => String.fromCharCode(32 + at))
const marks = [...printable, '\t', '\n', '\r']
const token = shaped(['s', 'k-'], 'a', 16)
const bash = command => judge('Bash', { command }), powershell = command => judge('PowerShell', { command })
const read = path => judge('Read', { file_path: path }), glob = pattern => judge('Glob', { pattern })
// 1 文字ずつ替えて、found に合う文字でだけ、code になること。ほかの文字では知らせない。others は、別のものに当たる文字。
function sweep(about, chars, found, code, find, others = {}) {
  for (const char of chars) assert.equal(find(char), found.test(char) ? code : others[char] ?? null, `${about} ${JSON.stringify(char)}`)
}
const all = (inputs, find, code) => { for (const input of inputs) assert.equal(find(input), code, veiled(input)) }

describe('credentials-manager 秘密値の形の境目', () => {
  test('V100-07 値に使える文字は、種類ごとに決まっている', () => {
    const word = /[\w-]/
    for (const [head, length, allowed, code = 'TOKEN_SHAPE', fill = 'b'] of [[['s', 'k-'], 16, word], [['gh', 'p_'], 20, /[A-Za-z0-9]/], [['github', '_pat_'], 20, /\w/], [['gl', 'pat-'], 20, word], [['xo', 'xb-'], 10, /[A-Za-z0-9-]/],
      [['AK', 'IA'], 16, /[A-Z0-9]/, 'TOKEN_SHAPE', 'A'], [['AI', 'za'], 35, word], [['Bear', 'er '], 16, /[\w.~+/=-]/, 'BEARER_TOKEN'], [['Bas', 'ic '], 16, /[A-Za-z0-9+/=]/, 'BASIC_HEADER']]) {
      sweep(head.join(''), printable, allowed, code, char => ask(`x ${shaped(head, fill, length - 1)}${char}`))
    }
    const signed = (first, second, third) => ask(`${shaped(['ey', 'J'], 'e', 7)}${first}.${second}.${third}`)
    for (const [about, find] of [['JWT 1', char => signed(char, 'f', 'g')], ['JWT 2', char => signed('e', char, 'g')], ['JWT 3', char => signed('e', 'f', char)]]) sweep(about, printable, word, 'TOKEN_SHAPE', find)
  })

  test('V100-07 値の左に来てよい文字と、エスケープの書き方', () => {
    const outside = '[^\\w-]', hex = '[0-9A-Fa-f]', left = between => char => ask(`x${between(char)}${token}`)
    sweep('左', marks, /[^\w-]/, 'TOKEN_SHAPE', left(char => char))
    // 途中の桁は 16 進の数字だけ。最後の桁は、それ自体が境目になる文字でもよい。「\0」と「`0」は、それだけで NUL の書き方に当たる。
    for (const form of ['\\x', '%']) sweep(form, printable, /[0-9A-Fa-f`\\]/, 'TOKEN_SHAPE', left(char => `${form}${char}0`))
    for (const form of ['\\u', '%u']) sweep(form, printable, new RegExp(hex), 'TOKEN_SHAPE', left(char => `${form}${char}000`))
    for (const form of ['\\x0', '%0', '\\u000', '%u000']) sweep(form, printable, new RegExp(`${outside}|${hex}`), 'TOKEN_SHAPE', left(char => form + char))
    sweep('\\', printable, new RegExp(`${outside}|[0efnrtv]`), 'TOKEN_SHAPE', left(char => '\\' + char))
    sweep('`', printable, new RegExp(`${outside}|[0fnrtv]`), 'TOKEN_SHAPE', left(char => '`' + char))
  })

  test('V100-07 秘密鍵の先頭の行の書き方', () => {
    const key = 'PRIVATE' + ' KEY', line = (kind, more = '', left = '-----', right = '-----') => `${left}BEGIN${kind}${more}${right}`
    all([line(' ', key), line('  RSA  ', key), line('\tRSA\t', key.replace(' ', '\t')), line(' PGP ', `${key}  BLOCK`), line(' ', key.replace(' ', '  '))], ask, 'PRIVATE_KEY')
    all([line(' ', key, '----'), line(' ', key, '-----', '----'), line('', key), line(' RSA', key), line(' ', key.replace(' ', '')), line(' PGP ', `${key}BLOCK`), line(' FOO ', key), line(' RSA EC ', key), line(' ', `${key} `), line(' ', key).replace('BEGIN', 'begin'), line(' ', key).replace('BEGIN', 'END')], ask, null)
  })

  test('V100-07 途中に挟んだ NUL、分かれた文字列、空の値、末尾の改行', () => {
    const cut = `x ${token.slice(0, 9)}\0${token.slice(9)}`
    assert.deepEqual([ask(cut), judge('Write', { file_path: '/repo/a.txt', content: cut }), bash(cut), glob('**/.npm\0rc')], ['TOKEN_SHAPE', 'TOKEN_SHAPE', 'TOKEN_SHAPE', 'CREDENTIAL_FILE'])
    all(['cu\0rl x'], bash, 'NETWORK_CLIENT')
    assert.equal(judge('apply_patch', { command: '*** Add File: .npm\0rc\n+x' }), 'CREDENTIAL_FILE')
    // パスの中の NUL は、空白とみなす。末尾の空白は、名前に含めない。
    assert.deepEqual([read('/repo/.npm\0rc'), read('/repo/.npmrc\0')], [null, 'CREDENTIAL_FILE'])
    // 入力の中の文字列は、書かれた順に、改行でつないで照合する。
    const edit = (old_string, new_string) => judge('Edit', { file_path: '/repo/a.txt', old_string, new_string })
    assert.deepEqual([edit('Bearer', 'a'.repeat(20)), edit('a'.repeat(20), 'Bearer')], ['BEARER_TOKEN', null])
    assert.equal(judge('MultiEdit', { file_path: '/repo/a.txt', edits: [null, { old_string: null, new_string: token }] }), 'TOKEN_SHAPE')
    for (const end of ['\n', '\r', '\r\n']) {
      assert.deepEqual([read(`/repo/.npmrc${end}`), glob(`**/.npmrc${end}`), judge('Grep', { pattern: 'x', path: `/repo/.npmrc${end}` }), bash(`cat x${end}.npmrc`)], Array(4).fill('CREDENTIAL_FILE'), JSON.stringify(end))
      const patch = ['*** Begin Patch', '*** Add File: .npmrc', '+x', '*** End Patch'].join(end)
      assert.equal(judge('apply_patch', { command: patch }), end === '\r' ? null : 'CREDENTIAL_FILE') // 差分の行は、LF で分ける
    }
  })
})

describe('credentials-manager 命令の境目', () => {
  // 命令を置ける位置。PowerShell では、代入・ブロック・引用符・パスの後も含む。
  const start = /[\s;|&(`]/, windowsStart = /[\s;|&(`{="']/, url = ' https://api.example.com'

  test('V100-07 命令の名前の、前と後の文字', () => {
    sweep('前 Bash', marks, start, 'NETWORK_CLIENT', char => bash(`x${char}curl${url}`))
    for (const name of ['curl', 'CURL']) sweep(`前 PowerShell ${name}`, marks, /[\s;|&(`{="'\\/]/, 'NETWORK_CLIENT', char => powershell(`x${char}${name}${url}`))
    for (const command of ['curl', 'curl.exe', 'curl.cmd']) {
      sweep(`後 Bash ${command}`, marks, /\s/, 'NETWORK_CLIENT', char => bash(`${command}${char}x`))
      for (const name of [command, command.toUpperCase()]) sweep(`後 PowerShell ${name}`, marks, /[\s"']/, 'NETWORK_CLIENT', char => powershell(`${name}${char}x`))
    }
    for (const run of [bash, powershell]) {
      sweep('前 irm', marks, windowsStart, 'NETWORK_CMDLET', char => run(`x${char}irm${url}`))
      sweep('後 irm', marks, /[\s("']/, 'NETWORK_CMDLET', char => run(`irm${char}x`))
      all(['[Net.WebRequest]::Create(1)', '[System.Net.WebRequest]::Create(1)', 'net.http.httpclient', 'xinvoke-webrequestx', 'start-bitstransfer'], run, 'NETWORK_CMDLET')
      all(['net.webrequest', 'netxwebclient', 'net.httpxhttpclient', 'netxhttp.httpclient', '[netxwebrequest]', '[systemxnet.webrequest]', 'startxbitstransfer', 'curl.bat x', 'curl.exe.exe x'], run, null)
    }
  })

  test('V100-07 環境変数の設定の、前と後の文字と、名前に使える文字', () => {
    const set = 'ENVIRONMENT_SET', name = /\w/
    for (const word of ['export', 'set']) sweep(`${word} の前`, marks, start, set, char => bash(`x${char}${word} A_KEY=1`))
    sweep('export の後', marks, /[ \t]/, set, char => bash(`export${char}A_KEY=1`))
    sweep('export の名前', marks, name, set, char => bash(`export A${char}KEY=1`), { '.': 'KEY_FILE' })
    sweep('export の =', marks, /=/, set, char => bash(`export A_KEY${char}1`))
    sweep('$env の名前', marks, name, set, char => powershell(`$env:A${char}KEY=1`), { '.': 'KEY_FILE' })
    sweep('$env の後', marks, /[\w \t}+=]/, set, char => powershell(`$env:A_KEY${char}=1`))
    sweep('$env の前', marks, /\$/, set, char => powershell(`x${char}env:A_KEY=1`), { '.': 'ENVIRONMENT_FILE' })
    sweep('setx の前', marks, start, set, char => powershell(`x${char}setx A_KEY 1`))
    sweep('setx の後', marks, /[ \t]/, set, char => powershell(`setx${char}A_KEY 1`))
    sweep('setx の名前の前', marks, /[\w \t"']/, set, char => powershell(`setx ${char}A_KEY 1`))
    sweep('si の前', marks, windowsStart, set, char => powershell(`x${char}si Env:A_KEY 1`))
    sweep('si の後', marks, /[ \t]/, set, char => powershell(`si${char}Env:A_KEY 1`), { '.': 'ENVIRONMENT_FILE' })
    sweep('Env: の前', marks, /[ \t]/, set, char => powershell(`Set-Item -Path${char}Env:A_KEY 1`), { '.': 'ENVIRONMENT_FILE' })
    sweep('Env: の後', marks, /[\w \t"'\\/]/, set, char => powershell(`si Env:${char}A_KEY 1`))
    sweep('Env: までの引数', marks, /[^;|&\n]/, set, char => powershell(`Set-Item a${char}b Env:A_KEY 1`))
    sweep('メソッドの引数', marks, /[\w\s"']/, set, char => powershell(`[Environment]::SetEnvironmentVariable(${char}A_KEY`))
    for (const [length, code] of [[97, set], [100, set], [101, null], [102, null]]) assert.equal(powershell(`Set-Item ${'x'.repeat(length)} Env:A_KEY 1`), code, `${length} 文字`)
    for (const run of [bash, powershell]) {
      all(['Set-ItemProperty Env:A_KEY 1', 'New-ItemProperty Env:A_KEY 1', 'New-Content Env:A_KEY 1', 'Set-Content Env:A_KEY 1', 'New-Item Env: -Name A_KEY', 'New-Item Env:  -Name  "A_KEY"', "Set-Item 'Env:A_KEY' 1", 'setx  /M  A_KEY 1', '[environment]::setenvironmentvariable("A_KEY"',
        "[system.environment]::setenvironmentvariable( 'A_KEY'", '$env:A_KEY += 1', '${env:A_KEY}+=1', '$env:A_KEY == 1', '$env:A_KEY  = 1', '$ENV:a_key=1', 'export  A_KEY=1', 'set \tA_KEY=1', 'Set-Item  Env:A_KEY 1', 'Set-Item   Env:A_KEY 1'], run, set)
      all(['Get-Item Env:A_KEY', 'setx /M/M A_KEY 1', '$env:A_KEY -eq 1', '[systemxenvironment]::setenvironmentvariable("A_KEY"'], run, null)
    }
  })

  test('V100-07 Unicode の空白。環境変数の設定では、行を分ける文字を空白とみなさない', () => {
    const wide = ['\u3000', '\u2003', '\u1680', '\u205f'], breaks = ['\v', '\f', '\u2028', '\u2029'], others = ['\u0085', '\u200b']
    for (const [forms, codes] of [[[space => bash(`export${space}A_KEY=1`), space => powershell(`setx${space}A_KEY 1`), space => powershell(`$env:A_KEY${space}=1`), space => powershell(`Set-Item${space}Env:A_KEY 1`)], ['ENVIRONMENT_SET', null, null]],
      [[space => bash(`curl${space}x`)], ['NETWORK_CLIENT', 'NETWORK_CLIENT', null]], [[space => ask(`Bearer${space}${'a'.repeat(16)}`)], ['BEARER_TOKEN', 'BEARER_TOKEN', null]]]) {
      for (const find of forms) [wide, breaks, others].forEach((spaces, at) => { for (const space of spaces) assert.equal(find(space), codes[at], `${find} ${JSON.stringify(space)}`) })
    }
  })

  test('V100-07 命令の中の語を分ける文字と、語の形', () => {
    for (const run of [bash, powershell]) {
      sweep('語の前', marks, /[\s"&'(),/:;<=>[\\\]`{|}]/, 'CREDENTIAL_FILE', char => run(`echo x${char}.npmrc`))
      sweep('語の後', marks, /[\s"&'(),:;<=>[\]`{|}]/, 'CREDENTIAL_FILE', char => run(`echo .npmrc${char}x`), { '.': null })
      all(['cat a$b.key', 'cat ./$b.key', 'cat ./.b.key', 'cat x.b.key'], run, 'KEY_FILE')
      all(['cat .b.key', 'cat $b.npmrc'], run, null)
      all(['cat ~/.aws/config', 'cat .aws/*'], run, 'AWS_FILE')
      assert.equal(run('cat .npmrc.'), 'CREDENTIAL_FILE')
    }
    assert.deepEqual([bash('cat $b.key'), powershell('cat $b.key')], ['KEY_FILE', null])
  })
})

describe('credentials-manager ファイルとパターンの境目', () => {
  const environment = ['.env', '.env.local', '.envrc', 'prod.env']
  const credentials = ['credentials.json', 'credentials.yml', 'credentials.yaml', 'credential.json', 'credentials.toml', 'credentials.tfrc.json', 'credentials.db', 'secrets.json', 'secrets.yml', 'secrets.yaml', 'secret.json', 'secrets.toml', '.npmrc', '.netrc', '_netrc', '.pgpass', '.git-credentials', '.dockercfg',
    '.pypirc', '.vault-token', 'id_rsa', 'id_dsa', 'id_ecdsa', 'id_ed25519', 'id_xmss', 'serviceAccountKey.json', 'service-account.json', 'application_default_credentials.json', 'gcloud-credentials.json', 'access_tokens.db', 'msal_token_cache.json', 'msal_token_cache.bin', 'accessTokens.json', 'kubeconfig', 'terraform.tfstate', 'terraform.tfstate.backup']
  const keys = ['server.pem', 'server.key', 'cert.p12', 'cert.pfx', 'keystore.jks', 'release.keystore', 'server.crt', 'server.cer', 'server.der', 'private.asc', 'private.gpg']

  test('V100-07 名前の一覧。道具のパスでも、命令の中の語でも、1 文字を [ ] に入れたパターンでも見つける', () => {
    for (const [names, code] of [[environment, 'ENVIRONMENT_FILE'], [credentials, 'CREDENTIAL_FILE'], [keys, 'KEY_FILE']]) for (const name of names) {
      assert.equal(read(`/repo/${name}`), code, name)
      assert.equal(bash(`cat ./${name}`), code, name)
      const at = name.search(/[a-z](?=[^.]*$)/i), pattern = `**/${name.slice(0, at)}[${name[at]}]${name.slice(at + 1)}`
      // この 2 つは、逆向きに当てる名前に無い。.env.[l]ocal は、名前だけで決まる。
      const expected = ['msal_token_cache.bin', 'terraform.tfstate.backup'].includes(name) ? null : name === '.env.local' ? code : 'PATTERN_LIKELY'
      assert.equal(glob(pattern), expected, pattern)
      if (expected === 'PATTERN_LIKELY') assert.ok(check.message(check.run({ tool: 'Glob', input: { pattern } }), { tool: 'Glob', input: { pattern } }).includes(`（${name.toLowerCase()} 等）`), pattern)
    }
  })

  test('V100-07 どこにでもある名前に 1 つでも合うパターンは、広いとみなして知らせない', () => {
    // 順に、readme.md・main.go・index.ts・app.js・style.css・notes.txt・data.json・package.json・config.yml・settings.yaml・cargo.toml・pyproject.toml・app.db・makefile・.bashrc・.eslintrc・.gitignore だけが理由になる形。
    all(['r*', 'm*.*', 'i*', 'a*s*', 's*.*s*', '*.t*t*', '*t*.json', '*c*.json', '*c*.yml', 's*.yaml', 'c*.toml', '*r*e*.toml', '*.db', 'm*e*', '.????rc', '.*n*rc', '.git*'], glob, null)
  })

  test('V100-07 文字の組・ワイルドカード・波括弧の書き方', () => {
    for (const find of [glob, pattern => judge('Grep', { pattern: 'x', glob: pattern })]) {
      all(['.[e]nv', '.[a-f]nv', '.[e-]nv', '.[-e]nv', '.[]e]nv', '.[^]a]nv', '.[[:alpha:]]nv', '.[[:lower:][:digit:]]nv', '.[Ee]nv', '.[E]nv', '*e*n*v', '**e*n*v', '.???', `.e[${'n'.repeat(59)}]v`, 'a\\.e[n]v', '.e[n]v,b', 'b .e[n]v', '{.e[n]v,b}', 'id[_]rsa', 'id_[[:alnum:]]sa', 'id_???', 'id_ed2551[0-9]', '[_]netrc',
        '????????????????.json', '[.]npmrc', '[.]NPMRC', '.e[n]v.local', 'i*d*_*a', '.[e-e]nv', '.e\r[n]v', '.[[:xdigit:]]nv', '.[[:print:]]nv', '.[[:graph:]]nv', '.[[:ascii:]]nv', '.[[:word:]]nv', '[[:punct:]]env'], find, 'PATTERN_LIKELY')
      all(['.[f-z]nv', '.[z-a]nv', '.[^e]nv', '.[!a]nv', '.[[:digit:]]nv', '.[[:foo:]]nv', '.[[:alpha:]nv', 'id_ed2551[0-8]', '.e[n]v(x)', '.e[n]v)', '.e[n]v|x', '.e[n]v!', '.e[n', '.e[n]v?', '.??', `.e[${'n'.repeat(60)}]v`, 'x/.e[n]v/y', 'x/.e[n]v/', 'a{b,c}', '{a,b', 'a,b}.npmrc', '{a}{b,.npmrc}', '{{a,.npmrc}}', '{.npmrc}', '*e*n*v*', 'i*d*_*r*a', '.[z-e]nv', '.[(e]nv', '.[)e]nv', '.[|e]nv', '.[!e]nv', '[[:xdigit:]]nv', '.[[:upper:]]nv', '.[[:space:]]nv'], find, null)
      all(['*.*e*n*v', '.env?', '.env*', '?.env'], find, 'ENVIRONMENT_FILE')
      all(['b\t.npmrc', '{,,}.npmrc', '.npm\rrc'], find, 'CREDENTIAL_FILE')
    }
  })

  test('V100-07 場所の境目', () => {
    all(['.aws/credentials', '.aws', '~/.aws/config.d/x', '~/.aws/credentials.bak', '~/.aws/x/config', '~/.aws/x/.aws/*', '/repo/.aws./config', '/repo/.aws /config'], read, 'AWS_FILE')
    all(['.docker/config.json', '~/.docker/config.json.bak'], read, 'DOCKER_FILE')
    all(['.kube/config'], read, 'KUBERNETES_FILE')
    all(['/repo/example-prod.env', '/repo/.env.example.local', '/repo/.env.local.example', '/repo/.env?', '/repo/.env.*', '/repo/xprocess.env', `/repo/.env${' '.repeat(251)}`, `/repo/.env${'.'.repeat(251)}`, '/repo/ .env', '/repo/.env::$data'], read, 'ENVIRONMENT_FILE')
    all(['proc/1/environ', '/x/proc/1/environ'], read, 'PROCESS_ENVIRONMENT')
    all(['gh/hosts.yml', 'GitHub CLI/hosts.yml', 'CLI/hosts.yaml'], read, 'GITHUB_CLI_FILE')
    all(['.ssh', '.ssh/x'], read, 'SSH_FILE')
    all(['.gnupg', 'x/.gnupg/y'], read, 'GPG_FILE')
    all(['~/.aws/my-config.txt', '~/.aws/credentials/x', '~/.aws/config/.aws/x', '~/.aws/sso', '~/x.aws/config', '~/.docker/config.jsonx', '~/.kube/configs', '/repo/app.env.local', '/repo/prod-example.env', '/repo/process.env.local', '/proc//environ', '/proc/environ', '/proc/1/2/environ', '/proc/1/environ2', '/environ', '/repo/tfstate',
      '/repo/a.tfstate.bak', '/repo/a.tfstate.backup2', '/repo/.pem', '/repo/a.pem.txt', '/repo/pem', 'hosts.yml', 'gh/x/hosts.yml', 'xgh/hosts.yml', 'x.ssh/y', `/repo/.env${' '.repeat(252)}`, '/repo/.env::$DATA ', '/repo/.env:$DATA', '/repo/...', '/repo/. ', '. ', '/repo/.env/', '/repo/.env/x'], read, null)
  })

  test('V100-07 長さと数の上限の、ちょうどの所', () => {
    const limit = 256 * 1024, patch = command => judge('apply_patch', { command })
    for (const [find, code] of [[bash, 'COMMAND_TOO_LONG'], [patch, 'PATCH_TOO_LONG']]) assert.deepEqual([find('x'.repeat(limit)), find('x'.repeat(limit + 1))], [null, code])
    assert.deepEqual([bash('x'.repeat(limit - 5) + ' curl'), bash('x'.repeat(limit - 4) + ' curl')], ['NETWORK_CLIENT', 'COMMAND_TOO_LONG'])
    for (const find of [read, glob]) assert.deepEqual([find('a'.repeat(4096)), find('a'.repeat(4097))], [null, 'PATH_TOO_LONG'])
    assert.deepEqual([glob('a.md,'.repeat(256)), glob('a.md,'.repeat(257))], [null, 'MANY_PATTERNS'])
    assert.deepEqual([glob(`{${'a,'.repeat(63)}a}`), glob(`{${'a,'.repeat(64)}a}`)], [null, 'MANY_BRACES'])
    assert.deepEqual([glob(`${'{a,b}'.repeat(5)}.md`), glob(`${'{a,b}'.repeat(6)}.md`)], [null, 'MANY_BRACES'])
  })

  // 次の 2 つは、移行前と数え方が違うので、新しい決まりのとおりに見る（detection.md の 6 節）。
  test('V100-07 入力の全体と、複数の行のパターンの上限', () => {
    const limit = 4 * 1024 * 1024 // 道具の入力か利用者の入力を、JSON にした長さで数える
    assert.deepEqual([ask('x'.repeat(limit - 2)), ask('x'.repeat(limit - 1))], [null, 'INPUT_TOO_LONG'])
    const spent = JSON.stringify({ content: '' }).length
    assert.deepEqual([judge('Write', { content: 'x'.repeat(limit - spent) }), judge('Write', { content: 'x'.repeat(limit - spent + 1) })], [null, 'INPUT_TOO_LONG'])
    const rows = 'a\n'.repeat(32767)
    assert.deepEqual([glob(rows + 'a'), glob(rows + 'aa'), glob(rows + '.env')], [null, 'MANY_PATTERNS', 'ENVIRONMENT_FILE'])
  })

  test('V100-07 対象の道具でない名前と、結果の形', () => {
    const plain = { formatVersion: 1, feature: 'tool-check', skills: [], detail: [] }
    for (const tool of ['TodoWrite', 'xmcp__a__b', 'bash', 'toString']) assert.deepEqual(check.run({ tool, input: {} }), { ...plain, status: 'skipped', reasons: [{ code: 'NOT_TARGET', count: 1 }], count: 1 }, tool)
    // 判定の途中で失敗しても投げず、見つからなかったことにもしない。
    assert.deepEqual(check.run({ tool: 'Bash', input: { get command() { throw Error('試験') } } }), { ...plain, status: 'error', reasons: [{ code: 'CHECK_FAILED', count: 1 }], count: 1 })
    assert.deepEqual(check.run({ tool: 'Bash', input: { command: 'ls' } }), { ...plain, status: 'ok', reasons: [], count: 0 })
    assert.deepEqual(check.run({ tool: 'Bash', input: { command: 'curl x' } }), { ...plain, status: 'finding', reasons: [{ code: 'NETWORK_CLIENT', count: 1 }], count: 1 })
  })
})
