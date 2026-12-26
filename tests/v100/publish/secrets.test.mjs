// V100-13(a) 公開判定のうち、機密情報を含む差分と、証跡に残った個人の値。
// 期待値は、設計書 9.2 節（V100-13 の行: どれも合格にしない。移行前の基準に、秘密値や個人情報を含めない）、
// 11.3 節（PR では差分、公開前は全体を見る。証跡に、秘密値と個人情報を残さない）、
// 4.2 節・4.3 節（秘密値を設定に書かない。環境値・ヘッダー・URL に保存しない）から決める。
// 秘密値の形は、発行元が公開している形と、公開の手順の資料（marketplace-publish の secret-scan.md の 2 節）から採る。
// 値は全て合成で、実行時に組み立てる。ここに書くと、このファイル自身が検査で不合格になる。
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { join } from 'node:path'
import { describe, test } from 'node:test'
import { adapter, builtRepository, core, ledgerFile, targetsFile } from '../support/example.mjs'
import { legacyRepository, legacyRoot } from '../support/legacy.mjs'
import { assertPassed, assertUnchanged, check, cli, cloned, commit, editJson, editText, explain, git, launch, native, readText, scaffold, snapshot, write } from '../support/repo.mjs'

// --- 合成の値 ------------------------------------------------------------------------------------------------

const upper = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', lower = upper.toLowerCase(), digits = '0123456789', base62 = upper + lower + digits
// 種が同じなら同じ値になる、偏りの無い文字列。
function draw(seed, length, letters = base62) {
  let text = ''
  for (let i = 0; text.length < length; i++) for (const byte of createHash('sha512').update(`${seed}/${i}`).digest()) text += letters[byte % letters.length]
  return text.slice(0, length)
}
const encoded = value => Buffer.from(typeof value === 'string' ? value : JSON.stringify(value)).toString('base64url')
const github = seed => `ghp_${draw(seed, 36)}`
// 予約された名前ではない、実在しないホスト。
const host = `${draw('host', 16, lower)}.net`
const block = kind => [`-----BEGIN ${kind}-----`, '', ...[1, 2, 3].map(i => draw(`${kind}${i}`, 64)), `-----END ${kind}-----`]
const pem = kind => block(kind).filter(Boolean).join('\n')

