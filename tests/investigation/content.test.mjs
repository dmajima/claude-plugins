// Decoding, line ranges, masking and searching. Secret samples are assembled at run time.
import assert from 'node:assert/strict'
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { test } from 'node:test'
import { commentsIn, partsOf } from '../../plugins/investigation/references/scripts/ledger/comments.mjs'
import * as files from '../../plugins/investigation/references/scripts/ledger/files.mjs'
import { hasSecret, knownSecrets, mask, maskPatch, recall, recallPart } from '../../plugins/investigation/references/scripts/ledger/mask.mjs'
import { READING, scopeOf } from '../../plugins/investigation/references/scripts/ledger/outline.mjs'
import { compare, describe, place } from '../../plugins/investigation/references/scripts/ledger/place.mjs'
import { mergeHits, sortHits } from '../../plugins/investigation/references/scripts/ledger/hits.mjs'
import { listFiles, prepare, runAll, search, toMatcher, unread } from '../../plugins/investigation/references/scripts/ledger/scan.mjs'
import { sandbox } from './helper.mjs'

// Shift_JIS and EUC-JP bytes, because Node.js can only decode them.
const table = (name, leads) => {
  const map = new Map(), decoder = new TextDecoder(name)
  for (const a of leads) for (let b = 0x40; b <= 0xfe; b++) { const c = decoder.decode(Uint8Array.of(a, b)); if (c.length === 1 && c !== '\ufffd' && !map.has(c)) map.set(c, [a, b]) }
  return text => Buffer.from([...text].flatMap(c => c.charCodeAt(0) < 0x80 ? [c.charCodeAt(0)] : map.get(c)))
}
const range = (a, b) => Array.from({ length: b - a + 1 }, (_, i) => a + i)
const sjis = table('shift_jis', [...range(0x81, 0x9f), ...range(0xe0, 0xfc)]), euc = table('euc-jp', range(0xa1, 0xfe))
const words = ['送料無料', '会員', '注文', '日本', '円', '税込', '在庫数', 'ポイント付与', '設定', 'カート']

test('Japanese encodings are told apart, even for very short text', () => {
  const read = bytes => { const { text, encoding } = files.decode(bytes); return { text, encoding } }
  for (const word of words) {
    assert.deepEqual(files.decode(Buffer.from(word)), { text: word, encoding: 'utf-8' })
    assert.deepEqual(read(sjis(word)), { text: word, encoding: 'shift_jis' })
    assert.deepEqual(read(euc(word)), { text: word, encoding: 'euc-jp' })
  }
  // A few half-width letters also spell rare kanji. Both readings are kept, so a search can look at both.
  const kana = Buffer.from([0xcc, 0xd8, 0xba, 0xd0])
  assert.deepEqual([files.decode(kana).encoding, files.decode(kana).other, files.decode(euc('会員です')).other, files.decode(sjis('送料')).other], ['euc-jp', 'ﾌﾘｺﾐ', undefined, undefined])
  assert.equal(files.decode(Buffer.from('\ufeff送料')).text, '送料')
  assert.equal(files.decode(Buffer.concat([Buffer.from([0xff, 0xfe]), Buffer.from('送料', 'utf16le')])).text, '送料')
  assert.equal(files.decode(Buffer.concat([Buffer.from([0xfe, 0xff]), Buffer.from('送料', 'utf16le').swap16()])).text, '送料')
  assert.deepEqual(files.decode(Buffer.from('\x1b$BAwNA\x1b(B', 'latin1')), { text: '送料', encoding: 'iso-2022-jp' })
  assert.equal(files.decode(Buffer.from([1, 0, 2])), null)
  assert.equal(files.decode(euc('会員'), 'euc-jp').text, '会員')
  // A named encoding is used even when a byte is broken, and the result says so.
  assert.deepEqual(files.decode(Buffer.from([0x61, 0xff, 0x62]), 'utf-8'), { text: 'a\ufffdb', encoding: 'utf-8', lossy: true })
  assert.equal(files.decode(Buffer.from([0x61, 0xff, 0x62])), null)
  // A log that was cut inside its first or last character is not taken for another encoding.
  const whole = Buffer.from('会員の送料は無料です')
  for (const part of [whole.subarray(1), whole.subarray(2), whole.subarray(0, -1), whole.subarray(0, -2), whole.subarray(1, -1)]) assert.deepEqual([files.decode(part).encoding, files.decode(part).lossy], ['utf-8', true])
  // One bad byte in the middle does not turn a file into Shift_JIS, where a search would find nothing.
  const damaged = Buffer.from('会員ランクの割引'); damaged[7] = 0xff
  assert.deepEqual([files.decode(damaged).encoding, files.decode(damaged).lossy, files.decode(damaged).text.endsWith('ンクの割引')], ['utf-8', true, true])
  assert.throws(() => files.decode(Buffer.from('a'), 'no-such-name'), /unknown encoding/)
})

test('line ranges reject zero, reversed and malformed values', () => {
  assert.deepEqual([files.parseRange(3), files.parseRange('3'), files.parseRange('3-5')], [[3, 3], [3, 3], [3, 5]])
  for (const bad of ['0', '5-3', '-1', '1-', 'a', '1.5', '', null, '1 - 2']) assert.throws(() => files.parseRange(bad), /lines must/, String(bad))
  assert.deepEqual(files.toLines('a\r\nb\n'), ['a', 'b'])
  assert.deepEqual(files.toLines(''), [])
  const log = Buffer.from(Array.from({ length: 1000 }, (_, i) => 'line ' + (i + 1)).join('\n') + '\n')
  const slice = files.sliceLines(log, 500, 502, 10)
  assert.equal(slice.first, 490)
  assert.deepEqual(files.toLines(slice.bytes.toString()).slice(10, 13), ['line 500', 'line 501', 'line 502'])
  assert.equal(files.sliceLines(log, 1, 1, 0).bytes.toString(), 'line 1\n')
  assert.throws(() => files.sliceLines(log, 5000, 5000, 10), /past the end/)
})

test('paths cannot leave the root or hide a control character', () => {
  assert.equal(files.cleanPath('./src\\a.cs'), 'src/a.cs')
  for (const bad of ['../a', 'a/../b', '/etc/passwd', 'C:/a', 'c:a', '~/a', 'a//b', 'src\bin', '', '.', 'a:b', 'a\0b']) assert.throws(() => files.cleanPath(bad), undefined, JSON.stringify(bad))
})

