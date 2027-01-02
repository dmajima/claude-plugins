// Whatever changes in a quoted file is told. The rules that connect a change with a quotation may miss one, so every sign of these samples becomes another one.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { commentsIn, partsOf } from '../../../../distributions/claude-code/investigation/scripts/ledger/comments.mjs'
import { hideValues } from '../../../../distributions/claude-code/investigation/scripts/ledger/files.mjs'
import { mask } from '../../../../distributions/claude-code/investigation/scripts/ledger/mask.mjs'
import { fileOf, isVeiled } from '../../../../distributions/claude-code/investigation/scripts/ledger/outline.mjs'
import { compare, describe } from '../../../../distributions/claude-code/investigation/scripts/ledger/place.mjs'

const r = String.raw
function quote(path, text, word) {
  const lines = text.split('\n'), from = lines.findIndex(line => line.includes(word)) + 1, shown = mask(text, { path }).split('\n'), excerpt = shown[from - 1]
  assert.ok(from, `${path}: ${word}`)
  return { from, item: { lines: [from, from], excerpt, expect: word, ...describe(path, lines, shown, [from, from], excerpt, word) } }
}
const look = (path, item, now, old = null) => compare(item, path, Buffer.from(now), old && Buffer.from(old))
const isTold = found => !['same', 'moved', 'spaces'].includes(found.state) || Boolean(found.elsewhere)