// 名前 → 秘密値を含む文。
const secrets = {
  // 発行元が形を公開しているもの
  'AWS のアクセスキー ID': `AKIA${draw('akia', 16, `${upper}234567`)}`,
  'AWS の一時的なアクセスキー ID': `ASIA${draw('asia', 16, `${upper}234567`)}`,
  'AWS のシークレットアクセスキー（共有の設定ファイルの形）': `aws_secret_access_key = ${draw('aws', 40, `${base62}/+`)}`,
  ...Object.fromEntries(['ghp', 'gho', 'ghu', 'ghs', 'ghr'].map(kind => [`GitHub のトークン（${kind}）`, `${kind}_${draw(kind, 36)}`])),
  'GitHub の権限を絞ったトークン': `github_pat_${draw('pat1', 22)}_${draw('pat2', 59)}`,
  'GitLab のトークン': `glpat-${draw('glpat', 20)}`,
  'Slack のトークン': `xoxb-${draw('slack1', 12, digits)}-${draw('slack2', 13, digits)}-${draw('slack3', 24)}`,
  'Slack の受信 Webhook': `https://hooks.slack.com/services/T${draw('hook1', 10, upper + digits)}/B${draw('hook2', 10, upper + digits)}/${draw('hook3', 24)}`,
  'Google の API キー': `AIza${draw('google', 35, `${base62}_-`)}`,
  'Stripe の本番の鍵': `sk_live_${draw('stripe1', 24)}`,
  'Stripe の制限付きの鍵（本番）': `rk_live_${draw('stripe2', 24)}`,
  'Stripe の制限付きの鍵（試験用）': `rk_test_${draw('stripe3', 24)}`,
  'Anthropic の API キー': `sk-ant-api03-${draw('anthropic', 93, `${base62}_-`)}AA`,
  'OpenAI の API キー（旧）': `sk-${draw('openai1', 48)}`,
  'OpenAI の API キー（プロジェクト）': `sk-proj-${draw('openai2', 48)}`,
  'OpenAI の API キー（サービスアカウント）': `sk-svcacct-${draw('openai3', 48)}`,
  'npm のトークン': `npm_${draw('npm', 36)}`,
  '署名つきトークン（JWT）': `${encoded({ alg: 'HS256', typ: 'JWT' })}.${encoded({ sub: draw('sub', 10, digits), iat: 1790000000 })}.${draw('jwt', 43, `${base62}_-`)}`,
  ...Object.fromEntries(['', 'RSA ', 'EC ', 'DSA ', 'OPENSSH ', 'ENCRYPTED '].map(kind => [`秘密鍵（PEM の ${kind || '種類の無い'}形）`, pem(`${kind}PRIVATE KEY`)])),
  'PGP の秘密鍵': block('PGP PRIVATE KEY BLOCK').join('\n'),
  '1 行の JSON に入れた秘密鍵': `"private_key": ${JSON.stringify(`${pem('PRIVATE KEY')}\n`)}`,
  'Azure Storage の接続文字列': `DefaultEndpointsProtocol=https;AccountName=${draw('account', 10, lower)};AccountKey=${draw('azure', 86, `${base62}/+`)}==;EndpointSuffix=core.windows.net`,
  'Azure の共有アクセス署名': `https://${draw('account', 10, lower)}.blob.core.windows.net/c/b?sv=2024-11-04&sr=b&sp=r&se=2027-01-01&sig=${draw('sas', 43)}%3D`,
  // 秘密値を置く場所の形
  '認証のヘッダー（Bearer）': `Authorization: Bearer ${draw('bearer', 40)}`,
  '認証のヘッダー（Basic）': `Authorization: Basic ${Buffer.from(`service:${draw('basic', 20)}`).toString('base64')}`,
  '認証のヘッダー（Basic。鍵を利用者名に置き、パスワードが空）': `Authorization: Basic ${Buffer.from(`${draw('basic2', 32)}:`).toString('base64')}`,
  '認証のヘッダー（Basic。日本語のパスワード）': `Authorization: Basic ${Buffer.from('service:ひみつの合言葉').toString('base64')}`,
  '認証のヘッダー（独自の名前）': `"X-API-Key": "${draw('header', 32)}"`,
  '環境値（JSON の _TOKEN）': `"SERVICE_TOKEN": "${draw('env1', 32)}"`,
  '環境値（JSON の _API_KEY）': `"SERVICE_API_KEY": "${draw('env2', 32)}"`,
  '環境値（.env の行）': `SERVICE_TOKEN=${draw('env3', 32)}`,
  '環境値（引用符のある export）': `export SERVICE_TOKEN="${draw('env4', 32)}"`,
  'パスワード（JSON）': `"password": "${draw('pass1', 20)}"`,
  'パスワード（引用符の無い YAML）': `password: ${draw('pass2', 20)}`,
  'パスワード（$ や % などの記号を含む）': `"password": "${draw('pass3', 6)}$${draw('pass4', 5)}%${draw('pass5', 4)}(${draw('pass6', 3)}"`,
  'URL のパスワード': `postgres://app:${draw('url1', 20)}@db.${host}:5432/main`,
  'URL のパスワード（記号を % で表したもの）': `postgres://app:${draw('url2', 8)}%24${draw('url3', 10)}@db.${host}:5432/main`,
  'URL のパスワード（利用者名が無い）': `redis://:${draw('url4', 24)}@cache.${host}:6379/0`,
  'URL の問い合わせ文字列の鍵（api_key）': `https://api.${host}/v1/items?api_key=${draw('query1', 32)}`,
  'URL の問い合わせ文字列の鍵（access_token）': `https://api.${host}/v1/items?page=1&access_token=${draw('query2', 32)}`
}