test('documents and comments are not treated as behaviour', () => {
  for (const [path, lines, expected] of [
    ['a.cs', ['// limit is 5000', '', '  // yes'], 'comment'], ['a.cs', ['// limit', 'var x = 1;'], 'code'], ['a.py', ['# note'], 'comment'], ['a.sh', ['#!/bin/bash'], 'code'],
    ['a.css', ['#main { color: red }'], 'code'], ['a.css', ['* { margin: 0 }'], 'code'], ['a.css', ['/* note */'], 'comment'], ['a.php', ['# note'], 'code'], ['a.sql', ['-- note'], 'comment'], ['a.vb', ["' note"], 'comment'], ['a.html', ['<!-- note -->'], 'comment'], ['a.html', ['<p>x</p>'], 'code'],
    ['docs/spec.md', ['x'], 'document'], ['README', ['x'], 'document'], ['a.ini', ['; note'], 'comment'], ['web.config', ['<!-- <add key="a" /> -->'], 'comment'], ['a.unknown', ['// x'], 'code']    , ['requirements.txt', ['flask==1.0'], 'code'], ['src/CMakeLists.txt', ['add_library(a)'], 'code'], ['requirements-dev.txt', ['pytest'], 'code'], ['notes.txt', ['x'], 'document']
  ]) assert.equal(files.natureOf(path, lines), expected, path + ' ' + lines[0])
  // A page or a table in a folder of documents says what was meant. A program there runs, and so does a page of the application.
  for (const [path, expected] of [['docs/manual.html', 'document'], ['docs/openapi.yaml', 'document'], ['設計書/項目.csv', 'document'], ['shop/docs/flow.svg', 'document'], ['docs/spec.tex', 'document'], ['flow.puml', 'document'], ['docs/conf.py', 'code'], ['src/docs/index.html', 'code'], ['app/docs/page.html', 'code'], ['index.html', 'code'], ['openapi.yaml', 'code']]) assert.equal(files.natureOf(path, ['x = 1']), expected, path)
  // Nothing loads an example or a leftover copy. A name alone does not make one.
  for (const [path, expected] of [['.env.example', 'document'], ['web.config.bak', 'document'], ['config.sample.php', 'document'], ['calc_old.py', 'code'], ['phpunit.xml.dist', 'code']]) assert.equal(files.natureOf(path, ['x = 1']), expected, path)
  // A line inside a longer comment looks like code when it is quoted alone.
  const xml = ['<a>', '<!-- was:', '<add key="FreeLimit" value="1" />', '-->', '<add key="FreeLimit" value="2" />', '</a>'], js = ['/*', 'limit = 1', ' */ run()', 'glob("src/*")', 'limit = 2']
  assert.deepEqual([files.natureOf('web.config', xml, 3, 3), files.natureOf('web.config', xml, 5, 5), files.natureOf('web.config', xml, 3, 5)], ['comment', 'code', 'code'])
  assert.deepEqual([files.natureOf('a.js', js, 2, 2), files.natureOf('a.js', js, 3, 3), files.natureOf('a.js', js, 5, 5)], ['comment', 'code', 'code'])
})

test('comments of several lines are known in every kind of file', () => {
  for (const [path, lines, silent] of [
    ['a.vue', ['<script>', '/*', 'const x = 1', '*/', '// note', 'run()', '</script>', '<!-- <b/>', '<i/> -->', '<u/>'], [1, 2, 3, 4, 7, 8]],
    ['a.tsx', ['return <div>', '{/* <Fee />', '<Old /> */}', '<New /> {/* inline */}', '{/* one */}', '</div>'], [1, 2, 4]],
    ['a.cs', ['Run(); /*', 'Old();', '*/ Next();', 'var p = "src/*";', 'Live(); // x /*', 'Live2();', '#if false', 'Dead();', '#else', 'Live3();', '#endif', '/* a */ Code();', '/* a */ // b'], [1, 6, 7, 8, 12]],
    // In Python the same marks hold an explanation or a text that is used.
    ['a.py', ['"""Module text."""', 'Q = """', 'SELECT 1', '"""', 'def f():', '    """Free above 5000."""', '    run(', '        """', '        SELECT 2', '        """', '    )', "    '''", '    old()', "    '''", '    return 1', 'x = r"""a""" + b', '# note'], [0, 5, 11, 12, 13, 16]],
    ['a.liquid', ['{% comment %}', '{{ old }}', '{% endcomment %}', '{{ live }}', '{%- comment -%} x {%- endcomment -%}'], [0, 1, 2, 4]], ['a.html', ["<p>Don't</p> <!-- x", '<b/>', '-->', '<i/>'], [1, 2]],
    ['a.ps1', ['<#', 'Old', '#>', 'Live'], [0, 1, 2]], ['a.rb', ['=begin', 'old', '=end', 'live', '# x'], [0, 1, 2, 4]], ['a.sql', ['SELECT 1 /* a', 'old', '*/', '-- x'], [1, 2, 3]], ['a.php', ['<?php', '# x', '#[Attr]', '/* a', 'b */', 'c(); ?>', '# text', '<!-- <?php d(); ?>', 'old', '--> <b/>', '<!-- <i/> -->', '<?php // y ?>', '// <?= e() ?>'], [1, 3, 4, 8, 10]],
    ['a.js', ["glob('src/ /*')", 'live()', 'const u = "http://x"', '/** doc */', 'a() /* b */', "it's /* open", 'live()'], [3]]
  ]) assert.deepEqual([...commentsIn(path, lines)], silent, path)
})

test('every kind of file has its own marks, and none of them counts inside a string', () => {
  // Endings, marks for the rest of a line, marks around a block, quotation marks.
  for (const [endings, line, block, quotes] of [
    ['c cpp h m proto cs java kt swift gradle scala dart go js ts jsx scss less', '//', '/* */', '"\''], ['rs', '//', '/* */', '"'], ['css', '', '/* */', '"\''], ['json json5', '//', '/* */', '"'], ['tf hcl', '// #', '/* */', '"'], ['sql psql', '--', '/* */', '"\''], ['lua', '--', '--[[ ]]', '"\''], ['hs elm', '--', '{- -}', '"'],
    ['py rb pl sh yml toml r ex mk', '#', '', '"\''], ['ps1', '#', '<# #>', '"\''], ['vb bas', "' rem", '', '"'], ['lisp clj', ';', '#| |#', '"'], ['fs ml', '//', '(* *)', '"'], ['tex erl', '%', '', ''], ['pug haml slim', '//- -# /', '', ''], ['ini cfg', '# ;', '', ''], ['properties', '# !', '', ''], ['bat cmd', 'rem ::', '', '']
  ]) for (const ending of endings.split(' ')) {
    const seen = (lines, silent) => assert.deepEqual([...commentsIn('a.' + ending, lines)], silent, ending + JSON.stringify(lines))
    for (const mark of line.split(' ').filter(Boolean)) {
      seen([`${mark} yes`, `  ${mark} yes`, 'no'], [0, 1])
      for (const q of quotes) seen([`x = ${q}${mark} no${q}`, `${q}${mark} no${q}`, `${mark} yes`], [2])
    }
    if (!block) continue
    const [open, close] = block.split(' ')
    seen([`${open} yes`, 'yes', `yes ${close}`, 'no', `x ${open} no`, `yes ${close}`, 'no'], [0, 1, 2, 5])
    for (const q of quotes) seen([`x = ${q}${open}${q}`, 'no', `${open} yes ${close}`], [2])
  }
  // A page holds programs and styles, and each server language has marks of its own.
  for (const ending of 'html vue svelte xml php blade.php jsp aspx cshtml html.erb ejs liquid html.twig hbs html.tmpl'.split(' ')) assert.deepEqual([...commentsIn('a.' + ending, ['<!-- yes -->', '<script>', '/* yes */', 'no(" /*")', '</script>', '<style>', '/* yes', 'yes */', '</style>', 'no "/*"', "it's no", '<!-- yes', 'yes -->'])], [0, 2, 6, 7, 11, 12], ending)
  for (const [path, lines, silent] of [['a.php', ['<?php', '// yes', '# yes', '/* yes */', '"/*"', "'/*'", 'no', '?>'], [1, 2, 3]], ['a.html.erb', ['<%# yes %>', '<%', '# yes', "no('#')", '%>'], [0, 2]], ['a.ejs', ['<%# yes %>', '<%', '// yes', "no('//')", '%>'], [0, 2]], ['a.jsp', ['<%-- yes --%>', '<%', '// yes', 'no("//")', '%>'], [0, 2]], ['a.aspx', ['<%-- yes --%>', '<% no(); /*', '*/ // yes', '@"C:\\"', '// yes', '%>', '// yes', '<!-- <% no(); %> -->'], [0, 2, 4, 6]],
    ['a.blade.php', ['{{-- yes --}}', '@php', '// yes', '@endphp', '@php(1)', '// no', '<!-- <?php no(); ?> -->', '<?php', '# yes', '?>'], [0, 2, 8]], ['a.liquid', ['{% # yes %}', '{%- comment -%}', 'yes', '{%- endcomment -%}', '{{ no }}'], [0, 1, 2, 3]], ['a.hbs', ['{{!-- yes }} yes --}}', '{{! yes }}', '{{#no}}'], [0, 1]], ['a.html.tmpl', ['{{/* yes */}}', '{{- /* yes', 'yes */ -}}', '{{ .no }}'], [0, 1, 2]], ['a.conf.j2', ['{# yes #}', '# yes', '; yes', 'no'], [0, 1, 2]], ['a.j2', ['{# yes #}', '<!-- yes -->', '# no'], [0, 1]], ['c.erb', ['<!-- yes -->', '// no'], [0]], ['notes.x', ['# no'], []], ['c.x', ['// no'], []], ['a.dart', ["s = '''", '// no', "'''", 's = """', '// no', '"""', '// yes'], [6]], ['a.ps1', ["$x = @'", '# no', "'@", '# yes'], [3]]
  ]) assert.deepEqual([...commentsIn(path, lines)], silent, path)
})