// Remarks stand between ‹ and ›. Everything else does something, whatever it looks like.
const samples = {
  'a.cs': 'using System;\n\nnamespace Shop\n{\n    ‹// rules of 2025›\n    public class Shipping\n    {\n        private const int Limit = 5000; ‹/* yen */›\n\n        public decimal Fee(decimal total)\n        {\n            var path = Combine("..", "a // b", \'"\');\n            var sql = @"SELECT 1 -- no\n  /* no */ FROM ""fees""";\n            return total >= Limit\n                ? 0m ‹// free›\n                : 550m;\n        }\n    }\n}\n',
  'a.ts': 'import { q } from "x"\n‹/* the list\n   of orders */›\nexport function free(member) {\n  const found = q(\n    "status",\n    ">=",\n    "*",\n    member\n  )\n  const text = `total // no\n    ${found.map(o => o.id /2)} /* no */`, slash = /[/"]\\/\\/ x/.test(text) ‹// yes›\n  return found ? 0 : 550\n}\n',
  'a.jsx': 'export function Cart({ total }) {\n  return (\n    <ul>\n      ‹{/* the total */}›\n      <li>{total}</li>\n      <li>550</li>\n    </ul>\n  )\n}\n',
  'a.py': 'import db\n\n‹# rules›\ndef fee(total):\n    ‹"""How much is it?\n\n    In yen.\n    """›\n    rows = db.run(\n        """SELECT fee  # no\n        FROM fees""",\n        """x""",\n    )\n    text = {\n        "a":\n            """used""",\n    }\n    url = "http://x/#a"  ‹# yes›\n    style = "wide"\n    more = """a \\""" # no\n    """ ‹# yes›\n    class_ = \\\n        """used"""\n    return rows or 550\n\ndef name():\n    return "free"\n\ndef names():\n    ‹"In words."› ‹# yes›\n    return "a"\n\ndef rows():\n    "a b".split()\n',
  'a.rb': 'class Fee\n=begin\n‹  old rules›\n=end\n  def text(total)\n    a = "sum #{total} yen" ‹# yes›\n    b = \'# no\'\n    d = /(?: \\( #{total} )/ ‹# yes›\n    c = <<~SQL\n      SELECT 1 # no\n    SQL\n    total >= 5000 ? 0 : 550\n  end\nend\n',
  'a.vb': 'Module Shop\n    ‹\' rules›\n    Function Fee(total As Integer) As Integer\n        Dim sql = "WHERE kind = \'1\' AND total >= 5000" ‹\' yes›\n        Dim dir = "C:\\" ‹\' yes›\n        Dim said = "a ""b"" \' no" ‹\' yes›\n        Return 550\n    End Function\nEnd Module\n',
  'a.go': '//go:build linux\n// +build linux\n\npackage fee\n\n‹// Fee tells the price›\nfunc Fee(total int) int {\n\tsql := `SELECT 1 // no`\n\trun(sql, "// no")\n\treturn 550\n}\n',
  'a.c': '#include <a.h>\n#pragma omp parallel for\n‹/* sums */›\nint fee(int total) {\n#ifdef FREE\n  total = 0;\n#endif\n#if 0\n‹  old(1);›\n#endif\n  char *text = "/* no */"; ‹// yes›\n  return 550;\n}\n',
  'a.sql': '{#‹-- rules --›#} CREATE TABLE fees (\n  id int, ‹-- the key›\n  region text DEFAULT \'-- no\', ‹/* where */›\n  amount int DEFAULT 550\n);\nSET @sql = N\'SELECT a -- no\n  -- no\' + @b + \'c\'\'d\'; ‹-- yes›\nSET @c = \'it\\\'s\'; ‹-- yes›\nSET @d = \'C:\\a\\\' + @e; ‹-- yes›\n',
  'a.php': '<?php\n‹# rules›\nfunction fee($total) {\n  $sql = <<<SQL\n    SELECT 1 # no\n  SQL;\n  run($sql, "# no"); ‹// yes›\n  return 550;\n}\n',
  'a.yml': 'on: push\njobs:\n  fee:\n    ‹# rules›\n    name: "Deploy (#5000)" ‹# yes›\n    title: a#b\n    amount: 550\n',
  'a.sh': '#!/bin/sh\nset -e\n‹# rules›\nsed -i "s/ #.*//; s/A=.*/A=1/" x.conf ‹# yes›\ncat <<EOF\n  # no\nEOF\ncat <<-\\END\n  # no\n  END\nif (( ${#1} > 3 )) ‹# yes›\nthen\n  awk \'\n    # no\n    { print "x" }\n  \' b ‹# yes›\n  echo \\" a\\# "b\n# no" ‹# yes›\n  c=${a## #}\n  d=$\'it\\\'s # no\' ‹# yes›\nfi\n./deploy.sh 550\n',
  'a.yaml': '{#‹ rules ›#} a: [b,#c, {#d: 1}]\ne: x ‹# yes›\nfee: 550\n',
  'a.toml': '‹# rules›\na = """\n# no\n""" ‹# yes›\nb = [1, 2] ‹# yes›\nfee = 550\n',
  'a.rs': '‹// rules›\nfn fee<\'a>(name: &\'a str, c: char) -> u32 { ‹// yes›\n    let text = r#"a " // no"#;\n    let dir = r"C:\\"; ‹// yes›\n    let more = r##"a "# // no"##;\n    let many = "Accept: */*\\\n      // no\\\n      a" ; ‹// yes›\n    if c == \'"\' || c == \'\\\'\' { return 0; } ‹/* yes */›\n    550\n}\n',
  'a.cpp': 'int fee(int total) {\n  int limit = 5\'000; ‹// yes›\n  char c = \'"\'; ‹// yes›\n  return total > limit ? 0 : 550;\n}\n',
  'a.dart': 'var a = """\n// no\n"""; ‹// yes›\nvar b = \'\'\'\n// no\n\'\'\'; ‹// yes›\nvar fee = 550;\n', 'a.kt': 'val a = """\n// no\n""" ‹// yes›\nval fee = 550\n', 'a.groovy': 'def a = """\n// no\n""" ‹// yes›\ndef b = \'\'\'\n// no\n\'\'\' ‹// yes›\ndef fee = 550\n',
  'a.jl': '#=‹ rules\n  of fees ›=#\n"""\n# no\n"""\nf(x) = x\' ‹# yes›\ng = "a # no" ‹# yes›\nfee = 550\n', 'a.nim': '#[‹ rules\n  of fees ›]#\nlet a = """\n# no\n""" ‹# yes›\nlet b = "a # no" ‹# yes›\nlet fee = 550\n', 'a.r': 'a <- "a # no" ‹# yes›\nb <- \'a # no\' ‹# yes›\nfee <- 550\n', 'b.toml': "a = '''\n# no\n''' ‹# yes›\nfee = 550\n",
  '.gitignore': '‹# rules›\na #no\n550\n',
  'a.tf': 'resource "x" "fee" {\n  ‹# rules›\n  name = "a # no" ‹// yes›\n  text = <<-EOT\n    a: 1 # no\n  EOT\n  amount = 550\n}\n',
  'my.cnf': '!includedir /etc/mysql/conf.d/\n[mysqld]\n‹; rules›\n‹# rules›\nport = 3306\nfee = 550\n',
  'a.properties': '‹! rules›\n‹# rules›\nname=a#no\nfee=550\n',
  'a.lua': '‹--[[ rules\n  of fees ]]›\nlocal function fee(total)\n  local text = "-- no" ‹-- yes›\n  return 550\nend\n',
  'a.pl': '=pod\n\n‹Rules›\n\n=cut\nsub fee {\n  my $text = "a #5000 b"; ‹# yes›\n  return 550;\n}\n',
  'a.ex': 'defmodule Fee do\n  ‹# rules›\n  def text(total), do: "sum #{total} yen" ‹# yes›\n  def fee(_), do: 550\nend\n',
  'a.ps1': '‹<# rules #>›\n$text = @"\n "a\n# no\n "@\n"@\n$more = @\'\n \'a\n# no\n\'@\n$name = "a # no" ‹# yes›\n$dir = \'C:\\\' ‹# yes›\n$many = "a `" ""\n  # no\n" + ${#a} + \'b\'\'\n # no\' ‹# yes›\n$odd = it"s\n# ‹yes›\n$fee = 550\n',
  'a.html': '<ul>\n  ‹<!-- the fee -->›\n  <li>550</li>\n  <li title="<b>">a</li>\n</ul>\n<script>\n  fee() ‹// yes›\n</script>\n',
  'a.cshtml': '@model Cart\n‹@* the fee *@›\n<p>550</p>\n@if (Model.Free) {\n  <b>free</b>\n}\n@functions {\n  int Fee() {\n    ‹// yes›\n    return 1;\n  }\n}\n',
  'a.erb': '‹<%# the fee %>›\n<p>550</p>\n<% if free? %>\n  <b>free</b>\n<% end %>\n',
  'a.css': '‹/* the fee */›\n.fee { width: 550px }\n#region { width: 1px }\n.a { background: url(http://x/a.png) }\n',
  'a.scss': '.a { background: url(//x/a.png) } ‹// yes›\n.fee { width: 550px }\n',
  'a.asp': '‹<!-- the fee -->›\n<p>550</p>\n<%\nDim a\na = "x \' no" ‹\' yes›\n%>\n<script>\n  fee() ‹// yes›\n</script>\n',
  'Dockerfile': 'FROM node:22\n‹# rules›\nRUN echo "# no" > a\nENV FEE=550\n',
  'a.md': '# Shipping\n\n- one\n- two <!-- no -->\n\nThe fee is 550 yen.\n\n## Other\n\nmore\n'
}
function unmark(sample) {
  let text = '', open = false
  const remarks = new Set()
  for (const c of sample) if (c === '‹') open = true; else if (c === '›') open = false; else { if (open) remarks.add(text.length); text += c }
  return { text, remarks }
}
test('no sign of a quoted file becomes another one without a word about it, and a remark is told apart from what runs', () => {
  for (const [path, sample] of Object.entries(samples)) {
    const { text, remarks } = unmark(sample), { from, item } = quote(path, text, '550'), wrong = []
    for (let at = 0, line = 1; at < text.length; at++) {
      if (text[at] === '\n') { line++; continue }
      if (line === from || /\s/.test(text[at])) continue
      // The marks of a remark make it one. Without them it is something else.
      if (remarks.has(at) && !/[a-z]/i.test(text[at])) continue
      const now = text.slice(0, at) + (text[at] === 'q' ? 'z' : /\w/.test(text[at]) ? 'q' : text[at] === '~' ? '^' : '~') + text.slice(at + 1), found = look(path, item, now)
      if (!isTold(found) || (remarks.has(at) ? found.elsewhere !== 'remarks' : found.elsewhere === 'remarks')) wrong.push(`${text.split('\n')[line - 1]} (${line}): "${text[at]}" ${JSON.stringify(found)}`)
    }
    assert.deepEqual(wrong, [], path)
    // Blanks at the end are told as such, and never as a hidden value, whether the version that was quoted is at hand or not.
    for (const now of [text + '\n', text.trimEnd(), text.trimEnd() + ' \n']) for (const old of [undefined, text]) assert.equal(look(path, item, now, old).elsewhere, 'remarks', path)
  }
})