// 伏せ字、置き換える箇所の表記、予約されたホスト名、秘密値ではない文字列。
const harmless = {
  '同じ文字の繰り返し': [`AKIA${'X'.repeat(16)}`, `ghp_${'x'.repeat(36)}`, `"password": "${'*'.repeat(12)}"`, `Authorization: Bearer ${'x'.repeat(32)}`],
  '... で省いた値': [`ghp_${draw('cut1', 4)}...${draw('cut2', 4)}`, `"api_key": "${draw('cut3', 6)}...${draw('cut4', 6)}"`, 'sk-ant-...'],
  '<…> の表記': ['Authorization: Bearer <token>', '"password": "<パスワード>"', `postgres://<user>:<password>@db.${host}/main`],
  '${…} の表記': ['"password": "${SERVICE_PASSWORD}"', 'Authorization: Bearer ${SERVICE_TOKEN}', `postgres://app:\${DB_PASSWORD}@db.${host}/main`],
  '予約されたホスト名': ['example.com', 'api.example.org', 'db.invalid'].map(name => `https://app:${draw('reserved', 20)}@${name}/`),
  // 8.2 節: 台帳は、tree SHA とダイジェストを必ず持つ。
  '要約値': [`"tree": "${draw('tree', 40, '0123456789abcdef')}"`, `"digest": "${draw('digest', 64, '0123456789abcdef')}"`],
  '名前と、ふつうの語': ['パスワードは、利用者が入力する。password は保存しない。', 'token の有効期限は 3600 秒。', 'API_KEY を環境変数で渡す。', '"password": "required"', 'secret: "credentials-manager"'],
  '認証の種類の名前に続くパスと、トークンの頭と同じ名前': ['Basic sources/example/core/skills/v2/SKILL.md', 'Bearer docs/v2/api/Reference1/index2.md', 'npm_config_registry_override_for_tests_only=1', 'pypi-publish-action-with-attestations-v2']
}

// --- 操作 ----------------------------------------------------------------------------------------------------

const built = t => cloned(t, 'built', builtRepository)
const validate = (root, ...extra) => cli(root, ['validate', '--name', 'example', ...extra])
const append = (path, change = value => value) => (root, value) => editText(root, path, text => `${text}\n${change(value)}\n`)
// 同じ検体を 1 回だけ検査し、種類ごとの試験で結果を分けて見る。
const once = run => { let result; return () => (result ??= run()) }
const found = (result, path, code = 'SECRET_VALUE') => result.items.filter(item => item.code === code && item.where.includes(path))

function assertFound(result, path, code = 'SECRET_VALUE') {
  assert.equal(result.code, 1, explain(result))
  assert.ok(found(result, path, code).some(item => item.severity === 'error'), `${path} が、${code} で不合格にならない`)
}

function addRemote(root, id, server) {
  editJson(root, `${core()}/mcp.json`, data => { data.mcpServers[id] = { type: 'streamable-http', ...server } })
  editJson(root, targetsFile(), data => {
    data.mcpServers.push(id)
    for (const entry of Object.values(data.targets)) entry.required.push(`mcp:${id}`)
  })
}

// --- 公開前は、全体を見る --------------------------------------------------------------------------------------