test('a slash, a bracket and an escape in JavaScript, and a text in Python, are read as what they are', () => {
  for (const [path, lines, silent] of [
    ['a.js', ['a.replace(/"/g, b); /* x', 'yes */'], [1]], ['a.js', ['n = a / b; /* x', 'yes */'], [1]], ['a.js', ['n = f(a) / b[1] / 2; /* x', 'yes */'], [1]], ['a.js', ['return /"/.test(s) /* x', 'yes */'], [1]], ['a.js', ['const r =', '/"/ /* x', 'yes */'], [2]], ['a.js', ['x = [/[/"]/, 1] /* x', 'yes */'], [1]],
    ['a.js', ['t = `${ g({/* a */}) }`', '// yes'], [1]], ['a.js', ['t = `${ {/* c */ a: 1}.a + `//` }`', '// yes'], [1]], ['a.js', ['t = `a \\\\`', '// yes'], [1]], ['a.js', ['t = `a \\``', '// yes'], [1]], ['a.js', ['t = `${ a /* c */ + 1 }`', '// yes'], [1]], ['a.js', ['t = `${ {/* c */ a: 1}.a + `', '// no', '` }`', '// yes'], [3]], ['a.js', ['t = `${ { a: 1 }.a + `', '// no', '` }`', '// yes'], [3]], ['a.js', ['n = a', '/ b; /* x', 'yes */'], [2]], ['a.js', ['x = { class:', "'no' }"], []], ['a.js', ['class:', "'no'"], []], ['a.js', ['t = `${ { a: { b: 1 } }.a }', '// no', '`', '// yes'], [3]], ['a.js', ['/* a \\ */ x()', '// yes'], [1]], ['a.jsx', ['{/* a */} b', 'no', '{/* yes', '*/', '}', 'no'], [2, 3]],
    ['a.php', ['<?php // x ?><!-- y', 'yes -->', '<p>no</p>'], [1]], ['a.html', ['<script>// x</script><!-- y', 'yes -->'], [1]], ['a.php', ['<?php a(); ?><?php // x ?><!-- y', 'yes -->'], [1]], ['a.py', ['"""yes"""', '"""yes"""', 'x = (', '', '"""no"""', ')'], [0, 1]], ['a.c', ['#if 0', '#if X', 'yes', '#else', 'yes', '#endif', 'yes', '#else', 'no', '#endif'], [0, 1, 2, 3, 4, 5, 6, 7]],
    ['a.py', ['def f():', "    'yes'", 'def g():', "    'no' + x", 'x = [', "'no',", ']', 'def h(', '    a,', '):', "    'yes'", "'no'", 'return (', '    """no"""', ')', 'y = "a"', '"""yes"""', "z = ('a'", '"""no""")', '"""yes""" # yes', 'no() # no'], [1, 10, 16, 19]]
  ]) assert.deepEqual([...commentsIn(path, lines)], silent, path + JSON.stringify(lines))
})

test('what only looks like a comment is not taken for one, in any kind of file', () => {
  for (const [path, lines, silent] of [
    ['a.js', ['try { warm() } catch (e) {/* ignore */ }', 'pay()', 'const r = /[/*]"/g, s = a / b /* c', '*/', 'const t = `<p>${ list.map(x => `// ${x}`).join("/*") }', '// text', '</p>`', '}) // end', '// note', 'f(`${ {/* c */ a: 1} }`)', '/* x', '*/ g()'], [3, 8, 10]],
    ['a.jsx', ['<a>', '{ /* one */ }', '{/* two', 'three */ }', 'b {/* four */}', '</a>'], [1, 2, 3]],
    ['a.py', ["MARK = '\"\"\"'", 'def f():', "    'Short.'", '    run()', 's = (', '    """a"""', '    """b"""', ')', '#!x', 'x = "# no"', 'class A:', '    """Long', '    text."""', '    y = 1'], [2, 11, 12]],
    ['a.cs', ['var p = @"C:\\";', '// yes', 'var q = @"a ""b"" // no', '// no', '";', 'var e = @"";', '// yes', 'var j = """', '/* no', '""";', '/* yes */', '#if 0', '#if X', 'dead', '#endif', 'dead', '#endif', 'live();', "var c = '\"'; // x", '// yes'], [1, 6, 10, 11, 12, 13, 14, 15, 16, 19]],
    ['a.go', ['x := `/*', '// no', '`', '// yes'], [3]], ['a.rs', ["fn f<'a>(x: &'a str) {}", '// yes'], [1]], ['a.kt', ['val s = """', '// no', '"""', '/** yes */'], [3]], ['a.scss', ['a { b: url(http://x) }', '// yes', '/* yes */'], [1, 2]],
    ['a.bat', ['@echo off', 'REM yes', '@rem yes', ':: yes', 'remove x', 'echo :: no'], [1, 2, 3]], ['a.json', ['{', '// yes', '"u": "http://x" // no', '/* yes */', '}'], [1, 3]], ['a.tf', ['/*', 'a = "x"', '*/', '# yes', 'b = "#"', '// yes'], [0, 1, 2, 3, 5]],
    ['a.php', ['<div>', '<!--', '<p>550</p>', '-->', '# no'], [1, 2, 3]], ['a.blade.php', ['{{--', 'x', '--}}', '@php', '// yes', '@endphp', '// no'], [0, 1, 2, 4]], ['a.jsp', ['<%--', 'x', '--%>', '<% // yes', '/* yes */ %>', '<!-- <%= live() %> -->', '<!-- x -->'], [0, 1, 2, 6]],
    ['a.html.erb', ['<%# yes %>', '<!-- yes -->', '<%= run # no', '%>', '# no'], [0, 1]], ['a.yml.erb', ['# yes', 'a: <%= b %>', 'c: "# no"'], [0]], ['a.html.j2', ['{# yes', 'yes #}', '{{ x }}', '<!-- yes -->'], [0, 1, 3]], ['a.hbs', ['{{!-- yes', 'yes --}}', '{{! yes }}', '{{x}}'], [0, 1, 2]], ['a.aspx', ['<%-- yes --%>', '<asp:X />', '<% // yes', '%>'], [0]],
    ['a.cshtml', ['@* yes', 'yes *@', '<p>//</p>', '// yes', 'glob("a/*")', '/* yes */'], [0, 1, 3, 5]], ['a.svelte', ['<script>', '// yes', '</script>', '// no', '<style>', '/* yes */', '</style>'], [1, 5]], ['a.html', ['<script>', '// yes', '</script>', '// no', "it's <!-- yes", 'yes -->'], [1, 5]],
    ['a.sql', ["SELECT '--'", '#tmp', '# yes', '-- yes'], [2, 3]], ['a.lua', ['--[[', 'yes', ']]', 'x = "--"', '-- yes'], [0, 1, 2, 4]], ['a.vb', ['Rem yes', "x = \"'\" ' no", "' yes"], [0, 2]], ['a.sh', ['#!/bin/sh', 'echo $# a#b', '# yes', "echo 'it # no'"], [2]], ['a.pl', ['=pod', 'yes', '=cut', 'my $n = $#a;'], [0, 1, 2]],
    ['a.ps1', ['$x = @"', '# no', '"@', '<# yes', '#>', '# yes'], [3, 4, 5]], ['Dockerfile.prod', ['# yes', 'RUN x'], [0]], ['a.properties', ['! yes', '# yes', 'a=#x'], [0, 1]], ['a.xml', ['<a>', "<!-- it's -->", '</a>'], [1]], ['a.hs', ['{- yes', '-}', 'x = 1 -- no', '-- yes'], [0, 1, 3]], ['c.unknown', ['// x', '# x'], []],
    // A text that goes on down to its own name, and an address in a style sheet
    ['Jenkinsfile', ["sh '''", 'rm -rf dist/*', "'''", '// yes', 'when { x }'], [3]], ['build.gradle', ["x = '''", '/* no', "'''", '# no', '// yes'], [4]], ['a.tf', ['x = <<EOF', '#!/bin/sh', 'rm /a/*', '# no', '  EOF', '# yes', 'y = 1'], [5]], ['a.php', ['<?php', "$x = <<<'SH'", 'rm /a/*', '# no', 'SH;', '# yes'], [5]],
    ['a.sh', ['cat <<EOF > x', '# no', 'EOF', '# yes', 'cat <<< EOF', '# yes', 'echo $((1 << 3))', '# yes'], [3, 5, 7]], ['a.rb', ['x = <<~SQL', '# no', '  SQL', '# yes', 'list <<item', '# yes', 'class << self', '# yes'], [3, 5, 7]], ['a.sh', ['cat <<NEVER_CLOSED', '# yes'], [1]],
    ['a.scss', ['.a { background: url(//cdn.example.com/a.png); }', '.b { background: url(/img/*.png); }', '/* yes */', '.c { width: 1px }'], [2]], ['a.css', ['.b { background: url(/img/*.png) }', '.c { width: 1px }'], []]
  ]) assert.deepEqual([...commentsIn(path, lines)], silent, path)
})