test('what looks like a remark, a blank or a matter of taste, and is none', () => {
  const told = ([path, text, word, from, to]) => { const now = text.replace(from, () => to); assert.notEqual(now, text, path); const { state, elsewhere } = look(path, quote(path, text, word).item, now, text); return elsewhere || state }, rows = [
    ['a.tsx', "export function Price({ value }) {\n  const style = 'currency'\n  audit(value)\n  log(value)\n  notify(value)\n  return format(value, 550)\n}\n", '550', "'currency'", "'percent'", 'around'], ['a.tsx', 'export const Price = ({ value }) => (\n  <FormattedNumber style="currency" value={value} />\n)\n\nexport const fee = 550\n', '550', '"currency"', '"percent"', 'code'],
    ['a.tsx', 'export const Price = ({ value }) => (\n  <p className="wide">{value}</p>\n)\n\nexport const fee = 550\n', '550', '"wide"', '"narrow"', 'remarks'], ['a.jsp', '<jsp:useBean id="cart" class="com.shop.Cart" />\n<p>\n  550\n</p>\n', '550', 'shop.Cart', 'shop.Bag', 'code'], ['a.html', '<p class="wide">\n  1\n</p>\n<p>\n  550\n</p>\n', '550', '"wide"', '"narrow"', 'remarks'], ['a.php', '<p class="wide">\n  1\n</p>\n<p>\n  550\n</p>\n', '550', '"wide"', '"narrow"', 'remarks'], ['a.js', 'let size = 1, className="wide"\nlog(1)\nlog(2)\nlog(3)\nconst fee = 550\n', '550', '"wide"', '"narrow"', 'code'],
    ['a.asp', '<!--#include file="fee.asp"-->\n<p>\n  550\n</p>\n', '550', 'fee.asp', 'tax.asp', 'code'], ['a.shtml', '<!--#include virtual="/fee.html" -->\n<p>\n  550\n</p>\n', '550', 'fee.html', 'tax.html', 'code'], ['a.html', '<!-- the fee -->\n<p>\n  550\n</p>\n', '550', 'the fee', 'the tax', 'remarks'],
    ['a.rb', '# frozen_string_literal: true\n\nclass Fee\n  LIMIT = 550\nend\n', '550', ': true', ': false', 'code'], ['a.rb', '# the limit: 5000\n\nclass Fee\n  LIMIT = 550\nend\n', '550', '5000', '6000', 'remarks'], ['a.py', '# -*- coding: cp932 -*-\nimport os\n\nFEE = 550\n', '550', 'cp932', 'utf-8', 'code'], ['a.py', '# hard coding: no\nimport os\n\nFEE = 550\n', '550', 'no', 'yes', 'remarks'],
    ['a.js', 'const a = b |\n  // why\n  c\nlog(1)\nlog(2)\nconst fee = 550\n', '550', 'why', 'how', 'remarks'], ['a.py', 'def f():\n    """How much\n\n    in yen\n    """\n    return 1\n\n\nFEE = 550\n', '550', 'in yen', 'in yen\n    or more', 'remarks'],
    ['a.yml', 'text: |\n  # Fees\n  free\nother: 1\nmore: 2\nfee: 550\n', '550', '# Fees', '# Rates', 'code'], ['a.yml', 'text: |\n  free\n\n  # Fees\nother: 1\nmore: 2\nfee: 550\n', '550', '# Fees', '# Rates', 'code'], ['a.yml', 'text: |\n  free\n# Fees\nother: 1\nmore: 2\nfee: 550\n', '550', '# Fees', '# Rates', 'remarks'],
    ['a.js', 'function a() {\n  log(1)\n}\n\nfunction b() {\n  return 550\n}\n', '550', '  log(1)', '\tlog(1)', 'remarks'], ['a.yml', '# Fees\ntext: 1\nother: 1\nmore: 2\nfee: 550\n', '550', '# Fees', '# Rates', 'remarks'], ['a.sh', 'curl \\\n  -d a=1 \\\n  http://x\n\nfee=550\n', '550', 'a=1 \\\n', 'a=1 \\ \n', 'code'], ['a.sh', 'cat <<EOF\n[ ]\nEOF\n\nfee=550\n', '550', '[ ]', '{ }', 'code'],
    ['a.py', 'MAIL = """To: a\n\nHello"""\nFEE = 550\n', '550', 'a\n\nHello', 'a\nHello', 'code'], ['makefile', 'fee:\n\techo 1\n\nall:\n\techo 550\n', '550', '\techo 1', '    echo 1', 'code'], ['a.tsv', 'x\ty\na\t\t1\nfee\t550\n', '550', 'a\t\t1', 'a\t1', 'code'], ['a.cs', 'class A {\n  void Log() {\n    Write();\n  }\n  int Fee() {\n    return 550;\n  }\n}\n', '550', '  }\n}\n', '  }\n', 'code']]
  assert.deepEqual(rows.map(told), rows.map(row => row[5]))
  // In the quoted line itself
  for (const [path, line, now] of [['a.sh', 'curl -d a=550 \\', 'curl -d a=550 \\ '], ['a.tsv', 'fee\t\t550', 'fee\t550'], ['a.tsv', 'fee\t550', 'fee 550']]) { const { state, note } = look(path, quote(path, line + '\nx\n', '550').item, now + '\nx\n', line + '\nx\n'); assert.deepEqual([state, note], ['changed', 'a blank that means something changed'], line) }
  assert.equal(look('a.js', quote('a.js', 'fee( 550 )\n', '550').item, 'fee(  550 )\n').state, 'spaces')
})