describe('V100-13(a) 公開前の検査（validate）は、正本の全体を見る', { concurrency: 6 }, () => {
  const form = i => `${core()}/references/forms/form-${String(i).padStart(2, '0')}.md`
  const scanned = once(async () => {
    const root = await built(null)
    Object.values(secrets).forEach((text, i) => write(root, form(i), `# 資料\n\n${text}\n`))
    return validate(root)
  })
  for (const [i, title] of Object.keys(secrets).entries()) {
    test(`V100-13(a) ${title}を含む正本を、合格にしない`, async () => {
      const result = await scanned()
      assertFound(result, form(i))
      assert.ok(found(result, form(i)).some(item => /(^|\D)3(\D|$)/.test(item.detail)), '3 行目にあることを示す')
    })
  }

  // 前からある値でも、公開前は不合格にする。全ての置き場に入れてから、比較の基準にも同じ内容を入れる。
  const inMcp = change => (root, value) => editJson(root, `${core()}/mcp.json`, data => change(data.mcpServers['local-inspector'], value))
  const places = {
    'README': [`${core()}/README.md`],
    'Skill の本文': [`${core()}/skills/inspect/SKILL.md`],
    'Skill の資料': [`${core()}/skills/inspect/references/checks.md`],
    '配布物に入らない評価例': [`${core()}/skills/inspect/evals/case-01_missing_manifest.md`],
    '雛形': [`${core()}/skills/inspect/assets/report-template.md`],
    'スクリプト': [`${core()}/scripts/lib/checks.mjs`, value => `// ${value}`],
    '役割定義の本文': [`${core()}/agents/inspector.md`],
    'MCP の設定': [`${core()}/mcp.json`, inMcp((server, value) => { server.env.INSPECTOR_KEY = value })],
    '配布先を決める宣言': [targetsFile(), (root, value) => editJson(root, targetsFile(), data => { data.targets.portable.unsupported['hook:edit-advice'] += `（${value}）` })],
    'アダプターの README': [`${adapter('codex')}/readme.md`],
    'アダプターの補足': [`${adapter('portable')}/host.md`],
    'アダプターのコマンド': [`${adapter('claude-code')}/commands/check.md`],
    'アダプターのフックの入口': [`${adapter('copilot')}/run.mjs`, value => `// ${value}`],
    '台帳': [ledgerFile(), (root, value) => editJson(root, ledgerFile(), data => { data.events.at(-1).reason += `（${value}）` })],
    '取り込みの記録': ['docs/imports/example.json', (root, value) => write(root, 'docs/imports/example.json', { formatVersion: 1, note: value })],
    // 全ての配布物に写る。
    '共有の正本': ['sources/_shared/launch/launch.sh', value => `# ${value}`]
  }
  const everywhere = once(async () => {
    const root = await built(null)
    for (const [title, [path, change]] of Object.entries(places)) (change?.length === 2 ? change : append(path, change))(root, github(title))
    commit(root, '前からある値')
    git(root, 'branch', '-f', 'main', 'HEAD')
    return validate(root)
  })
  for (const [title, [path]] of Object.entries(places)) {
    test(`V100-13(a) ${title}に前からある秘密値を、公開前の検査で合格にしない`, async () => {
      assertFound(await everywhere(), path.replace(/^sources\/_shared\//, '_shared/'))
    })
  }

  test('V100-13(a) 秘密値を含む正本から、build --apply でも何も書かない', async t => {
    for (const path of [`${core()}/README.md`, `${adapter('codex')}/readme.md`]) {
      const root = await built(t)
      append(path)(root, github(path))
      const before = snapshot(root)
      assertFound(await cli(root, ['build', '--name', 'example', '--apply']), path)
      assertUnchanged(before, snapshot(root), `${path} の秘密値があるのに書いた`)
    }
  })
})

// --- PR では、差分を見る --------------------------------------------------------------------------------------

describe('V100-13(a) 全体検査（check）は、リポジトリの全ての場所の差分を見る', { concurrency: 6 }, () => {
  const changes = {
    'コミットした資料': 'docs/notes/committed.md',
    'コミットした試験': 'tests/sample/committed.test.mjs',
    '索引に入れただけのファイル': 'docs/notes/staged.md',
    '追跡しているファイルの、コミットしていない変更': 'README.md',
    '追跡していないスクリプト': 'tools/setup.sh',
    'CI の設定': '.github/workflows/extra.yml',
    '旧構成の置き場': 'plugins/notes.md',
    '日本語と空白を含む名前': 'docs/メモ 1.md',
    '拡張子の無いファイル': 'tools/Makefile'
  }
  const changed = once(async () => {
    const root = await built(null)
    const put = title => write(root, changes[title], `# 変更\n\n${github(title)}\n`)
    for (const title of ['コミットした資料', 'コミットした試験']) put(title)
    commit(root, '秘密値を含む変更')
    put('索引に入れただけのファイル')
    git(root, 'add', '-A')
    append('README.md')(root, github('README.md'))
    for (const title of ['追跡していないスクリプト', 'CI の設定', '旧構成の置き場', '日本語と空白を含む名前', '拡張子の無いファイル']) put(title)
    return check(root)
  })
  for (const [title, path] of Object.entries(changes)) {
    test(`V100-13(a) ${title}に入った秘密値を、合格にしない`, async () => assertFound(await changed(), path))
  }

  test('V100-13(a) 秘密値を足しただけの差分は、それだけを理由に不合格になる', async t => {
    const root = await built(t)
    assertPassed(await check(root), '足す前')
    write(root, 'docs/notes/new.md', github('only'))
    const result = await check(root)
    assertFound(result, 'docs/notes/new.md')
    assert.deepEqual([...new Set(result.errors.map(item => item.code))], ['SECRET_VALUE'])
  })

  test('V100-13(a) 基準の同じファイルに前からある値は数えず、足した値と、別のファイルへ写した値を不合格にする', async t => {
    const root = await built(t)
    const [file, copy, old] = ['docs/notes/old.md', 'docs/notes/copy.md', github('old')]
    const put = (path, ...lines) => write(root, path, `# 資料\n\n${lines.join('\n\n')}\n`)
    put(file, '前の文。', old)
    commit(root, '前からある値')
    git(root, 'branch', '-f', 'main', 'HEAD')

    put(file, '足した文。', '前の文。', '値の行が下がる。', old)
    assertPassed(await check(root), '前からある値の行が動いただけ')
    put(file, '前の文。')
    assertPassed(await check(root), '前からある値を消した')
    put(file, '前の文。', old, github('added'))
    assertFound(await check(root), file)
    put(file, '前の文。', old)
    put(copy, old)
    assertFound(await check(root), copy)
  })

  test('V100-13(a) 前からある秘密鍵を、先頭の行が同じ別の鍵に差し替えた変更を、合格にしない', async t => {
    const root = await built(t)
    // OpenSSH の ed25519 の秘密鍵は、形式と種類だけが入る先頭の行が、どの鍵でも同じになる。
    const lines = block('OPENSSH PRIVATE KEY')
    const key = seed => [lines[0], draw('same line', 70), draw(`${seed}1`, 70), draw(`${seed}2`, 70), lines.at(-1)].join('\n')
    write(root, 'docs/notes/key.md', `${key('old')}\n`)
    commit(root, '前からある鍵')
    git(root, 'branch', '-f', 'main', 'HEAD')
    write(root, 'docs/notes/key.md', `${key('new')}\n`)
    assertFound(await check(root), 'docs/notes/key.md')
  })

  test('V100-13(a) 比較の基準を取れなければ、合格にせず、未検査にする（8.1 節）', async t => {
    const root = await built(t)
    write(root, 'docs/notes/new.md', github('no base'))
    git(root, 'branch', '-D', 'main')
    assert.equal((await check(root)).code, 2)
  })

  test('V100-13(a) Git の管理外の作業フォルダは、公開されないので見ない', async t => {
    const root = await built(t)
    write(root, '.agent/.local/work/20261226_01_試験/progress.md', github('ignored'))
    assertPassed(await check(root))
  })

  // 読み飛ばして合格にすると、記録した画面の出力などに入った値を見落とす。見つけるか、未検査にする。
  const awkward = {
    'UTF-16 のファイル': ['tests/baseline/example/screen.txt', Buffer.from(`\ufeff# 画面\r\n\r\n${github('utf16')}\r\n`, 'utf16le')],
    'Shift_JIS のファイル': ['docs/notes/sjis.txt', Buffer.concat([Buffer.from([0x8e, 0x91, 0x97, 0xbf, 0x0a]), Buffer.from(`${github('sjis')}\n`)])],
    '大きなファイル': ['tests/baseline/example/large.log', Buffer.concat([Buffer.alloc(9 << 20, 'log line\n'), Buffer.from(`\n${github('large')}\n`)])]
  }
  const unread = once(async () => {
    const root = await built(null)
    for (const [path, data] of Object.values(awkward)) write(root, path, data)
    return check(root)
  })
  for (const [title, [path]] of Object.entries(awkward)) {
    test(`V100-13(a) ${title}に入った秘密値を、読み飛ばして合格にしない`, async () => {
      const result = await unread()
      assert.ok(result.items.some(item => item.where.includes(path) && ['error', 'skipped'].includes(item.severity)), `${path} について、何も示していない`)
    })
  }

  test('V100-13(a) 伏せ字・置き換える箇所の表記・予約されたホスト名と、秘密値ではない文字列は数えない', async t => {
    const root = await built(t)
    Object.values(harmless).forEach((lines, i) => write(root, `docs/notes/harmless-${i}.md`, `# 資料\n\n${lines.join('\n\n')}\n`))
    const result = await check(root)
    const names = Object.keys(harmless)
    assert.deepEqual(result.items.filter(item => item.code === 'SECRET_VALUE').map(item => `${names[/harmless-(\d+)/.exec(item.where)?.[1]]}: ${item.detail}`), [])
    assertPassed(result)
  })
})

// --- 値を出さない、証跡に残さない --------------------------------------------------------------------------------

describe('V100-13(a) 見つけた秘密値を、画面・JSON・台帳に出さない', { concurrency: 6 }, () => {
  // ほかの指摘の文に、値が写り得る場所。
  const link = target => append(`${core()}/README.md`, value => `[資料](${target}?key=${value})`)
  const echoes = {
    '資料の文': append(`${core()}/README.md`),
    'MCP の接続先の URL': (root, value) => addRemote(root, 'in-url', { url: `https://mcp.${host}/mcp?key=${value}` }),
    'MCP の接続先の利用者情報': (root, value) => addRemote(root, 'in-user', { url: `https://app:${value}@mcp.${host}/mcp` }),
    'MCP のヘッダー': (root, value) => addRemote(root, 'in-header', { url: `https://mcp.${host}/mcp`, headers: { Authorization: `Bearer ${value}` } }),
    'SKILL.md の frontmatter': (root, value) => editText(root, `${core()}/skills/inspect/SKILL.md`, text => text.replace('compatibility:', `token: ${value}\ncompatibility:`)),
    '配布物の外を指すリンク': link('file:///work/notes'),
    '切れた相対リンク': link('references/none.md'),
    '台帳の理由': (root, value) => editJson(root, ledgerFile(), data => { data.events.at(-1).reason += value })
  }
  // 一部だけを見せることもしない。
  const shows = ({ stdout, stderr }, value) => [value.slice(4, 16), value.slice(-12)].some(part => `${stdout}${stderr}`.includes(part))
  const checkScreen = root => launch(process.execPath, [join(native, 'check.mjs'), '--verbose', '--root', root])
  const outputs = {
    'validate の画面': root => launch(process.execPath, [scaffold, 'validate', '--name', 'example', '--verbose', '--root', root]),
    'validate の JSON': root => validate(root),
    'build の画面': root => launch(process.execPath, [scaffold, 'build', '--name', 'example', '--apply', '--root', root]),
    'check の画面': checkScreen,
    'check の JSON': root => check(root)
  }
  const printed = once(async () => {
    const root = await built(null)
    for (const [place, change] of Object.entries(echoes)) change(root, github(place))
    const results = {}
    for (const [title, run] of Object.entries(outputs)) results[title] = await run(root)
    return results
  })
  for (const place of Object.keys(echoes)) {
    test(`V100-13(a) ${place}にある秘密値を、どの出力にも写さない`, async () => {
      const results = await printed()
      for (const [title, { code }] of Object.entries(results)) assert.equal(code, 1, `${title}: 不合格を期待`)
      assert.deepEqual(Object.keys(results).filter(title => shows(results[title], github(place))), [])
    })
  }

  test('V100-13(a) 旧構成のプラグインのリンクにある秘密値を、どの出力にも写さない', async t => {
    const root = await cloned(t, 'legacy', legacyRepository)
    const value = github('legacy')
    append(`${legacyRoot('mini')}/skills/mini/SKILL.md`, text => `[資料](file:///work/notes?key=${text})`)(root, value)
    const results = { '画面': await checkScreen(root), 'JSON': await check(root) }
    assertFound(results.JSON, legacyRoot('mini'))
    assert.deepEqual(Object.keys(results).filter(title => shows(results[title], value)), [])
  })

  for (const [title, name, value] of [['形の決まった', 'key', github('pending')], ['名前で分かる', 'access_token', draw('pending', 32)]]) {
    test(`V100-13(a) MCP の接続先の URL にある、${title}秘密値を、承認待ちとして台帳に書かない`, async t => {
      const root = await built(t)
      addRemote(root, 'remote', { url: `https://mcp.${host}/mcp?${name}=${value}` })
      const result = await cli(root, ['record', '--name', 'example', '--type', 'pending', '--from-validate', '--reason', '試験', '--at', '2026-12-26', '--apply'])
      assert.ok(!readText(root, ledgerFile()).includes(value), '台帳に秘密値が残った')
      assert.ok(!shows(result, value), '出力に秘密値が出た')
    })
  }
})

// --- 証跡の個人の値 --------------------------------------------------------------------------------------------

describe('V100-13(a) 証跡に、個人の値を残さない', { concurrency: 6 }, () => {
  const person = draw('person', 9, lower)
  const personal = {
    'Windows のホームのパス': `C:\\Users\\${person}\\work`,
    'Windows のホームのパス（/ 区切り）': `C:/Users/${person}/work`,
    'Windows のホームのパス（JSON の中）': JSON.stringify({ cwd: `C:\\Users\\${person}\\work` }),
    'Windows のホームのパス（名前と姓の間がピリオド）': `C:\\Users\\${person}.${draw('family', 6, lower)}\\work`,
    'Windows のホームのパス（全て小文字）': `c:\\users\\${person}\\work`,
    'Windows のホームのパス（日本語の利用者名）': `C:\\Users\\${'試験'}太郎\\work`,
    'Git Bash から見たホームのパス': `/c/Users/${person}/work`,
    'WSL から見た Windows のホームのパス': `/mnt/c/Users/${person}/work`,
    'Linux のホームのパス': `/home/${person}/work`,
    'macOS のホームのパス': `/Users/${person}/work`,
    'URL の形のホームのパス': `file:///C:/Users/${person}/work`,
    'メールアドレス': `${person}@${draw('mail', 12, lower)}.co.jp`
  }
  const file = (folder, i) => `${folder}/personal-${String(i).padStart(2, '0')}.txt`
  const [evidence, elsewhere] = ['tests/baseline/example', 'docs/notes']
  const scanned = once(async () => {
    const root = await built(null)
    Object.values(personal).forEach((text, i) => { for (const folder of [evidence, elsewhere]) write(root, file(folder, i), `記録\n${text}\n`) })
    return check(root)
  })
  for (const [i, title] of Object.keys(personal).entries()) {
    test(`V100-13(a) ${title}が基準の記録に残っていれば、合格にしない`, async () => assertFound(await scanned(), file(evidence, i), 'PERSONAL_DATA'))
  }

  // 証跡ごとに、違う名前を入れる。
  const names = title => [`C:\\Users\\${draw(title, 9, lower)}\\work`, `${draw(`${title} mail`, 9, lower)}@${draw('mail', 12, lower)}.co.jp`]
  const records = {
    '台帳': [ledgerFile(), (root, value) => editJson(root, ledgerFile(), data => { data.events.at(-1).reason += `（${value}）` })],
    '取り込みの記録': ['docs/imports/example.json', (root, value) => write(root, 'docs/imports/example.json', { formatVersion: 1, note: value })],
    '対応表': ['docs/maps/other.json', (root, value) => write(root, 'docs/maps/other.json', { formatVersion: 1, note: value })]
  }
  const recorded = once(async () => {
    const root = await built(null)
    for (const [title, [, change]] of Object.entries(records)) change(root, names(title).join(' と '))
    return { check: await check(root), validate: await validate(root) }
  })
  for (const [title, [path]] of Object.entries(records)) {
    test(`V100-13(a) ${title}に残った、ホームのパスとメールアドレスを、合格にせず、値も出さない`, async () => {
      const results = await recorded()
      // 対応表は、プラグインの検査ではなく、全体検査の差分で見る。
      for (const result of title === '対応表' ? [results.check] : Object.values(results)) {
        assertFound(result, path, 'PERSONAL_DATA')
        assert.ok(found(result, path, 'PERSONAL_DATA').length >= 2, 'パスとアドレスの両方を示す')
      }
      const text = Object.values(results).map(({ stdout, stderr }) => stdout + stderr).join('')
      assert.deepEqual([draw(title, 9, lower), draw(`${title} mail`, 9, lower)].filter(name => text.includes(name)), [], '個人の値が出力に出た')
    })
  }

  test('V100-13(a) 証跡のほかの場所の個人の値は、不合格にせず、人が確かめられるように知らせる', async t => {
    const root = await built(t)
    Object.values(personal).forEach((text, i) => write(root, file(elsewhere, i), `記録\n${text}\n`))
    const result = await check(root)
    assertPassed(result)
    assert.deepEqual(Object.keys(personal).filter((_, i) => !found(result, file(elsewhere, i), 'PERSONAL_LIKELY').length), [], '知らせていない種類')
  })

  test('V100-13(a) 置き換える箇所の表記と、予約されたホスト名のアドレスは、証跡にあっても数えない', async t => {
    const root = await built(t)
    const lines = ['C:\\Users\\<利用者>\\work', '/home/${USER}/work', 'C:/Users/<user>/work', '%USERPROFILE%\\work', '~/work', `${person}@example.com`, `${person}@mail.example.org`, `${person}@build.invalid`]
    lines.forEach((line, i) => write(root, file(evidence, i), `記録\n${line}\n`))
    const result = await check(root)
    assert.deepEqual(lines.filter((_, i) => found(result, file(evidence, i), 'PERSONAL_DATA').length), [])
    assertPassed(result)
  })
})