test('files that hold secrets are recognised under other spellings', () => {
  for (const name of ['terraform.tfstate', '.docker/config.json', 'a.pem', 'A.PEM', 'x/id_rsa', 'credentials.json', 'secrets.yml', '.npmrc', 'service-account-1.json', 'a.key. ', 'key.pfx', '.pypirc', '.my.cnf', 'pgpass.conf', '.vault_pass', 'x/.kube/config', 'secrets/db_password', 'x/secret/api.txt', 'db_password.txt']) assert.ok(files.isSecretFile(name), name)
  for (const name of ['credentials.ts', 'SecretService.cs', 'keys.cs', 'package.json', 'monkey.txt', 'bin/reset-password', 'secrets/Vault.cs', 'my.cnf', 'kube/config', 'password-rules.txt']) assert.ok(!files.isSecretFile(name), name)
  for (const name of ['.env', '.ENV', '.env.local', 'app/.env.production']) assert.ok(files.isEnvFile(name), name)
  for (const name of ['.env.example', '.env.sample', 'a.env.cs', 'environment.ts']) assert.ok(!files.isEnvFile(name), name)
  assert.equal(files.hideValues('A=1\n# B=2\n# note\nexport C="x"\nD=\nraw line'), 'A=****\n# B=****\n# note\nexport C=****\nD=\n****')
})