test('blanks count inside a text, and so does the kind of a blank', () => {
  const cs = 'class A {\n  string Clean(string name) {\n    Audit(name);\n    Log(name);\n    Notify(name);\n    var text = name.Replace("a b", "\u3000");\n    Check(text);\n    Run(text);\n    Save(text);\n    return text + 550;\n  }\n}\n'
  for (const [from, to, told] of [['"a b"', '"a  b"', 'around'], ['"\u3000"', '" "', 'around'], ['Audit(name);', 'Audit(name) ;', 'around'], ['    Audit', '     Audit', 'same']]) assert.equal(look('a.cs', quote('a.cs', cs, '550').item, cs.replace(from, to)).state, told, from)
  for (const [from, to] of [['a b', 'a  b'], ['\u3000', ' ']]) assert.equal(look('a.cs', quote('a.cs', cs, 'Replace').item, cs.replace(from, to)).state, 'changed')
  assert.equal(look('a.cs', quote('a.cs', cs, 'Replace').item, cs.replace('    var text', '    var  text')).state, 'spaces')
  // In a longer text the indentation is content: here it decides under which key a value stands.
  const tf = 'resource "x" "shop" {\n  name = "shop"\n  values = <<-EOT\n    shop:\n      name: a\n      fee:\n        amount: 550\n      memberFree: true\n  EOT\n}\n', moved = tf.replace('      memberFree', '        memberFree')
  for (const [word, state] of [['memberFree', 'changed'], ['name = "shop"', 'around']]) assert.equal(look('a.tf', quote('a.tf', tf, word).item, moved).state, state, word)
  const python = 'def fee():\n    a = 1\n    text = """\n    x\n      y\n    """\n    return 550\n'; assert.deepEqual(['    x\n      y', '  x\n    y', '    x\n     y'].map(rows => look('a.py', quote('a.py', python, '550').item, python.replace('    x\n      y', rows)).state), ['same', 'around', 'around'])
  const raw = '    string Fee() {\n        Audit();\n        var text = """\n            x\n              y\n            """;\n        return text + 550;\n    }\n', wide = look('a.cs', quote('a.cs', raw, '550').item, raw.replace(/^  /gm, '')), plain = raw.replace(/"""[^]*"""/, '"x"'), narrow = look('a.cs', quote('a.cs', plain, '550').item, plain.replace(/^  /gm, '')); assert.deepEqual([wide.state, narrow.state, narrow.elsewhere, narrow.note], ['around', 'spaces', 'remarks', undefined])
})