const j = (...parts) => parts.join('')
const samples = [
  ['a.cs', j('var password = "', 'hunter2x', '";'), 'hunter2x'], ['a.cs', j('if (pwd == "', 'P@ss1', '") return;'), 'P@ss1'],
  ['a.json', j('{ "client_secret": "', 'abcDEF123', '" }'), 'abcDEF123'], ['a.config', j('<add key="ApiKey" value="', 'abcd1234', '" />'), 'abcd1234'],
  ['a.xml', j('<password>', 'letmein', '</password>'), 'letmein'], ['a.config', j('connectionString="Server=db;User Id=sa;Pwd=', 'S3cret!', ';"'), 'S3cret!'],
  ['a.yml', j('db_password: ', 'letmein', '\n'), 'letmein'], ['a.properties', j('api.token=', 'zzz999', '\n'), 'zzz999'], ['a.ts', j('const t = "', 'gh', 'p_', 'a'.repeat(36), '"'), 'a'.repeat(36)],
  ['a.ts', j('fetch("https://user:', 'pass1234', '@example.com")'), 'pass1234'], ['a.ts', j('Authorization: Bear', 'er ', 'abc123def456ghi7'), 'abc123def456ghi7'],
  ['a.py', j('KEY = "', 'AK', 'IA', 'ABCDEFGHIJKLMNOP', '"'), 'ABCDEFGHIJKLMNOP'], ['a.txt', j('-----BEGIN RSA PRIV', 'ATE KEY-----\nMIIabc\nxyz\n-----END RSA PRIV', 'ATE KEY-----'), 'MIIabc'],
  ['settings.py', j('SECRET_', 'KEY = "', 'django-insecure-x', '"'), 'django-insecure-x'], ['appsettings.json', j('"Jwt": { "Secret', 'Key": "', 'zq9Kx7', '" }'), 'zq9Kx7'], ['a.yml', j('secret_', 'key_base: ', 'zq9Kx7'), 'zq9Kx7'], ['a.cs', j('const string StripeSecret', 'Key = "', 'zq9Kx7', '";'), 'zq9Kx7'],
  ['a.sh', j('export DB_PASS', 'WORD=', 'zq9Kx7'), 'zq9Kx7'], ['a.bat', j('set "DB_PASS', 'WORD=', 'zq9Kx7', '"'), 'zq9Kx7'], ['Makefile', j('DB_PASS', 'WORD := ', 'zq9Kx7'), 'zq9Kx7'], ['docs/setup.md', j('- pass', 'word: `', 'zq9Kx7', '`'), 'zq9Kx7'], ['docs/setup.md', j('**pass', 'word**: ', 'zq9Kx7'), 'zq9Kx7'], ['.env.example', j('API_TO', 'KEN=', 'zq9Kx7'), 'zq9Kx7'],
  ['a.sh', j('docker run -e DB_PASS', 'WORD=', 'zq9Kx7', ' image'), 'zq9Kx7'], ['a.groovy', j('withEnv(["API_TO', 'KEN=', 'zq9Kx7', '"]) {}'), 'zq9Kx7'], ['a.sql', j("CREATE USER app IDENTIFIED BY '", 'zq9Kx7', "'"), 'zq9Kx7'], ['a.js', j('auth: { user: "a", pa', 'ss: "', 'zq9Kx7', '" }'), 'zq9Kx7'],
  ['web.config', j('<machineKey validation', 'Key="', 'AB12CD34EF', '" />'), 'AB12CD34EF'], ['config.json', j('{ "auth": "', 'dXNlcjp6cTlLeDc', '=" }'), 'dXNlcjp6cTlLeDc'], ['app.config', j('<setting name="ApiTo', 'ken">\n <value>', 'zq9Kx7', '</value>'), 'zq9Kx7'],
  ['a.js', j('key("sk', '-proj-', 'aB3dE5gH7jK9mN1p', '")'), 'aB3dE5gH7jK9mN1p'], ['a.js', j('jwt="ey', 'J', 'hbGciOiJI.ey', 'JzdWIiOiIx.abcdefghijk', '"'), 'abcdefghijk'], ['a.js', j("token: '", 'a1b2c3d4', "'"), 'a1b2c3d4']
]
const kept = [
  ['a.ts', 'const token = req.headers.authorization;'], ['a.ts', 'password: string'], ['a.ts', 'token: "access_token"'], ['a.json', '{ "password": "パスワード" }'], ['a.cs', 'public string Password { get; set; }'],
  ['a.html', '<input type="password" name="password">'], ['a.yml', 'password: ${DB_PASSWORD}'], ['a.cs', 'var tokenType = "Bearer";'], ['a.md', 'Basic authentication is required'], ['a.cs', 'cancellationToken.ThrowIfCancellationRequested();'],
  ['a.cs', 'const string CsrfToken = "X-CSRF-Token";'], ['a.sql', 'if (token === "SELECT") next()'], ['a.ts', 'password: "Enter your password"'], ['a.json', '{ "password": "Password" }'], ['a.cs', 'const string ApiKeyHeader = "X-Api-Key";'], ['a.yml', 'token_url: https://login.example.test/oauth'], ['a.yml', 'password_min_length: 8'],
  ['a.ts', 'fetch(`/api/me?token=${token}`)'], ['a.html', '<div class="sk-circle-fade-dot-wrapper">'], ['a.sh', 'DB_PASSWORD=$(cat /run/secrets/db)'], ['a.md', '- password: required, at least 8 characters'], ['a.md', 'token: アクセス用'], ['a.cs', 'primaryKey: "user_id2"'],
  ['a.html', '<label for="password">パスワード</label>'], ['a.ts', 'https://example.com/path?code=12345678'], ['a.cs', 'var limit = config.Get("Shipping.FreeLimit", 5000m);']
]
test('known secret formats are hidden and ordinary code is left alone', () => {
  for (const [path, text, secret] of samples) {
    const result = mask(text, { path })
    assert.ok(!result.includes(secret), path + ': ' + result)
    assert.equal(result.split('\n').length, text.split('\n').length)
    if (/["'<]|:\/\/|Bearer|BEGIN/.test(text) && path !== 'a.bat') assert.ok(hasSecret(text), text)
  }
  for (const [path, text] of kept) assert.equal(mask(text, { path }), text)
})

test('notes may not repeat a value, but may talk about settings', () => {
  for (const text of [j('the log shows token=', 'abc123def4'), j('password: ', 'hunter2hunter2'), j('tool --pass', 'word zq9Kx7'), j('curl -u admin:', 'zq9Kx7 http://localhost'), j('mysql -u root -p', 'zq9Kx7'), j('PGPASS', 'WORD="zq9Kx7" psql')]) assert.ok(hasSecret(text), text)
  for (const text of ['tool --password $DB_PASSWORD', 'curl -u "$USER:$PASS" http://localhost', 'docker run -u 1000:1000 -p 8080:80 image', 'mysql -u root -p', '--token の後に値を書く', 'token: JwtBearerOptionsV2 is a class', 'api_key: Sha256Signature signs', 'token = user.Token2FA', 'send Bearer token-in-header-2', 'the --password-file option', 'password= is empty', 'token = GetToken() is called', 'the key apiKey: is missing', 'secret=****', 'api_key: set in the DB']) assert.ok(!hasSecret(text), text)
})

test('logs also hide contact details but keep times and numbers', () => {
  const log = text => mask(text, { path: 'app.log', people: true })
  assert.equal(log('at 1766480000000 user taro@example.com tel 090-1234-5678 card 4111 1111 1111 1111 order 20261223000123 password=abc'), 'at 1766480000000 user **** tel **** card **** order 20261223000123 password=****')
  for (const [head, value] of [['Set-Cookie: ', 'auth=zq9Kx7; path=/'], ['Authorization: Token ', 'zq9Kx7'], ['Authorization: ', 'zq9Kx7'], ['X-Api-Key: ', 'zq9Kx7'], ['GET /?password%3D', 'zq9Kx7'], ['PASS=', 'zq9Kx7'], ['dbPass=', 'zq9Kx7'], ['sessionid=', 'zq9Kx7'], ['APP_KEY=', 'zq9Kx7']]) assert.equal(log(head + value), head + '****')
  // The words of a test run are not values.
  assert.equal(log('PASS: test_login, token: invalid'), 'PASS: test_login, token: invalid')
})

test('one very long line does not stall masking', () => {
  // Words of all languages in one line of minified JSON, and signs that several rules begin with
  for (const unit of ['a', 'a1', 'ab.', 'a:', 'token', 'x="', '<a ', '1 ', 'a@b.', '送料の計算', 'パスワードの仕様と', 'password is ', 'is ', '=', 'a=b;', 'a/', '&am', '(', "('a', 'b'), ", '\n', ' ', '{"password":[', 'パスワードは']) for (const [path, options] of [['a.log', { people: true }], ['a.json', {}], ['a.md', {}], ['a.sql', {}]]) {
    const started = performance.now()
    mask('insert into t (password) values ' + unit.repeat(Math.floor(200000 / unit.length)) + 'password=x パスワード', { path, ...options })
    assert.ok(performance.now() - started < 6000, `${path} ${JSON.stringify(unit)} took ${Math.round(performance.now() - started)} ms`)
  }
  // Thousands of cells in one row, quotation marks that never close, and chains of names
  for (const [path, unit, options] of [['a.csv', 'パスワード,'], ['a.csv', 'password|'], ['a.csv', '"a,'], ['a.csv', ',"a\n'], ['a.yml', 'a:'], ['a.log', '| パスワード ', { people: true }], ['a.html', '<b>password</b>: ', { people: true }], ['a.md', '| パスワード | \\"', { people: true }], ['a.log', '\u3000', { people: true }], ['a.txt', 'password\n\n', { people: true }], ['a.md', '| PASS | a |\n'], ['a.csv', 'PASS,a\n'], ['a.log', '|PASS', { people: true }], ['a.md', '【PW】'], ['a.md', 'ID/PW：a／']]) {
    const started = performance.now()
    mask(unit.repeat(Math.floor(60000 / unit.length)) + 'password=x パスワード', { path, ...options })
    assert.ok(performance.now() - started < 6000, `${path} ${JSON.stringify(unit)} took ${Math.round(performance.now() - started)} ms`)
  }
})

function folder(entries) {
  const root = sandbox('inv-')
  for (const [path, content] of Object.entries(entries)) {
    mkdirSync(dirname(join(root, path)), { recursive: true })
    writeFileSync(join(root, path), content)
  }
  return { root, git: false }
}

test('searching reads every Japanese encoding and says what it could not read', () => {
  const repo = folder({
    'src/utf8.cs': '// 送料無料\nvar a = 1;\r\n// 送料無料\n', 'src/sjis.cs': sjis('// 送料無料の条件\n'), 'src/euc.cs': euc('// 送料無料\n'),
    'src/wide.cs': Buffer.concat([Buffer.from([0xff, 0xfe]), Buffer.from('// 送料無料\n', 'utf16le')]), 'src/latin.cs': Buffer.from([0x2f, 0x2f, 0x20, 0xe9, 0x20, 0x46, 0x6f, 0x6f, 0x0a]),
    '.agent/.local/work/20260101_01_x/notes.json': '送料無料 Foo', 'src/raw': Buffer.from([1, 0, 2, 3]), 'img/a.png': Buffer.from([1, 0]), 'big.txt': Buffer.alloc(5 * 1024 * 1024 + 1, 0x20), 'cert.pem': 'x', '.env': 'FREE_LIMIT=5000\n', 'node_modules/a.js': '送料無料', 'spec.xlsx': 'x', 'old.pdf': 'x'
  })
  const result = search(repo, { find: '送料無料' })
  assert.deepEqual(result.hits.map(h => h.path + ':' + h.line + ':' + h.nth), ['src/euc.cs:1:0', 'src/sjis.cs:1:0', 'src/utf8.cs:1:0', 'src/utf8.cs:3:1', 'src/wide.cs:1:0'])
  assert.deepEqual(result.skipped, { 'too-large': ['big.txt'], secret: ['cert.pem'], unreadable: ['src/latin.cs'], binary: ['src/raw'], generated: ['node_modules'] })
  assert.deepEqual(unread(result).sort(), ['big.txt', 'src/latin.cs', 'src/raw'])
  assert.deepEqual([result.assets, result.office], [1, 2])
  // ASCII words are found in unknown encodings too. Values in .env are looked at, but never appear.
  assert.deepEqual(search(repo, { find: 'Foo' }).hits.map(h => h.path), ['src/latin.cs'])
  assert.deepEqual(search(repo, { find: 'FREE_LIMIT' }).hits.map(h => h.text), ['FREE_LIMIT=****'])
  assert.deepEqual(search(repo, { find: '=5000' }).hits.map(h => h.path + ' ' + h.text), ['.env FREE_LIMIT=****'])
  assert.equal(unread(search(repo, { find: '送料無料', not: ['big.txt', 'src/{latin.cs,raw}'] })).length, 0)
})

test('every sign can be searched for as it is', () => {
  const signs = [...'!"#$%&\'()*+,-./:;<=>?@[\\]^_`{|}~'], repo = folder({ 'a.txt': signs.map(s => `x${s}y`).join('\n') + '\n' })
  for (const [i, sign] of signs.entries()) for (const extra of [{}, { ignoreCase: true }, { word: true }]) assert.deepEqual(search(repo, { find: `x${sign}y`, ...extra }).hits.map(h => h.line), [i + 1], sign)
  assert.throws(() => search(repo, { find: 'a\nb' }), /one line at a time/)
  assert.throws(() => search(repo, { find: '会員', word: true }), /Leave it out for Japanese/)
})

test('several searches share one pass and keep their own results', () => {
  const repo = folder({ 'a.cs': 'one two\n', 'b.cs': 'two\n', 'c.md': '二\n', 'bytes': Buffer.from([0, 1]), 'latin.cs': Buffer.from([0xe9, 0x20, 0x6f, 0x6e, 0x65]) }), listing = listFiles(repo)
  const specs = [{ find: 'one' }, { find: 'two', not: ['b.cs'] }, { find: '二' }, { regex: 'o', in: ['*.cs'] }]
  assert.deepEqual(runAll(repo, specs.map(spec => prepare(spec, listing)), listing), specs.map(spec => search(repo, spec)))
  assert.ok(!JSON.stringify(search(repo, { find: 'one' })).includes('raw"'))
})

test('a long line is one hit, however many searches find it', () => {
  const repo = folder({ 'a.js': 'x'.repeat(400) + 'one' + 'y'.repeat(400) + 'two\n' }), listing = listFiles(repo)
  const [one, two] = runAll(repo, [prepare({ find: 'one' }, listing), prepare({ find: 'two' }, listing)], listing)
  assert.notEqual(one.hits[0].text, two.hits[0].text)
  const { hits } = mergeHits(mergeHits([], 'Q1', 'S1', undefined, one.hits).hits, 'Q1', 'S2', undefined, two.hits)
  assert.deepEqual(hits.map(h => h.by), [['S1', 'S2']])
})

test('a file that cannot be opened is named, and the rest is still read', () => {
  const repo = folder({ 'a.cs': 'one\n' }), listing = listFiles(repo), long = 'n'.repeat(5000) + '.cs'
  const [result] = runAll(repo, [prepare({ find: 'one' }, listing)], { files: [...listing.files, long], skipped: [] })
  assert.equal(result.hits.length, 1)
  // Windows says "no such file" for a name that no file can have.
  if (process.platform !== 'win32') assert.deepEqual(result.skipped, { closed: [long] })
})

test('search options, path patterns and limits', () => {
  const repo = folder({ 'src/a.cs': 'FreeLimit FreeLimits freelimit\nFREE\n', 'Src2/b.cs': 'FreeLimit\n', 'min.js': 'x'.repeat(50000) + 'FreeLimit' + 'y'.repeat(50000), 'many.txt': 'hit\n'.repeat(2001), 'slow.txt': 'a'.repeat(40) + '!\n' })
  const paths = spec => search(repo, spec).hits.map(h => h.path + ':' + h.line)
  assert.deepEqual(paths({ find: 'freelimit', ignoreCase: true, in: ['src/**'] }), ['src/a.cs:1'])
  assert.deepEqual(paths({ find: 'FreeLimit', word: true, not: ['min.js'] }), ['Src2/b.cs:1', 'src/a.cs:1'])
  assert.deepEqual([paths({ find: 'Free', in: ['Src2'] }), paths({ find: 'Free', word: true, in: ['Src2'] })], [['Src2/b.cs:1'], []])
  assert.deepEqual(paths({ regex: '^FREE$' }), ['src/a.cs:2'])
  assert.throws(() => search(repo, { find: 'FreeLimit', in: ['SRC/**'] }), /matches no file.*src\/a\.cs/)
  assert.throws(() => search(repo, { find: 'x', regex: 'x' }), /either/)
  assert.throws(() => search(repo, { regex: '(' }), /invalid regular expression/)
  assert.throws(() => search(repo, { regex: 'a*' }), /empty line/)
  const long = search(repo, { find: 'FreeLimit', in: ['min.js'] }).hits[0]
  assert.ok(long.text.length < 350 && long.text.includes('FreeLimit'))
  const many = search(repo, { find: 'hit' })
  assert.deepEqual([many.total, many.hits.length], [2001, 0])
  // A runaway expression is stopped and reported instead of being taken for "no hit".
  assert.deepEqual(search(repo, { regex: '^(a+)+$', in: ['slow.txt'] }).skipped, { timeout: ['slow.txt'] })
  for (const [glob, path, expected] of [['src', 'src/a.cs', true], ['src/', 'src/b/c.cs', true], ['src/*.cs', 'src/b/c.cs', false], ['**/*.cs', 'a.cs', true], ['**/x/**', 'a/x/b.cs', true],
    ['*.{cs,vb}', 'a.vb', true], ['a?.cs', 'ab.cs', true], ['a.cs', 'aXcs', false], ['src/(x)/*.cs', 'src/(x)/a.cs', true]]) assert.equal(toMatcher(glob)(path), expected, glob + ' ' + path)
  // A pattern without a folder means every folder, as in .gitignore. A leading slash keeps it at the top.
  for (const [glob, path, expected] of [['*.cs', 'src/b/a.cs', true], ['/*.cs', 'src/b/a.cs', false], ['./*.cs', 'a.cs', true], ['*.cs', 'a.cs/b.txt', false], ['a.cs', 'src/a.cs', false], ['**', 'src/b/a.cs', true]]) assert.equal(toMatcher(glob)(path), expected, glob + ' ' + path)
  for (const bad of ['', '../a', 'a\\b', 'a{b']) assert.throws(() => toMatcher(bad), undefined, bad)
})

test('a verdict follows a line that moved, and a new line starts unsorted', () => {
  const row = (line, text, nth = 0) => ({ path: 'a.cs', line, nth, text })
  let { hits } = mergeHits([], 'Q1', 'S1', undefined, [row(1, 'x'), row(5, 'y')])
  assert.equal(sortHits(hits, { q: 'Q1', match: 'a.cs:1', as: 'in', label: 'l' }).count, 1)
  assert.equal(sortHits(hits, { q: 'Q1', match: '**', as: 'out', reason: 'r', unsorted: true }).count, 1)
  const again = mergeHits(hits, 'Q1', 'S1', undefined, [row(3, 'x'), row(9, 'new')])
  assert.deepEqual(again.hits.map(h => [h.line, h.text, h.as]), [[3, 'x', 'in'], [9, 'new', null]])
  // The same line found by a second search is one entry, and stays while either search finds it.
  const both = mergeHits(again.hits, 'Q1', 'S2', undefined, [row(3, 'x')])
  assert.deepEqual(both.hits.find(h => h.text === 'x').by, ['S1', 'S2'])
  assert.equal(mergeHits(both.hits, 'Q1', 'S1', undefined, []).hits.length, 1)
  assert.equal(sortHits(hits, { q: 'Q2', match: '**', as: 'in' }).count, 0)
  assert.deepEqual(['x', 'none'].map(text => sortHits(hits, { q: 'Q1', match: '**', text, as: 'in' }).count), [1, 0])
  // Nobody can tell which of three equal lines is the new one, so none of them keeps its verdict. Fewer lines with one verdict are clear.
  const sorted = (n, as) => { const { hits } = mergeHits([], 'Q1', 'S1', undefined, Array.from({ length: n }, (_, i) => row(i + 1, 'x', i))); hits.forEach((h, i) => { h.as = as[i]; h.reason = 'r' }); return hits }
  const recount = (hits, n) => mergeHits(hits, 'Q1', 'S1', undefined, Array.from({ length: n }, (_, i) => row(i + 1, 'x', i))).hits.map(h => h.as)
  assert.deepEqual([recount(sorted(2, ['out', 'out']), 3), recount(sorted(3, ['out', 'out', 'out']), 2), recount(sorted(3, ['in', 'out', 'out']), 2), recount(sorted(2, ['in', 'out']), 2)], [[null, null, null], ['out', 'out'], [null, null], ['in', 'out']])
  // Long lines may look equal after they were shortened. Searching again must not merge them.
  const equal = [row(1, 'INSERT …'), row(2, 'INSERT …'), row(3, 'INSERT …')], first = mergeHits([], 'Q1', 'S1', undefined, equal)
  first.hits[1].as = 'out'
  const second = mergeHits(first.hits, 'Q1', 'S1', undefined, equal.map(h => ({ ...h })))
  assert.deepEqual([second.added, second.hits.map(h => [h.line, h.as])], [0, [[1, null], [2, 'out'], [3, null]]])
})

test('a copy elsewhere does not hide that the quoted place changed', () => {
  const lines = ['class A', '{', '  return 20;', '}', 'class B', '{', '  return 20;', '}']
  const item = { excerpt: '  return 20;', lines: [3, 3], before: ['class A', '{'], after: ['}', 'class B'], copies: 2 }
  assert.equal(place(lines, item).state, 'same')
  assert.deepEqual(place(['// new', ...lines], item), { state: 'moved', lines: [4, 4], beside: false })
  assert.equal(place(lines.with(2, '  return 30;'), item).state, 'changed')
  assert.equal(place(['x', '  return 20;', 'y', '  return 20;'], item).state, 'ambiguous')
  assert.equal(place(lines.with(2, '    return  20;').with(6, 'gone'), item).state, 'spaces')
  assert.equal(place(['nothing'], item).state, 'changed')
})

// Record the quoted line of the first text, then look for it in the second one.
const quote = (text, from, to = from, path = 'a.txt') => { const lines = text.split('\n'), excerpt = lines.slice(from - 1, to).join('\n'); return { excerpt, lines: [from, to], ...describe(path, lines, lines, [from, to], excerpt) } }
const now = (text, from, change, to) => { const result = place(change(text).split('\n'), quote(text, from, to)); return result.state + (result.state === 'moved' ? ' ' + result.lines[0] : '') }
test('a value that changed is never reported as moved to an equal line', () => {
  const yml = 'production:\n  timeout: 30\n  retries: 3\nstaging:\n  timeout: 30\n  retries: 3\n'
  const cs = 'class Shipping\n{\n  decimal MemberFee()\n  {\n    return 0m;\n  }\n\n  decimal GuestFee()\n  {\n    return 0m;\n  }\n}\n'
  const xml = '<environment name="Production">\n  <add key="FreeLimit" value="5000" />\n</environment>\n<environment name="Test">\n  <add key="FreeLimit" value="5000" />\n</environment>\n'
  const json = '{\n  "prod": {\n    "limit": 5,\n    "unit": "s"\n  },\n  "test": {\n    "limit": 5,\n    "unit": "s"\n  }\n}\n'
  assert.equal(now(yml, 2, s => s.replace('30', '60')), 'changed')
  assert.equal(now(cs, 5, s => s.replace('0m', '500m')), 'changed')
  assert.equal(now(xml, 2, s => s.replace('5000', '8000')), 'changed')
  // The quoted method is gone, and the equal line of the other one now stands on the same number.
  assert.equal(now(cs, 5, s => s.replace(/ {2}decimal MemberFee[\s\S]*?\n {2}\}\n\n/, '')), 'ambiguous')
  assert.equal(now(json, 3, s => s.replace('5,', '9,'), 4), 'changed')
  // The section was renamed as well, or an equal section was added in front of it.
  assert.equal(now(yml, 2, s => s.replace('production:\n  timeout: 30', 'prod:\n  timeout: 60')), 'changed')
  assert.equal(now(yml, 2, s => 'canary:\n  timeout: 30\n  retries: 3\n' + s.replace('timeout: 30', 'timeout: 60')), 'changed')
  assert.equal(now('a one\nvalue = 1\nb two\n', 2, () => 'a one\nvalue = 2\nb two\nc three\nvalue = 1\n'), 'changed')
  // Real moves are still followed.
  assert.equal(now(yml, 2, s => 'canary:\n  timeout: 10\n' + s), 'moved 4')
  assert.equal(now(yml, 5, s => s.replace('  retries: 3\nstaging', '  retries: 4\n  delay: 1\nstaging')), 'moved 6')
  assert.equal(now(cs, 10, s => s.replace('class', '// note\nclass')), 'moved 11')
  assert.equal(now('a one\nvalue = 1\nb two\n', 2, s => 'x\ny\n' + s.replace('b two', 'b three')), 'moved 4')
  assert.equal(now('{\nshort\n}\n', 2, () => 'x\n{\n(\nshort\n)\n'), 'ambiguous')
  assert.equal(now('a one\nvalue = 1\nb two\n', 2, s => 'x\n' + s + s), 'ambiguous')
  assert.equal(now(yml, 2, s => s.replace('retries: 3', 'retries: 5')), 'same')
  assert.equal(now(yml, 2, s => s.replace('  timeout: 30', '    timeout:  30')), 'spaces')
})

test('words that stand only in a remark behind the code do not show what the code does', () => {
  const nature = (path, line, expect) => describe(path, ['x', line, 'y'], ['x', line, 'y'], [2, 2], line, expect).nature
  for (const [path, line, code, remark] of [['a.cs', '    return Calc(total); // free from 5000', 'Calc', 'free from 5000'], ['a.js', 'const url = "http://a/b" /* the shop */ + path', 'http://a', 'the shop'], ['a.py', 'fee = calc(total)  # members ship free', 'calc', 'members'], ['a.sql', 'SELECT fee /* old */ FROM fees -- 550', 'FROM fees', '550']]) assert.deepEqual([nature(path, line, code), nature(path, line, remark), nature(path, line)], ['code', 'comment', 'code'], path)
  // The same words once as a remark and once as code are code, and so is what MySQL runs.
  assert.deepEqual([nature('a.cs', 'Free(5000); // 5000', '5000'), nature('a.sql', '/*!50003 SET fee = 550 */;', '550'), nature('a.sql', '/* SET fee = 550 */', '550')], ['code', 'code', 'comment'])
  const { bare, inside } = partsOf('a.ts', ['const q = `', 'SELECT ${fee({', '  a', '})} (', '`', 'run("(", x) // )']); assert.deepEqual([bare.map(line => line.trim()), [...inside]], [['const q = ""', '""fee({', 'a', '})""', '""', 'run("", x)'], [1, 4]])
})

test('the lines around a line decide what it stands under', () => {
  const scope = (text, from, path = 'a.cs') => scopeOf(text.split('\n'), from, path)
  const file = (body, name = 'Fee') => `class Shop\n{\n  decimal ${name}()\n  {\n${body}  }\n}\n`, plain = scope(file('    return 1;\n'), 5)
  assert.match(plain, new RegExp(`^${READING}:[0-9a-f]{12}$`))
  // Line breaks, braces, comments and closed blocks beside it change nothing.
  for (const [name, text, from] of [['spaces', file('    return 1;\n').replaceAll('  ', '\t'), 5], ['a brace on the same line', 'class Shop {\n  decimal Fee() {\n    return 1;\n  }\n}\n', 3], ['a comment', file('// old limit\n    return 1;\n'), 6], ['a closed block', file('    if (a)\n    {\n      b();\n    }\n    return 1;\n'), 9], ['a closed #if', file('#if DEBUG\n    Log();\n#endif\n    return 1;\n'), 8]]) assert.equal(scope(text, from), plain, name)
  for (const [name, text, from] of [['another method', file('    return 1;\n', 'Tax'), 5], ['a condition', file('    if (a)\n    {\n      return 1;\n    }\n'), 7], ['#if', file('#if TRIAL\n    return 1;\n#endif\n'), 6], ['#else', file('#if TRIAL\n    Log();\n#else\n    return 1;\n#endif\n'), 8]]) assert.notEqual(scope(text, from), plain, name)
  // At the left edge nothing encloses a line, except "#if". A heading of a document is no such thing.
  assert.deepEqual([scope('a = 1\nb = 2\n', 2, 'a.ini'), scope('# if\ntext\n', 2, 'a.py'), scope('a();\nb();\n', 2)], Array(3).fill(READING + ':'))
  assert.notEqual(scope('#if X\nb();\n#endif\n', 2), READING + ':')
  // The parent key matters in settings.
  assert.notEqual(scope('prod:\n  limit: 5\n', 2, 'a.yml'), scope('test:\n  limit: 5\n', 2, 'a.yml'))
})

test('hidden parts match any value, and nothing else does', () => {
  const is = recall('password = "****"; next("****")')
  assert.ok(is('password = "abc"; next("d e")') && !is('password = "abc"; other("d")') && !is('x password = "abc"; next("d")'))
  assert.ok(!recall('a****b****c')('abc'.slice(0, 2)) && recall('a****b****c')('a1b2c') && !recall('a****a')('a'))
  assert.ok(recallPart('…middle…')('start middle end') && !recallPart('middle…')('start middle end') && recall('plain')('plain'))
})

test('a patch hides values that stand behind its signs', () => {
  const patch = ['diff --git a/x.yml b/x.yml', '--- a/x.yml', '+++ b/x.yml', '@@ -1,2 +1,3 @@ token: abc123def', ' name: a', '-password: old1value', '+password: new2value', '\\ No newline at end of file'].join('\n')
  const shown = maskPatch(patch, { path: 'x.yml' })
  assert.equal(shown, patch.replace('abc123def', '****').replace('old1value', '****').replace('new2value', '****'))
  assert.ok(maskPatch('@@ -0,0 +1 @@\n+LABEL=plain words\n', { path: '.env' }).includes('+LABEL=****'))
})

test('settings of containers and shells hide their values as well', () => {
  const hide = (path, text) => mask(text, { path })
  assert.equal(hide('docker-compose.yml', '  - DB_PASSWORD=a1\n  - "SMTP_PASS=b2"\n  - LEVEL=info\n'), '  - DB_PASSWORD=****\n  - "SMTP_PASS=****"\n  - LEVEL=info\n')
  assert.equal(hide('deploy.yaml', '- name: DB_PASSWORD\n  value: "a1"\n- name: LEVEL\n  value: info\n'), '- name: DB_PASSWORD\n  value: "****"\n- name: LEVEL\n  value: info\n')
  assert.equal(hide('task.json', '{ "name": "API_TOKEN",\n  "value": "a1b2" }\n'), '{ "name": "API_TOKEN",\n  "value": "****" }\n')
  assert.equal(hide('build/Dockerfile', 'ENV DB_PASSWORD=a1\nENV API_TOKEN b2\nENV LEVEL info\n'), 'ENV DB_PASSWORD=****\nENV API_TOKEN ****\nENV LEVEL info\n')
  assert.equal(hide('a.cs', 'var first_pass = 1; // bypass = 2\n'), 'var first_pass = 1; // bypass = 2\n')
  assert.deepEqual(['.env', '.env.production', '.envrc', 'conf/prod.env', '.env.example', 'sample.env', 'environment.ts'].map(files.isEnvFile), [true, true, true, true, false, false, false])
})

test('a name of the code is not a secret, but a generated value is', () => {
  assert.deepEqual(['token = parseJwt2', 'access_token = oauthClient2.get()', 'token = q8Zx91Lm2', 'api_key: Abcdef12345'].map(text => hasSecret(text)), [false, false, true, true])
})

test('values from a local environment file are noticed wherever they appear', () => {
  const value = j('v3ry', 'Pr1vate')
  const { root } = folder({ '.env': `API_KEY="${value}"\nNAME=application-name\nTOKEN=short\nAPI_TOKEN=development-key\nDB_PASSWORD=postgres\nSECRETS_PROVIDER=aws-secrets-manager-2\n` }), known = knownSecrets([join(root, '.env'), join(root, 'none.env')])
  assert.deepEqual([...known.keys()], [value])
  assert.ok(hasSecret('the value is ' + value, known))
  assert.equal(mask('call(' + value + ')', { known }), 'call(****)')
})