test('a long line that is quoted in part, and a line beside the quotation', () => {
  const line = '{ "a": 1, ' + Array.from({ length: 60 }, (_, i) => `"k${i}": ${i}`).join(', ') + ', "limit": 5000 }', item = { ...quote('a.json', line, 'k59').item, excerpt: line.slice(0, 200) + '…', cut: true }
  assert.deepEqual([look('a.json', item, line.replace('5000', '8000'), line).state, look('a.json', item, line.replace('"a": 1', '"a": 2'), line).state], ['around', 'changed']); assert.equal(look('a.json', item, line.replace('5000', '8000'), line).note, 'the line is long, and a part that is not shown changed')
  // At the end of a line that was not cut, the same sign is a part of the text.
  const note = 'Free from 5000…\n', own = quote('a.md', note, '5000').item; assert.deepEqual([note, 'Free from 5000 until May\n'].map(now => look('a.md', own, now).state), ['same', 'changed'])
  const ini = 'alpha = 1\nfee = 550\nbeta = 2\n', of = now => { const { state, note, elsewhere } = look('a.ini', quote('a.ini', ini, '550').item, now); return [state, note, elsewhere] }; assert.deepEqual([of(ini.replace('beta = 2', 'beta = 3')), of(ini + 'c = 1\n')], [['same', 'a line next to it changed', 'code'], ['same', undefined, 'code']])
})

test('a value that the ledger hides is compared with the version that was quoted, wherever it stands', () => {
  const word = ['s3cr', 'etValue'].join(''), next = ['0th3r', 'Value'].join(''), js = `const token = "${word}"\nfunction login(input) {\n  const password = "${word}"\n  audit(input)\n  log(input)\n  notify(input)\n  return input === password ? 550 : 0\n}\n`, { item } = quote('a.js', js, '550')
  const swap = (text, nth) => { let n = 0; return text.replaceAll(word, was => n++ === nth ? next : was) }, near = swap(js, 1), far = swap(js, 0), own = quote('a.js', js, 'const password').item
  assert.ok(!JSON.stringify([item, own]).includes(word))
  const of = found => [found.state, found.elsewhere, found.note]
  assert.deepEqual(of(look('a.js', item, near, js)), ['around', undefined, 'a hidden value in the same function or section changed'])
  assert.deepEqual(of(look('a.js', item, far, js)), ['same', 'hidden', undefined]); assert.deepEqual(of(look('a.js', own, near, js)), ['changed', undefined, 'a hidden value changed'])
  // Without that version, and with the seals of another machine, nobody can tell, and that is what the reader hears.
  const away = one => ({ ...one, seals: { unit: 'x:1', file: 'x:2' } }); assert.deepEqual([near, far, js].map(now => look('a.js', away(item), now).elsewhere), ['veiled', 'veiled', 'veiled']); assert.equal(look('a.js', item, js, js).elsewhere, undefined)
  // A remark that changed as well does not cover it up.
  const noted = '// a\n' + js, own2 = quote('a.js', noted, '550').item, also = nth => '// b\n' + swap(js, nth)
  assert.deepEqual(of(look('a.js', own2, also(1), noted)), ['around', undefined, 'a hidden value in the same function or section changed']); assert.deepEqual([look('a.js', own2, also(0), noted), look('a.js', own2, '// b\n' + js, noted), look('a.js', away(own2), also(0)), look('a.js', away(own2), '// b\n' + js)].map(found => found.elsewhere), ['hidden', 'remarks', 'remarks+veiled', 'remarks+veiled'])
  assert.deepEqual([look('a.js', away(item), near + 'audit(1)\n').elsewhere, look('a.js', item, near + 'audit(1)\n', js).state, look('a.js', item, far + 'audit(1)\n', js).elsewhere], ['code+veiled', 'around', 'code'])
  assert.equal(look('a.js', own, near).note, 'its hidden part cannot be compared'); assert.deepEqual(of(look('a.js', own, far, js)), ['same', 'hidden', undefined]); assert.equal(look('a.js', item, near).note, undefined)
  // An environment file is hidden as a whole, and four stars that somebody wrote hide nothing.
  assert.deepEqual(fileOf(['PIN=1234'], '.env'), fileOf(['PIN=5678'], '.env')); assert.notDeepEqual(fileOf(['PIN=1234'], '.env'), fileOf(['PIN_2=1234'], '.env')); assert.deepEqual([isVeiled(['PIN=1234'], '.env'), isVeiled(['PIN=****'], '.env'), isVeiled(['# a'], '.env'), isVeiled(['a ****'], 'a.md'), isVeiled(js.split('\n'), 'a.js')], [true, true, false, false, true])
  // In a text of YAML as well: no digest knows the value, and the version that was quoted does.
  const yaml = secret => `data:\n  conf: |\n    # keys\n    password = ${secret} # ours\n    limit = 5000\n  other: 1\n`; assert.deepEqual(fileOf(yaml(word).split('\n'), 'a.yml'), fileOf(yaml(next).split('\n'), 'a.yml')); assert.deepEqual(of(look('a.yml', quote('a.yml', yaml(word), '5000').item, yaml(next), yaml(word))), ['around', undefined, 'a hidden value in the same function or section changed']); assert.equal(look('a.yml', quote('a.yml', yaml(word), 'other').item, yaml(next), yaml(word)).elsewhere, 'hidden')
  const env = '# keys\nA=1\n\n# more\nB=2\nC=3\n', first = quote('.env', hideValues(env), 'A=').item; assert.deepEqual([env.replace('# more', '# other'), env.replace('B=2', 'B=4'), env.replace('B=2', 'D=2'), env + '\n'].map(now => look('.env', first, now, env).elsewhere), ['remarks', 'hidden', 'code', 'remarks'])
  // Another version of the plugin may hide more or read other lines. A file that is the same stays the same, and one that nobody can read is an error.
  const other = { ...item, unit: '6:000000000000', scope: '6:000000000000', rest: '6:0', whole: '6:0' }; assert.deepEqual(of(look('a.js', other, js, js)), ['same', undefined, undefined]); assert.throws(() => compare(item, 'a.js', Buffer.from([0x81, 0x00, 0xff, 0xfe, 0x00]), null), /decode|binary|text/)
  // Another encoding and other line ends hold the same words.
  const text = `// 送料の計算\nconst token = "${word}"\nconst fee = 550 // 円\n`, sjis = Buffer.from('2f2f20919797bf82cc8c768e5a0a', 'hex'), rest = Buffer.concat([Buffer.from(`const token = "${word}"\nconst fee = 550 // `), Buffer.from('897e0a', 'hex')]), old = Buffer.concat([sjis, rest]), kept = { ...quote('a.js', text, '550').item, encoding: 'shift_jis' }
  for (const now of [Buffer.from(text), Buffer.from(text.replaceAll('\n', '\r\n')), old]) assert.deepEqual(of(compare(kept, 'a.js', now, old)), ['same', undefined, undefined])
  assert.deepEqual(of(compare(kept, 'a.js', Buffer.from(swap(text, 0)), old)), ['same', 'hidden', undefined])
})

test('a mark inside a text begins no comment, so the quoted line stays what the program does', () => {
  for (const [path, line, word] of [['a.rb', 'puts "sum #{total} yen or more"', 'yen or more'], ['a.rb', "x = 'order #1 is free'", 'is free'], ['a.vb', `Dim sql = "WHERE kind = '1' AND total >= 5000"`, 'total >= 5000'], ['a.vbs', `sql = "SET x = 1 WHERE r = 'a' AND y = 5000"`, 'y = 5000'], ['a.sh', 'curl -d "order (#1) is free from 5000" http://x', 'free from 5000'], ['a.yml', 'name: "Deploy (#5000)"', '5000'], ['a.pl', r`print "Total: #5000 yen\n";`, '5000'], ['a.ex', 'def m(t), do: "total #{t} is free"', 'is free'], ['a.toml', 'color = "#5000ff"', '5000'], ['a.ps1', '$a = "x # 5000"', '5000'], ['a.py', 'cur.execute(\n    """SELECT 5000""")', '5000']])
    assert.equal(quote(path, line + '\n', word).item.nature, 'code', `${path}: ${line}`)
  for (const [path, line, word] of [['a.rb', 'x = "a" # is free', 'is free'], ['a.vb', `Dim a = "b" ' is free`, 'is free'], ['a.sh', 'a="b" # is free', 'is free'], ['a.yml', "a: 'b' # is free", 'is free']]) assert.equal(quote(path, line + '\n', word).item.nature, 'comment', `${path}: ${line}`)
})

test('what looks like a comment and gives an order is no comment', () => {
  for (const [path, text, silent] of [['a.go', '//go:embed a.json\n// +build x\n// yes\n//go:generate y', [2]], ['a.c', '#pragma omp parallel\n// yes\n#pragma once', [1]], ['my.cnf', '!include x\n# yes\n; yes', [1, 2]], ['a.properties', '! yes\n# yes\na=b', [0, 1]],
    ['a.py', 'x = f(\n  """no""",\n  a,\n  """no"""\n)\n"""yes"""\ny = {\n  "a":\n    """no"""\n}\nreturn """no"""\ndef f(a):\n  """yes"""', [5, 12]], ['a.py', "def f():\n\n  'yes'\n  'no'", [2]], ['a.js', 'f() { /* a */\n{ /* yes */ }\n  {/* yes */}\n} catch (e) { /* a\n yes */', [1, 2, 4]]]) assert.deepEqual([...commentsIn(path, text.split('\n'))], silent, path)
  // What is left of a line tells where a slash divides, and a bracket before a comment belongs to the block that it begins.
  const bare = (path, ...lines) => partsOf(path, lines).bare; assert.deepEqual(bare('a.js', 'const x = total', '', '  // half', '  / 2 // yes', 'run()'), ['const x = total', '', '  ', '  x 2 ', 'run()'])
  assert.deepEqual([bare('a.jsx', '{/* a', '*/} b'), bare('a.js', 'f() { /* open', 'b'), bare('a.py', 'a = """open', 'b'), bare('a.js', 'a = `${b({ /* c */ d })}`')], [['', ' b'], ['f() { /* open', 'b'], ['a = ""', 'b'], ['a = """"b({  d })""']])
  const [first] = partsOf('a.js', ['log(`${names.join(", ")}`)']).bare; assert.equal(first, 'log(""""names.join("")"")')
})
