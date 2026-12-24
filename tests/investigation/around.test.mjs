// Whoever quotes one line of a function, a statement or an entry of data relies on its other lines. Change each of them and see that it is told.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { commentsIn } from '../../plugins/investigation/references/scripts/ledger/comments.mjs'
import { scopeOf } from '../../plugins/investigation/references/scripts/ledger/outline.mjs'
import { compare, describe } from '../../plugins/investigation/references/scripts/ledger/place.mjs'

const letters = line => (line.match(/[\p{L}\p{N}]/gu) ?? []).length
const quoted = (path, lines, i) => { const range = [i + 1, i + 1]; return now => compare({ lines: range, excerpt: lines[i], ...describe(path, lines, lines, range, lines[i]) }, path, Buffer.from(now.join('\n')), null).state }
// The lines between « and » belong together. A number or a name in the line becomes another one.
const other = line => line.replace(/(\d+)(?!.*\d)|([\p{L}_]{2,})(?!.*[\p{L}_]{2})/u, word => word + (/^\d/.test(word) ? '7' : 'X'))
const unnoticed = state => ['same', 'moved', 'spaces'].includes(state)
function sweep(path, text) {
  const marked = text.split('\n'), lines = marked.map(line => line.replace(/[«»]/g, '')), from = marked.findIndex(line => line.includes('«')), to = marked.findIndex(line => line.includes('»'))
  const silent = commentsIn(path, lines), says = i => letters(lines[i]) >= 3 && !silent.has(i) && !/^\s*end\b/i.test(lines[i]), missed = []
  let far = 0
  for (let i = from; i <= to; i++) {
    if (!says(i)) continue
    const now = quoted(path, lines, i)
    for (let k = from; k <= to; k++) if (k !== i && says(k)) for (const [how, text] of [['change', lines.with(k, other(lines[k]))], ['delete', lines.toSpliced(k, 1)]]) if (unnoticed(now(text))) missed.push(`${how} "${lines[k].trim()}" while "${lines[i].trim()}" is quoted`)
    // Another function is no reason to read this one again.
    for (let k = to + 1; k < lines.length; k++) if (says(k) && !/^delimiter/i.test(lines[k]) && !unnoticed(now(lines.with(k, other(lines[k]))))) far++
  }
  assert.deepEqual(missed, [], path); assert.equal(far, 0, `${path}: something outside is held against it`)
}

const body = '  const limit = 5000\n  audit(total)\n  notify(total)\n  log(total)\n  if (member) {\n    return 0\n  }\n  return total >= limit ? 0 : 550\n'
test('no line of the same function changes unnoticed, however the function is written', () => {
  for (const [head, tail] of [['export default function Cart({ member, total }) {', '}'], ['export default async function handler(member, total) {', '}'], ['export default async (member, total) => {', '}'], ['export default memo(function Cart({ member, total }) {', '})'], ['module.exports = function fee(member, total) {', '}'], ['module.exports = async (member, total) => {', '}'], ['exports.fee = function (member, total) {', '}'],
    ['export const Cart: FC<Props> = ({ member, total }) => {', '}'], ["app.get('/fee', (member, total) => {", '})'], ["$('#buy').on('click', function (member, total) {", '})'], ["document.addEventListener('submit', (member, total) => {", '})'], ["it('is free', () => {", '})'], ['async function fee(member, total) {', '}']]) sweep('a.tsx', `import { x } from 'y'\n\n«${head}\n${body}${tail}»\n\nfunction next(value) {\n  return value\n}\n`)
  const method = (head, inner = '            var limit = 5000;\n            Audit(total);\n            Notify(total);\n            return total >= limit ? 0m : 550m;') => `namespace Shop\n{\n    public class Shipping\n    {\n«${head}\n        {\n${inner}\n        }»\n\n        public decimal Next(decimal value)\n        {\n            return value;\n        }\n    }\n}\n`
  for (const head of ['        public decimal Fee(decimal total)', '        public object Convert(object total, Type type)', '        [Authorize(Roles = "Admin")]\n        public decimal Fee(decimal total)', '        public override async Task<object> Run(object total)']) { sweep('a.cs', method(head)); sweep('A.java', method(head)) }
  sweep('a.py', 'app = App()\n\n\n«@app.get(\n    "/fee",\n    response_model=Fee,\n)\ndef fee(total):\n    limit = 5000\n    audit(total)\n    notify(total)\n    return 0 if total >= limit else 550»\n\n\ndef next(value):\n    return value\n')
  sweep('a.c', '«struct fee *fee_of(int total) {\n    int limit = 5000;\n    audit(total);\n    notify(total);\n    log(total);\n    return total >= limit ? none() : some(550);\n}»\n\nint next(int value) {\n    return value;\n}\n')
  sweep('a.rb', 'class Shipping\n«  def fee(total)\n    limit = 5000\n    audit(total)\n    notify(total)\n    log(total)\n    total >= limit ? 0 : 550\n  end»\n\n  def next(value)\n    value\n  end\nend\n')
})

// [path, text, a word of the quoted line, what becomes something else, what it becomes]. With the version that was quoted at hand.
const states = rows => rows.map(([path, text, word, from, to]) => {
  const lines = text.split('\n'), i = lines.findIndex(line => line.includes(word)), now = text.replace(from, () => to); assert.ok(i >= 0 && now !== text, `${path}: ${word}, ${from}`)
  return compare({ lines: [i + 1, i + 1], excerpt: lines[i], ...describe(path, lines, lines, [i + 1, i + 1], lines[i]) }, path, Buffer.from(now), Buffer.from(text)).state
})
const every = (rows, state) => assert.deepEqual(states(rows), rows.map(() => state), rows.map(([path, , word]) => path + ' ' + word).join(', '))

test('a function that takes its parameters apart is one function, from the first of them to its end', () => {
  const params = '  total,\n  limit = 5000,\n  member,\n', next = '\n\nexport function next(value) {\n  return value + 1\n}\n'
  for (const [head, middle, tail] of [['export function Fee({', '}: Props) {', '}'], ['export async function fee({', '}: P): Promise<number> {', '}'], ['export const fee = ({', '}) => {', '}'], ['export const Fee: React.FC<Props> = ({', '}) => {', '}'], ['export const Fee = memo(function Fee({', '}: Props) {', '})'], ['export const Fee = forwardRef<A, B>(({', '}, ref) => {', '})'],
    ['export default iterate(({', '}) => {', '})'], ['module.exports = function ({', '} = {}) {', '}'], ['function fee([', ']) {', '}'], ['function fee({', '})\n{', '}']]) sweep('a.tsx', `«${head}\n${params}${middle}\n${body}${tail}»${next}`)
  sweep('a.ts', `class Shipping {\n«  fee({\n${params.replace(/^/gm, '  ').trimEnd()}\n  }: P) {\n${body.replace(/^/gm, '  ').trimEnd()}\n  }»\n\n  replaceAll(value) {\n    return value\n  }\n}\n`)
  // Other heads that go over several lines, whatever the last of them begins with.
  sweep('a.js', `class Diff {\n«  fee(total, member,\n  // all of them\n  options = {}) {\n${body.replace(/^/gm, '  ').trimEnd()}\n  }»\n\n  next(value) {\n    return value\n  }\n}\n`)
  sweep('a.cs', 'class Shop\n{\n«    private Task Fee(Writer writer, string total,\n        bool[] flags, Client client)\n    {\n        Task task = writer.Write(total);\n        Audit(client);\n        return Done(task, flags);\n    }»\n\n    private int Next(int value)\n    {\n        return value;\n    }\n}\n')
  // The first line of the file, and more than one line that stands no deeper than it
  sweep('a.js', `«function fee(total,\nmember,\noptions = {}) {\n${body}}»${next}`)
  // A blank line parts nothing.
  sweep('a.js', `class Shipping {\n«  fee(total, member) {\n    const limit = 5000\n\n    audit(total)\n    notify(total)\n\n    if (member) {\n\n      return 0\n    }\n\n    return total >= limit ? 0 : 550\n  }»\n\n  next(value) {\n    return value\n  }\n}\n`)
  // A method that is called like a word of go.mod, and one that hands out its values one by one
  sweep('a.js', 'class Prefix {\n«  replace(text, prefix) {\n    if (prefix === "moz") {\n      return text.concat("available")\n    }\n    return text.concat("stretch")\n  }»\n\n  *parts(value) {\n    yield value\n  }\n}\n')
  sweep('a.js', 'class Lexer {\n«  *parse(source) {\n    const limit = 5000\n    yield* this.count(limit)\n    yield* this.spaces(source)\n  }»\n\n  *parts(value) {\n    yield value\n  }\n}\n')
  // One that hands back an object or a list
  for (const [open, close] of [['({', '})'], ['createKey({', '})'], ['[', ']']]) sweep('a.js', `«const options = (total, member) => ${open}\n  limit: member ? 0 : 5000,\n  fee: total,\n  name: member.name\n${close}»\n\nconst next = value => value\n`)
  // Options that stand before a function belong to a call, and so does a whole module that another function gets.
  every([['a.js', 'route({\n  limit: 5000,\n  path: "/fee"\n}, () => {\n  audit(1)\n  send(2)\n})\n', 'limit', 'send(2)', 'send(3)'], ['a.js', 'route({\n  limit: 5000,\n  path: "/fee"\n}, function ()\n{\n  audit(1)\n  send(2)\n})\n', 'limit', 'send(2)', 'send(3)'], ['a.js', 'export const useCart = create((set) => ({\n  limit: 5000,\n  add: item => set(item),\n  clear: () => set([])\n}))\n', 'limit', 'set([])', 'set(null)']], 'same')
  // The whole condition above a block counts, and not another block inside of it.
  every([['a.js', 'try {\n  use(5000)\n  audit(1)\n  log(2)\n  send(3)\n} catch (e) {\n}\n', '5000', 'send(3)', 'send(4)'], ['a.js', 'if (total >= 5000 &&\n    isMember(user)) {\n  use(1)\n  audit(2)\n}\n', 'use(1)', 'isMember(user)', 'isGuest(user)'], ['a.js', 'if (total >= 5000 &&\n    known({\n      user\n    }) &&\n    open) {\n  use(1)\n  audit(2)\n}\n', 'use(1)', 'open)', 'closed)']], 'around')
})

test('a line without words can say something as well', () => {
  const react = end => `export function Cart({ user }) {\n  useEffect(() => {\n    fetch('/cart?user=' + user)\n      .then(setItems)\n  ${end}\n  return null\n}\n`
  every([['a.tsx', react('}, [])'), 'fetch(', '}, [])', '})'], ['a.tsx', react('})'), 'fetch(', '  })\n', '  }, [])\n'], ['a.js', 'const conf = function () {\n  const limit = 5000\n  return { limit }\n}\n\nuse(conf)\n', '5000', '}\n\nuse', '}()\n\nuse'], ['a.js', 'function load(names) {\n  const all = names ||\n    []\n  return all\n}\n', 'return all', '[]', '{}'],
    ['a.py', 'def fee(total):\n    limit = max(\n        5000,\n        total,\n    )\n    rate = 550\n    return limit\n', '550', '    )\n    rate', '    ),\n    rate'], ['a.c', 'int run(void) {\n  int fee = 550;\n  while (wait())\n    ;\n  charge(fee);\n}\n', '550', '    ;\n', '']], 'around')
  // A semicolon behind a call is a matter of taste, and so is a comma behind the last entry of a list.
  every([['a.js', 'function fee() {\n  audit(\n    1,\n    2\n  )\n  log(1)\n  notify(1)\n  tell(1)\n  return 550\n}\n', '550', '  )\n  log', '  );\n  log'], ['a.py', 'def fee():\n    audit([\n        (\n            1\n        )\n    ])\n    log(1)\n    notify(1)\n    tell(1)\n    return 550\n', '550', '        )\n    ])', '        ),\n    ])']], 'same')
})

test('a statement of SQL is one piece, and a script brings its variables along', () => {
  const next = '\n\nSELECT name\nFROM other;\n'
  for (const text of ['«SELECT o.id,\n       o.total\nFROM orders o\nINNER JOIN members m ON m.id = o.member_id\nWHERE o.total >= 5000\n  AND o.deleted = 0\nORDER BY o.id;»', "«UPDATE customer\nSET rank = 'gold'\nWHERE total >= 50000\n  AND deleted = 0;»", '«WITH paid AS (\n  SELECT id, total\n  FROM orders\n  WHERE paid = 1\n)\n\nSELECT id\nFROM paid\nWHERE total >= 5000;»', '«CREATE TABLE fees (\n  id INT NOT NULL,\n  amount INT NOT NULL,\n  region INT NOT NULL\n);»',
    'DELIMITER $$\n«CREATE DEFINER=`root`@`localhost` PROCEDURE `fee`(IN total INT)\nBEGIN\n    DECLARE v_limit INT DEFAULT 5000;\n    INSERT INTO log VALUES (1);\n    INSERT INTO audit VALUES (1);\n    SELECT IF(total >= v_limit, 0, 550);\nEND$$»\nDELIMITER ;']) sweep('a.sql', 'SELECT now();\n\n' + text + next)
  // Nobody writes semicolons here. The limit stands in another statement of the same batch.
  const script = 'DECLARE @limit INT = 5000\nDECLARE @other INT = 1\n\nSELECT IIF(total >= @limit, 0, 550)\nFROM orders\nGO\n\nSELECT @other\nGO\n', lines = script.split('\n'), now = quoted('a.sql', lines, 3)
  assert.deepEqual([now(lines.with(0, 'DECLARE @limit INT = 9000')), now(lines.with(4, 'FROM orders_old')), now(lines.with(1, 'DECLARE @other INT = 2')), now(lines.with(7, 'SELECT 1'))], ['around', 'around', 'same', 'same'])
  // The same name in another batch is another variable, and what follows "GO" is no part of the routine before it.
  const batches = 'DECLARE @limit INT = 1\nGO\nCREATE PROCEDURE Fee AS\nSELECT 550\nGO\nDECLARE @limit INT = 5000\n\n-- old;\nUPDATE fees\nSET amount = @limit\nWHERE region = 1\nGO\n'.split('\n'), update = quoted('a.sql', batches, 9)
  assert.deepEqual([[0, 'DECLARE @limit INT = 2'], [3, 'SELECT 0'], [5, 'DECLARE @limit INT = 9000'], [10, 'WHERE region = 2']].map(([i, line]) => update(batches.with(i, line))), ['same', 'same', 'around', 'around'])
  const routine = quoted('a.sql', batches, 3); assert.deepEqual([routine(batches.with(10, 'WHERE region = 2')), routine(batches.with(2, 'CREATE PROCEDURE Fee_old AS'))], ['same', 'around'])
  // One row says nothing about another, but the statement around the rows does.
  const seed = "-- the fees\n\nINSERT INTO fees (region, amount) VALUES\n  ('a', 1),\n  ('b', 550),\n  ('c', 3)\nON CONFLICT DO NOTHING;\n".split('\n'), row = quoted('a.sql', seed, 4)
  assert.deepEqual([row(seed.with(3, "  ('a', 2),")), row(seed.with(2, 'INSERT INTO fees_old (region, amount) VALUES')), row(seed.with(6, 'ON CONFLICT DO UPDATE SET amount = 0;'))].map(state => state === 'around'), [false, true, true])
})

test('an entry of data is known by its other fields, and an object of Kubernetes by its name', () => {
  sweep('fees.json', '{\n  "fees": [\n    {\n      "region": "tokyo",\n      "amount": 1\n    },\n«    {\n      "region": "okinawa",\n      "carrier": "a",\n      "note": "x",\n      "amount": 1200\n    }»\n  ],\n  "zone": 5\n}\n')
  // The braces around a whole file make no entry of it.
  const flat = '{\n  "version": "1.0.0",\n  "limit": 5000,\n  "enabled": true\n}'.split('\n'), limit = quoted('settings.json', flat, 2); assert.deepEqual([limit(flat.with(1, '  "version": "1.0.1",')), limit(flat.with(3, '  "enabled": false'))], ['same', 'around'])
  sweep('ci.yml', 'jobs:\n  deploy:\n    steps:\n      - name: Setup\n        uses: a@v4\n«      - name: Deploy\n        env:\n          TARGET: production\n          LEVEL: info\n        run: ./deploy.sh»\n  next:\n    runs-on: x\n')
  const k8s = 'apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: shop\n  labels:\n    app: shop\n  namespace: production\ndata:\n  LEVEL: "info"\n  FREE_LIMIT: "5000"\n---\nkind: ConfigMap\nmetadata:\n  name: other\n'.split('\n'), now = quoted('k8s/a.yaml', k8s, 9)
  assert.deepEqual([[3, '  name: old-shop'], [6, '  namespace: staging'], [1, 'kind: Secret'], [5, '    app: x'], [8, '  LEVEL: "debug"'], [13, '  name: next']].map(([i, line]) => now(k8s.with(i, line))), ['around', 'around', 'around', 'same', 'same', 'same'])
  const second = quoted('k8s/a.yaml', k8s, 11); assert.deepEqual([second(k8s.with(3, '  name: old-shop')), second(k8s.with(13, '  name: next'))], ['same', 'around'])
  // Of a long entry only its own fields count.
  const long = ['steps:', '  - run: ./deploy.sh', '    env:', ...Array.from({ length: 45 }, (_, i) => `      V${i}: "a"`), '    shell: bash'], step = quoted('ci.yml', long, 1)
  assert.deepEqual([step(long.with(20, '      V17: "b"')), step(long.with(long.length - 1, '    shell: sh'))], ['same', 'around'])
  // Of the entry around it only the name counts, or else every new image would ask for another look.
  const pod = 'containers:\n  - image: shop:1\n    name: shop\n    env:\n      - name: FREE_LIMIT\n        value: "5000"\n      - name: LEVEL\n        value: "info"\n'.split('\n'), value = quoted('a.yaml', pod, 5)
  assert.deepEqual([[4, '      - name: OLD_LIMIT'], [2, '    name: old'], [1, '  - image: shop:2'], [7, '        value: "debug"']].map(([i, line]) => value(pod.with(i, line))), ['around', 'around', 'same', 'same'])
  const site = 'server {\n  listen 80;\n  server_name shop.example.com;\n  access_log a;\n  location /fee {\n    proxy_pass http://app:5000;\n  }\n}\n'.split('\n'), pass = quoted('site.conf', site, 5)
  assert.deepEqual([[2, '  server_name old.example.com;'], [3, '  access_log b;']].map(([i, line]) => pass(site.with(i, line))), ['around', 'same'])
})

test('another method of a type is not held against the quoted one, whatever the type is called', () => {
  for (const [path, head] of [['a.cs', 'public class 送料計算'], ['a.cs', 'public readonly struct Shipping'], ['a.cs', 'public sealed record Shipping(int Limit)'], ['a.php', 'final readonly class Shipping'], ['A.java', 'public non-sealed class Shipping extends Base'], ['a.kt', 'inner class Shipping'], ['a.kt', 'data class Shipping(val a: Int)'], ['a.kt', 'companion object'], ['a.kt', 'object Shipping : Base(1)'], ['a.ts', '@Injectable() export class Shipping'], ['a.ts', 'export default class Shipping extends Base'], ['a.ts', 'export default'], ['a.js', 'module.exports ='], ['a.js', '$(function ()'], ['a.js', '(function ($)'], ['a.js', "document.addEventListener('DOMContentLoaded', () =>"], ['a.rs', 'impl Fee for Shipping'], ['a.swift', 'extension Shipping: Fee'], ['a.vb', 'Public Class 受注入力']]) {
    const lines = `${head} {\n    int Fee(int total) {\n        return total >= 5000 ? 0 : 550\n    }\n\n    int Points(int total) {\n        return total / 100\n    }\n}`.split('\n'), now = quoted(path, lines, 2)
    assert.deepEqual([now(lines.with(6, '        return total / 50')), now(lines.with(1, '    int Fee(int sum) {'))], ['same', 'around'], `${path}: ${head}`)
    // Whoever quotes the head of the type speaks about the type, and not about each of its methods.
    assert.equal(quoted(path, lines, 0)(lines.with(6, '        return total / 50')), 'same', `${path}: ${head}`)
  }
})

// Quote the line with `word`, put `to` in the place of `from`, and look at the quotation again.
function after(path, text, word, from, to) {
  const lines = text.split('\n'), at = lines.findIndex(line => line.includes(word)), range = [at + 1, at + 1]
  assert.ok(at >= 0 && text.includes(from), `${path}: ${word} ${from}`)
  return compare({ lines: range, excerpt: lines[at], ...describe(path, lines, lines, range, lines[at]) }, path, Buffer.from(text.replace(from, () => to)), null)
}
const all = (rows, state) => { for (const row of rows) { const found = after(...row); assert.equal(found.state, state, `${row[0]}: "${row[3].trim()}" -> "${row[4].trim()}" ${JSON.stringify(found)}`) } }
const said = '    audit(total);\n    log(total);\n    notify(total);\n'

test('a statement that leaves its block is told, although no word changed', () => {
  const c = 'class A\n{\n    int Fee(int total, bool member)\n    {\n        var rate = 1;\n        if (member)\n        {\n            Audit(total);\n            rate = 0;\n        }\n        Log(total);\n        Notify(total);\n        Record(total);\n        return 550 * rate;\n    }\n}\n'
  all([
    ['a.cs', c, '550', '            rate = 0;\n        }\n', '        }\n        rate = 0;\n'], ['a.cs', c, '550', '            rate = 0;\n        }\n', '        }\n            rate = 0;\n'], ['a.cs', c.replace('        if (member)\n        {', '        if (member) {'), '550', '            rate = 0;\n        }\n', '        }\n        rate = 0;\n'],
    ['a.cs', c, '550', '        {\n            Audit(total);\n', '            Audit(total);\n        {\n'],
    // Without the braces only the first statement still depends on the condition.
    ['a.cs', c, '550', '        {\n            Audit(total);\n            rate = 0;\n        }\n', '            Audit(total);\n            rate = 0;\n'],
    ['a.go', `func Fee(total int, member bool) int {\n\trate := 1\n\tif member {\n\t\taudit(total)\n\t\trate = 0\n\t}\n${said.replaceAll('    ', '\t').replaceAll(';', '')}\treturn 550 * rate\n}\n`, '550', '\t\trate = 0\n\t}\n', '\t}\n\trate = 0\n'],
    ['a.py', `def fee(total, member):\n    rate = 1\n    if member:\n        audit(total)\n        rate = 0\n${said.replaceAll(';', '')}    return 550 * rate\n`, '550', '        rate = 0\n', '    rate = 0\n'],
    ['a.sql', 'SELECT id\nFROM orders\nWHERE paid = 1\n  AND (\n    member = 1\n    OR total >= 5000\n  )\n  AND deleted = 0;\n', 'total >= 5000', '  )\n  AND deleted = 0;\n', '    AND deleted = 0\n  );\n'],
    ['a.cs', 'class A {\n  bool Free(int total, bool member) {\n    return total >= 5000\n      ||\n      member;\n  }\n}\n', 'total >= 5000', '||', '&&']
  ], 'around')
  // Another width of the indentation is no other meaning.
  const wide = after('a.cs', c, '550', c, c.replaceAll('    ', '  ')); assert.deepEqual([wide.state, wide.elsewhere], ['spaces', 'remarks'])
})

test('a head that goes over several lines counts as a whole', () => {
  const py = `@requires_role("admin")\ndef fee(\n    total: int,\n    limit: int = 5000,\n) -> int:\n    if total >= limit:\n        return 0\n${said.replaceAll(';', '')}    return 550\n\n\ndef other() -> int:\n    return 1\n`
  const ts = `export function fee(\n  total: number,\n  limit = 5000,\n): number {\n  if (total >= limit) return 0\n${said.replaceAll('    ', '  ')}  return 550\n}\n`, props = `export const Cart = ({\n  total,\n  limit = 5000,\n}: Props) => {\n${said.replaceAll('    ', '  ')}  return total >= limit ? 0 : 550\n}\n`
  const when = 'export function checkout(total: number) {\n  start(total)\n}\nif (\n  false &&\n  region === "tokyo"\n) {\n  audit()\n  log()\n  notify()\n  run(legacyFee)\n}\n', cs = `class A\n{\n    int Fee(int total)\n    {\n        if (total > 0 &&\n            member)\n        {\n            return 550;\n        }\n        return 0;\n    }\n}\n`
  all([['a.py', py, 'return 550', 'limit: int = 5000', 'limit: int = 8000'], ['a.py', py, 'return 550', '@requires_role("admin")\n', ''], ['a.py', py, 'return 550', 'def fee(', 'def old_fee('], ['a.py', py, 'limit: int', 'return 550', 'return 600'], ['a.ts', ts, 'return 550', 'limit = 5000', 'limit = 8000'], ['a.ts', ts, 'return 550', 'function fee(', 'function oldFee('],
    ['a.tsx', props, '550', 'limit = 5000', 'limit = 8000'], ['a.ts', when, 'legacyFee', 'false &&', 'enabled &&'], ['a.cs', cs, '550', 'member)', 'guest)']], 'around')
  assert.equal(after('a.py', py, 'return 550', 'return 1', 'return 2').state, 'same')
  // What a search has found is ruled out because of such a head as well.
  const scope = (text, word, path = 'a.ts') => { const lines = text.split('\n'); return scopeOf(lines, lines.findIndex(line => line.includes(word)) + 1, path) }
  assert.notEqual(scope(when, 'legacyFee'), scope(when.replace('false &&', 'enabled &&'), 'legacyFee')); assert.notEqual(scope(ts, 'return 550'), scope(ts.replace('fee(', 'oldFee('), 'return 550'))
})

test('what stands at the left edge on purpose hides nothing', () => {
  const inside = (open, text, close) => `class A\n{\n    int Fee(int total, bool member)\n    {\n        var limit = 5000;\n        ${open}\n${text}\n${close}\n${said.replaceAll('    ', '        ')}        return total >= limit ? 0 : 550;\n    }\n}\n`
  all([['a.cs', inside('Start();', '#if DEBUG\n        Trace(total);', '#endif'), '550', '5000', '8000'], ['a.cs', inside('var sql = @"', 'SELECT fee\nFROM fees', 'WHERE region = 1";'), '550', '5000', '8000'], ['a.cs', inside('goto end;', '        Trace(total);', 'end:'), '550', '5000', '8000'],
    ['a.php', `<?php\nfunction fee($total)\n{\n    $limit = 5000;\n    $sql = <<<SQL\nSELECT (\nSQL;\n${said}    return $total >= $limit ? 0 : 550;\n}\n`, '550', '5000', '8000'], ['a.py', `def fee(total):\n    limit = 5000\n    sql = """\nSELECT fee\n"""\n${said.replaceAll(';', '')}    return 0 if total >= limit else 550\n`, '550', 'limit = 5000', 'limit = 8000'],
    ['a.ts', `export async function fee(total: number) {\n  const limit = 5000\n  const rows = await db.query(\`\nSELECT fee\n\`)\n${said.replaceAll('    ', '  ')}  return total >= limit ? 0 : 550\n}\n`, '550', '5000', '8000'], ['a.cpp', 'class Shipping {\npublic:\n    int fee(int total) {\n        return total >= 5000 ? 0 : 550;\n    }\n};\n', '550', 'class Shipping', 'class OldShipping'],
    // No indentation at all, or one line without it: the brackets tell what holds a line.
    ['a.cs', 'class A {\nint Fee(int total) {\nvar limit = 5000;\nAudit();\nLog();\nNotify();\nreturn total >= limit ? 0 : 550;\n}\n}\n', '550', '5000', '8000'], ['a.js', `function fee(total) {\n  const limit = 5000\nlog(total)\n${said.replaceAll('    ', '  ')}  return total >= limit ? 0 : 550\n}\n`, '550', '5000', '8000']], 'around')
  assert.equal(after('a.cpp', 'class Shipping {\npublic:\n    int fee(int total) {\n        return 550;\n    }\n\n    int points(int total) {\n        return total / 100;\n    }\n};\n', '550', 'total / 100', 'total / 50').state, 'same')
})

test('a condition counts wherever it is written', () => {
  const vue = '<template>\n  <div>\n    <p\n      v-if="member"\n      class="x"\n      :key="a"\n    >\n      free\n    </p>\n    <p\n      v-else\n    >\n      550\n    </p>\n  </div>\n</template>\n', branch = (yes, no, end) => `<div>\n  ${yes}\n    <p>0</p>\n  ${no}\n    <p>x</p>\n    <p>y</p>\n    <p>550</p>\n  ${end}\n</div>\n`
  all([['a.vue', vue, 'free', 'v-if="member"', 'v-if="gold"'], ['a.vue', vue, '550', 'v-if="member"', 'v-if="gold"'],
    ['.gitlab-ci.yml', 'deploy:\n  stage: deploy\n  rules:\n    - if: $CI_COMMIT_BRANCH == "main"\n      when: manual\n  variables:\n    A: "1"\n  script:\n    - ./deploy.sh\n', 'deploy.sh', '"main"', '"develop"'], ['.github/workflows/d.yml', 'on:\n  push:\n    branches: [main]\njobs:\n  deploy:\n    steps:\n      - run: a\n      - run: ./deploy.sh\n', 'deploy.sh', '[main]', '[main, develop]'],
    ['compose.yml', 'services:\n  shop:\n    profiles:\n    - production\n    image: shop:1\n    environment:\n      FREE_LIMIT: "5000"\n', 'FREE_LIMIT', '- production', '- debug'], ['site.yml', '- hosts: web\n  tasks:\n    - block:\n        - name: Set limit\n          lineinfile:\n            line: "limit=5000"\n      when: env == "production"\n', '5000', '"production"', '"demo"'],
    ['application.yml', 'spring:\n  config:\n    activate:\n      on-profile: production\nshop:\n  a: 1\n  limit: 5000\n---\nshop:\n  limit: 0\n', '5000', 'production', 'demo'],
    ['a.jsp', branch('<c:when test="${member}">', '</c:when>\n  <c:otherwise>', '</c:otherwise>'), '550', '${member}', '${gold}'], ['a.phtml', branch('<?php if ($member): ?>', '<?php else: ?>', '<?php endif; ?>'), '550', '$member', '$gold'], ['a.html', branch('@if (member) {', '} @else {', '}'), '550', 'member', 'gold'], ['a.html.erb', branch('<% if member %>', '<% else %>', '<% end %>'), '550', 'member', 'gold'],
    ['a.liquid', '{% if customer.member %}\n<p>a</p>\n<p>b</p>\n<p>c</p>\n<p>free</p>\n{% endif %}\n', 'free', 'customer.member', 'customer.gold'], ['a.svelte', '{#if member}\n<p>a</p>\n<p>b</p>\n<p>c</p>\n<p>free</p>\n{/if}\n', 'free', 'member', 'gold'], ['a.hbs', '{{#if member}}\n<p>a</p>\n{{else}}\n<p>b</p>\n<p>c</p>\n<p>d</p>\n<p>550</p>\n{{/if}}\n', '550', 'member', 'gold'],
    ['a.sql', 'DECLARE @fee INT;\nIF @member = 1\nBEGIN\n    SET @a = 1;\n    SET @b = 2;\n    SET @c = 3;\n    SET @fee = 0;\nEND\nELSE\nBEGIN\n    SET @a = 2;\n    SET @b = 3;\n    SET @c = 4;\n    SET @fee = 550;\nEND\n', '@fee = 0', '@member = 1', '@member = 0'], ['a.sql', 'IF @member = 1\nBEGIN\n    SET @a = 1;\nEND\nELSE\nBEGIN\n    SET @b = 3;\n    SET @c = 4;\n    SET @d = 5;\n    SET @fee = 550;\nEND\n', '550', '@member = 1', '@member = 0'],
    ['Makefile', 'ifeq ($(ENV),prod)\ndeploy:\n\ta\n\tb\n\tc\n\t./deploy.sh\nendif\n', 'deploy.sh', '$(ENV),prod', '$(ENV),test'], ['a.vb', 'Public Class A\n    <Authorize(Roles:="Admin")>\n    Public Function Fee(total As Decimal) As Decimal\n        Audit(total)\n        Log(total)\n        Notify(total)\n        Return 550\n    End Function\nEnd Class\n', '550', '    <Authorize(Roles:="Admin")>\n', '']], 'around')
  // A script that is only named holds nothing of the page.
  const page = '<html>\n<head>\n  <script src="a.js"></script>\n</head>\n<body>\n  <p>550</p>\n  <p>a</p>\n  <p>b</p>\n  <p>c</p>\n  <p>other</p>\n</body>\n</html>\n'; assert.equal(after('a.html', page, '550', 'other', 'new').state, 'same')
  // A block that was closed before a line says nothing about it.
  assert.equal(after('a.liquid', '{% if a %}\n<p>x</p>\n{% endif %}\n<p>b</p>\n<p>c</p>\n<p>d</p>\n<p>free</p>\n', 'free', '{% if a %}', '{% if b %}').state, 'same')
})

test('what belongs together in a document, a list and an element is known', () => {
  const rest = '\n\nOne.\n\nTwo.\n\nThree.\n\nMembers are free.\n', section = (head, next) => `${head}\n\nThe fee is 550 yen.${rest}\n${next}\n\nMore.\n`, statement = '<mapper>\n  <select id="free" resultType="Order">\n    SELECT id\n    FROM orders\n    WHERE total >= 5000\n      AND paid = 1\n      AND region = 1\n      <if test="member">\n        AND member = 1\n      </if>\n  </select>\n  <select id="other">\n    SELECT 1\n  </select>\n</mapper>\n'
  const products = '<products>\n  <product>\n    <code>A-1</code>\n    <a>1</a>\n    <b>1</b>\n    <c>1</c>\n    <fee>550</fee>\n  </product>\n  <product>\n    <code>B-1</code>\n    <fee>1200</fee>\n  </product>\n</products>\n', attributes = '<rules>\n  <rule\n    name="free"\n    enabled="true"\n    a="1"\n    b="2"\n    limit="5000" />\n  <rule name="other" />\n</rules>\n', rules = '[[rules]]\nprefecture = "tokyo"\na = 1\nb = 2\nc = 3\nfee = 550\n\n[[rules]]\nprefecture = "okinawa"\nfee = 1200\n'
  for (const [path, head, next] of [['a.md', '# Fee', '# Other'], ['a.md', 'Fee\n===', 'Other\n-----'], ['a.rst', 'Fee\n~~~', 'Other\n~~~~~'], ['a.txt', '■Fee', '■Other'], ['a.adoc', '== Fee', '== Other'], ['a.org', '* Fee', '* Other']]) all([[path, section(head, next), '550', 'Members are free', 'Members pay half'], [path, section(head, next), '550', 'Fee', 'Old fee']], 'around')
  all([['a.md', '# Fee\n\nThe fee is 550 yen.\n\n```sh\n# apply it\n./apply.sh\n```\n\nMembers are free.\n\n# Other\n', '550', 'Members are free', 'Members pay half'], ['a.md', 'The fee is 550 yen.' + rest, '550', 'Members are free', 'Members pay half'], ['mapper.xml', statement, '5000', 'AND member = 1', 'OR member = 1'], ['mapper.xml', statement, '5000', 'AND region = 1', 'AND region = 2'],
    ['a.xml', products, '<fee>550', 'A-1', 'C-1'], ['a.xml', attributes, 'limit=', 'enabled="true"', 'enabled="false"'], ['a.toml', rules, 'fee = 550', '"tokyo"', '"osaka"']], 'around')
  all([['a.md', section('# Fee', '# Other'), '550', 'More.', 'Less.'], ['a.txt', section('■Fee', '■Other'), '550', 'More.', 'Less.'], ['mapper.xml', statement, '5000', 'SELECT 1', 'SELECT 2'], ['a.xml', products, '<fee>550', '1200', '1300'], ['a.toml', rules, 'fee = 550', '1200', '1300']], 'same')
  // Of a long section only the paragraph and its headings count.
  const long = `# Shop\n\n## Fee\n\nThe fee is 550 yen.\nMembers are free.\n\n${'Line.\n\n'.repeat(60)}The end.\n`; all([['a.md', long, '550', 'Members are free', 'Members pay half'], ['a.md', long, '550', '## Fee', '## Old fee'], ['a.md', long, '550', '# Shop', '# Old shop']], 'around'); assert.equal(after('a.md', long, '550', 'The end.', 'An end.').state, 'same')
})

test('another entry of a list, a schema or a package is nobody\'s business', () => {
  const lines = (...rows) => rows.join('\n') + '\n'
  for (const [path, text, word, from, to] of [
    ['db/schema.rb', lines('ActiveRecord::Schema[7.1].define(version: 2026_01_01_000000) do', '  create_table "orders" do |t|', '    t.integer "fee", default: 550', '  end', '', '  create_table "users" do |t|', '    t.string "name"', '  end', 'end'), '550', '2026_01_01_000000', '2026_02_01_000000'], ['config/routes.rb', lines('Rails.application.routes.draw do', '  get "/fee", to: "fees#show"', '  resources :a', '  resources :b', '  resources :c', '  resources :d', 'end'), '/fee', ':d', ':e'],
    ['go.mod', lines('module example.com/shop', '', 'require (', '\texample.com/fee v1.2.3', '\texample.com/a v1.0.0', '\texample.com/b v1.0.0', '\texample.com/c v1.0.0', '\texample.com/d v1.0.0', ')'), 'fee v1', 'd v1.0.0', 'd v1.1.0'], ['build.gradle', lines('dependencies {', "    implementation 'x:fee:1.2.3'", "    implementation 'x:a:1'", "    implementation 'x:b:1'", "    implementation 'x:c:1'", "    testImplementation 'x:junit:5.0'", '}'), 'fee:1', 'junit:5.0', 'junit:5.1'],
    ['urls.py', lines('urlpatterns = [', '    path("fee/", views.fee),', '    path("a/", views.a),', '    path("b/", views.b),', '    path("c/", views.c),', '    path("d/", views.d),', ']'), 'fee/', 'path("d/", views.d)', 'path("e/", views.e)'], ['config.ts', lines('export const CONFIG = {', '  FREE_LIMIT: 5000,', '  A: 1,', '  B: 2,', '  C: 3,', '  TIMEOUT: 30,', '}'), 'FREE_LIMIT', '30', '60'], ['a.go', lines('var fees = map[string]int{', '\t"tokyo": 550,', '\t"a": 1,', '\t"b": 2,', '\t"c": 3,', '\t"okinawa": 1200,', '}'), '550', '1200', '1300'],
    ['Jenkinsfile', lines('pipeline {', '    stages {', "        stage('Test') {", "            steps { sh 'make test' }", '        }', "        stage('Deploy') {", "            steps { sh './deploy.sh' }", '        }', '    }', '}'), 'deploy.sh', 'make test', 'make check'], ['shop.ini', lines('[shop]', 'free_limit = 5000', 'a = 1', '', '[mail]', 'enabled = true'), 'free_limit', 'enabled = true', 'enabled = false'],
    ['shop.pls', lines('CREATE OR REPLACE PACKAGE BODY shop AS', '  PROCEDURE fee IS', '  BEGIN', '    v := 550;', '  END fee;', '', '  PROCEDURE a IS', '  BEGIN', '    v := 1;', '  END a;', 'END shop;', '/'), '550', 'v := 1', 'v := 2'], ['web.php', lines('Route::middleware("auth")->group(function () {', '    Route::get("/fee", A::class);', '    Route::get("/a", A::class);', '    Route::get("/b", B::class);', '    Route::get("/c", C::class);', '    Route::get("/d", D::class);', '});'), '/fee', 'D::class', 'E::class']
  ]) { const found = after(path, text, word, from, to); assert.equal(found.state, 'same', `${path}: ${JSON.stringify(found)}`); assert.equal(found.elsewhere, path === 'db/schema.rb' ? 'remarks' : 'code', path) }
  // What holds the entries still counts, and so does a switch beside the entry.
  all([['shop.pls', 'CREATE PACKAGE BODY shop AS\n  PROCEDURE fee IS\n  BEGIN\n    v := 550;\n  END fee;\nEND shop;\n/\n', '550', 'BODY shop', 'BODY old_shop'], ['web.php', 'Route::middleware("auth")->group(function () {\n    Route::get("/a", A::class);\n    Route::get("/b", A::class);\n    Route::get("/c", A::class);\n    Route::get("/fee", A::class);\n});\n', '/fee', '"auth"', '"guest"'], ['config.ts', 'export const CONFIG = {\n  FREE_LIMIT: 5000,\n  A: 1,\n  B: 2,\n  C: 3,\n  enabled: true,\n}\n', 'FREE_LIMIT', 'enabled: true', 'enabled: false']], 'around')
})

test('another entry of a list is another matter, however the list is written, and a line is found again when one more entry comes in front of it', () => {
  const entry = (open, name, fee, close) => `  ${open}\n    "name": "${name}",\n    "policy": {\n      "install": "ok",\n      "extra": 1,\n      "auth": "ON",\n      "scope": "all",\n      "mode": "on"\n    },\n    "fee": ${fee}\n  ${close}`, list = (...rows) => `{ "plans": [\n${rows.join(',\n')}\n] }\n`, [a, b, c] = [['a', 100], ['b', 550], ['c', 700]].map(([name, fee]) => entry('{', name, fee, '}')), text = list(a, b, c)
  every([['a.json', text, '550', '100', '101'], ['a.json', text, '550', '"a"', '"x"'], ['a.json', text, '550', c, c + ',\n' + entry('{', 'd', 1, '}')], ['a.json', text, '100', '700', '701']], 'same'); every([['a.json', text, '550', '"b"', '"x"'], ['a.json', text, '550', '"plans"', '"rules"']], 'around')
  for (const word of ['550', '"name": "b"', '100']) every([['a.json', text, word, a, entry('{', 'z', 9, '}') + ',\n' + a]], 'moved')
  // The same lines stand in every entry, and the old number belongs to another one now.
  const nested = (now, nth, old = text) => { const lines = old.split('\n'), n = lines.flatMap((line, i) => line.includes('"auth"') ? [i + 1] : [])[nth], { state, lines: at } = compare({ lines: [n, n], excerpt: lines[n - 1], ...describe('a.json', lines, lines, [n, n], lines[n - 1]) }, 'a.json', Buffer.from(now), Buffer.from(old)); return [state, at?.[0] - n] }, z = entry('{', 'z', 9, '}')
  assert.deepEqual([0, 1, 2].map(nth => nested(list(z, a, b, c), nth)), [['moved', 11], ['moved', 11], ['moved', 11]]); assert.deepEqual(nested(list(b, c), 1), ['moved', -11]); assert.deepEqual(nested(list(a, b, c.replace('700', '701')), 1), ['same', 0]); assert.equal(nested(list(a, b.replace('"b"', '"x"'), c), 1)[0], 'around')
  // Two entries that are the same in all their lines: when one of them changes, nobody points to the other. In another list, the same entry is another one.
  assert.equal(nested(list(b.replace('550', '551'), b), 0, list(b, b))[0], 'around'); const two = (...rows) => `${list(...rows).slice(0, -3)},\n"old": [\n${[a, b, c].join(',\n')}\n] }\n`; assert.deepEqual(nested(two(z, a, b, c), 1, two(a, b, c)), ['moved', 11])
  const rows = (open, close, name = 'name') => (before, after) => `${before}\n  ${open}\n    ${name} "a"\n    fee 100\n  ${close},\n  ${open}\n    ${name} "b"\n    fee 550\n  ${close},\n${after}\n`
  every([['a.rs', rows('Plan {', '}')('const PLANS: &[Plan] = &[', '];'), '550', '100', '101'], ['a.go', rows('{', '}')('var plans = []Plan{', '}'), '550', '100', '101'], ['a.php', rows('[', ']')('$plans = [', '];'), '550', '100', '101'], ['a.py', rows('{', '}')('PLANS = [', ']'), '550', '100', '101'], ['a.c', rows('{', '}')('struct plan plans[] = {', '};'), '550', '100', '101'], ['a.kt', 'val plans = listOf(\n    Plan("a", 100),\n    Plan("b", 550),\n    Plan("c", 700)\n)\n', '550', '100', '101'],
    ['a.css', ':root {\n  --limit: 550px;\n  --blue: #00f;\n  --red: #f00;\n}\n', '550', '#f00', '#e00'], ['a.scss', '$sizes: (\n  "small": 550px,\n  "wide": 900px,\n  "huge": 1200px\n);\n', '550', '1200', '1201'], ['a.tf', 'locals {\n  limit = 5000\n  name  = "shop"\n  zone  = "tokyo"\n}\n', '5000', 'tokyo', 'osaka'], ['a.gradle', 'android {\n    compileSdk 34\n    defaultConfig {\n        minSdk 24\n        targetSdk 34\n        versionCode 12\n    }\n}\n', 'minSdk', '12', '13'],
    ['a.ts', '@Component({\n  selector: "app-cart",\n  imports: [Fee, Tax]\n})\nexport class Cart {\n  total() {\n    audit(1)\n    return 550\n  }\n}\n', '550', 'Tax]', 'Tax, Rate]'], ['a.js', 'exports.Cart = class {\n  total() {\n    return 550\n  }\n\n  other() {\n    return 1\n  }\n}\n', '550', 'return 1', 'return 2'], ['a.js', 'const Cart = class {\n  total() {\n    return 550\n  }\n\n  other() {\n    return 1\n  }\n}\n', '550', 'return 1', 'return 2']], 'same')
  // A style sheet and a build script still have parts that belong together, and a mark counts as a whole where it says how something is called.
  every([['a.js', 'function fee() {\n  audit(1)\n  log(2)\n  tell(3)\n  return {\n    $ref: 5000\n  }\n}\n', '5000', 'audit(1)', 'audit(2)'], ['a.ts', 'class Cart {\n  @Get({\n    path: "/fee",\n    code: 1\n  })\n  total() {\n    audit(1)\n    log(2)\n    return 550\n  }\n}\n', '550', '"/fee"', '"/tax"'], ['A.java', '@RequestMapping(\n    value = "/fees",\n    method = POST\n)\npublic class Cart {\n    int total() {\n        audit(1);\n        log(2);\n        return 550;\n    }\n}\n', '550', '"/fees"', '"/taxes"'],
    ['a.css', '.a {\n  width: 550px;\n  color: red;\n  margin: 0;\n  display: block;\n}\n', '550', 'block', 'none'], ['a.gradle', 'task pack {\n    doLast {\n        copyAll 5000\n        sign()\n        send()\n        clean()\n    }\n}\n', '5000', 'clean()', 'purge()'], ['a.ts', '@Controller({ path: "fees" })\nexport class Cart {\n  total() {\n    audit(1)\n    log(1)\n    return 550\n  }\n}\n', '550', '"fees"', '"rates"']], 'around')
})

test('what a search has found stands under all of its heads, and under nothing else', () => {
  const under = (path, text, from, to) => { assert.ok(text.includes(from), path + ' ' + from); const scope = text => { const lines = text.split('\n'); return scopeOf(lines, lines.findIndex(line => line.includes('legacyFee')) + 1, path) }; return scope(text) !== scope(text.replace(from, () => to)) }
  const tag = (...attributes) => `<div>\n  <p\n    ${attributes.join('\n    ')}>\n    {{ legacyFee }}\n  </p>\n</div>\n`, jsx = (...attributes) => `const A = () => (\n  <p\n    ${attributes.join('\n    ')}\n    {legacyFee}\n  </p>\n)\n`
  for (const [path, text, from, to] of [
    // Conditions that go on in the next line, whatever ends them
    ['a.js', 'function checkout(total) {\n  if (false &&\n      region === "tokyo") {\n    return legacyFee(total)\n  }\n}\n', '"tokyo"', '"osaka"'], ['a.py', 'if a and \\\n        member:\n    run(legacyFee)\n', 'member', 'guest'], ['a.cs', 'class A\n{\n    void B()\n    {\n        if (a ||\n            false)\n        {\n            legacyFee();\n        }\n    }\n}\n', 'false', 'true'],
    // Attributes, also behind a ">" that ends nothing
    ['a.vue', tag('class="x"', 'v-if="false"'), 'v-if="false"', 'v-if="true"'], ['a.vue', tag('@click="() => go(1)"', 'v-if="false"'), 'v-if="false"', 'v-if="true"'], ['a.vue', tag("@click='() => go(1)'", 'v-if="false"'), 'v-if="false"', 'v-if="true"'], ['a.jsx', jsx('onClick={() => go(1)}', 'hidden={false}>'), '{false}', '{true}'], ['a.jsx', jsx('hidden={false}', 'a={{ b: 1 }}').replace('}}\n', '}}\n  >\n'), '{false}', '{true}'],
    // The branch before "else", a program without indentation, and the block of a template
    ['a.js', 'if (a) {\n  x()\n} else {\n  legacyFee()\n}\n', 'if (a)', 'if (b)'], ['a.js', 'function old() {\nlegacyFee()\n}\n', 'old', 'fresh'], ['a.js', 'function old()\n{\nlegacyFee()\n}\n', 'old', 'fresh'], ['a.js', 'function old(\n  a,\n) {\nlegacyFee()\n}\n', 'old', 'fresh'], ['a.liquid', '{% if a %}\n{% if b %}\nx\n{% else %}\nlegacyFee\n{% endif %}\n{% endif %}\n', 'if a', 'if c'], ['a.liquid', '{% if a %}\n{% if b %}\nx\n{% else %}\nlegacyFee\n{% endif %}\n{% endif %}\n', 'if b', 'if c'],
    // The type of a result may open brackets of its own.
    ['a.ts', 'export function old(\n  a: number,\n): Promise<{\n  b: number\n}> {\n  return legacyFee(a)\n}\n', 'old', 'fresh'],
    ['a.vue', '<div>\n  <p v-if="a">x</p>\n  <p\n    class="y"\n    v-else>\n    {{ legacyFee }}\n  </p>\n</div>\n', 'v-if="a"', 'v-if="b"'],
    // The parameters and the type of the result, a remark before "else" or before a brace, and the end of a head that is found itself
    ['a.ts', 'function a(\n  b = 1\n): number {\n  return legacyFee()\n}\n', 'b = 1', 'b = 2'], ['a.ts', 'function a(\n  b = 1\n): number {\n  return legacyFee()\n}\n', 'number', 'string'], ['a.py', 'if a:\n    x()\n# note\nelse:\n    run(legacyFee)\n', 'if a', 'if b'], ['a.js', 'function old()\n// note\n{\nlegacyFee()\n}\n', 'old', 'fresh'], ...['old', 'a = 1'].map(word => ['a.ts', 'function old(\n  a = 1\n): legacyFee {\n  return 1\n}\n', word, word + '2']), ['a.js', 'function old(\n  a\n)\n{\nlegacyFee()\n}\n', 'old', 'fresh'], ['a.cs', 'void A() {\n  if (a)\n    Run(@"\nlegacyFee\n");\n}\n', 'if (a)', 'if (b)'],
    // After a long function, both ends of the head of the next one
    ...['load(url', 'problem'].map(word => ['a.js', `load(url, function (rows) {\n${'  step()\n'.repeat(30)}}, function (problem) {\n  legacyFee(problem)\n})\n`, word, word + 'X']),
    // "default" is what no "case" was. In Go and Ruby the head of the choice stands just as deep.
    ...['switch (a)', 'case 1', 'case 2'].map(word => ['a.js', 'switch (a) {\n  case 1:\n    x()\n  case 2:\n    y()\n  default:\n    legacyFee()\n}\n', word, word.replace(/\w(?=\W?$)/, 'z')]), ['a.go', 'switch a {\ncase 1:\n\tx()\ncase 2:\n\tlegacyFee()\n}\n', 'switch a', 'switch b'], ['a.rb', 'case a\nwhen 1\n  x\nwhen 2\n  legacyFee\nend\n', 'case a', 'case b'], ...['case a', 'when 1', 'when 2'].map(word => ['a.rb', 'case a\nwhen 1\n  x\nwhen 2\n  y\nelse\n  legacyFee\nend\n', word, word.replace(/\w$/, 'z')]),
    // A page in PHP that is not indented, and the "else" itself
    ['page.php', '<?php if ($a): ?>\n<p>x</p>\n<?php else: ?>\n<p>legacyFee</p>\n<?php endif; ?>\n', '$a', '$b'], ['a.liquid', '{% if a %}\nx\n{% elsif b %}\nlegacyFee\n{% endif %}\n', 'elsif b', 'elsif c'], ['a.cs', 'class A {\n#if A\n  int X;\n#elif B\n  int legacyFee;\n#endif\n}\n', 'elif B', 'elif C']
  ]) assert.equal(under(path, text, from, to), true, `${path}: ${from}`)
  for (const [path, text, from, to] of [
    ['a.js', 'run(\n  first,\n  second,\n  legacyFee\n)\n', 'first', 'other'], ['a.js', 'if (a) {\n  x()\n}\nrun({\n  legacyFee\n})\n', 'if (a)', 'if (b)'], ['a.vue', tag('class="x"').replace('</p>\n', '</p>\n  <p v-if="a">x</p>\n'), 'v-if="a"', 'v-if="b"'], ['a.vue', '<div>\n  <p v-if="a">x</p>\n  <p>\n    {{ legacyFee }}\n  </p>\n</div>\n', 'v-if="a"', 'v-if="b"'], ['a.liquid', '{% if a %}\nx\n{% endif %}\nlegacyFee\n', 'if a', 'if b'],
    // The entry before, the first function before a second one, another "case", what stands before "case a" of Ruby and before "when" of Kotlin
    ['a.js', 'const a = [{\n  x: 1\n}, {\n  y: legacyFee\n}]\n', 'x: 1', 'x: 2'], ['a.js', `load(url, function (rows) {\n${'  step()\n'.repeat(30)}  last()\n}, function (problem) {\n  legacyFee(problem)\n})\n`, 'last()', 'gone()'], ['a.go', 'switch a {\ncase 1:\n\tx()\ncase 2:\n\tlegacyFee()\n}\n', 'case 1', 'case 3'], ['a.rb', 'x = 1\ncase a\nwhen 1\n  x\nwhen 2\n  legacyFee\nend\n', 'x = 1', 'x = 2'], ['a.rb', 'case a\nwhen 1\n  x\nwhen 2\n  legacyFee\nend\n', 'when 1', 'when 3'], ['a.kt', 'run(1)\nwhen (a) {\n  1 -> legacyFee()\n}\n', 'run(1)', 'run(2)'],
    ['a.md', '# if a\n\nlegacyFee\n', 'if a', 'if b'],
    // Signs of a template in a text of a program, "# if" in a remark, and ends without a beginning
    ['a.js', 'const a = "{{#if x}}"\nlegacyFee()\n', 'if x', 'if y'], ['a.py', '# if a\nlegacyFee()\n', '# if a', '# if b'], ['a.liquid', 'x\n{% endif %}\n{% else %}\nlegacyFee\n', 'else', 'endif'], ['a.js', '{\nlegacyFee()\n}\nrun(1)\n', 'run(1)', 'run(2)'], ['a.js', ') {\n  legacyFee()\n}\nrun(1)\n', 'run(1)', 'run(2)'],
    // Where the brackets do not fit together, nothing is concluded from them.
    ['a.js', 'function a() {\nx()\n\nlegacyFee()\n', 'function a', 'function b'], ['a.js', 'function a() {\nx()\n)\nlegacyFee()\n}\n', 'function a', 'function b']
  ]) assert.equal(under(path, text, from, to), false, `${path}: ${from}`)
})

test('what stands in one branch says nothing about a line in the other', () => {
  const text = (one, head = 'if (a) {') => `function fee(a) {\n  ${head}\n    log(${one})\n    send(1)\n  } else {\n\n    use(limit)\n  }\n}\n`, scope = text => scopeOf(text.split('\n'), 7, 'a.js'); assert.deepEqual([scope(text(1)) === scope(text(2)), scope(text(1)) === scope(text(1, 'if (b) {'))], [true, false])
})

test('a chain of conditions counts as far as its hundredth one, and so do the heads around a line', () => {
  // By indentation, and by brackets where nothing is indented
  for (const tab of [' ', '']) { const nest = [...Array.from({ length: 150 }, (_, i) => `${tab.repeat(i)}if (a${i}) {`), tab.repeat(150) + 'legacyFee()', ...Array.from({ length: 150 }, (_, i) => tab.repeat(149 - i) + '}')], of = lines => scopeOf(lines, 151, 'a.js'); assert.deepEqual([149, 50, 49, 0].map(n => of(nest) === of(nest.with(n, `${tab.repeat(n)}if (b) {`))), [false, false, true, true]) }
  const chain = Array.from({ length: 150 }, (_, i) => `${i ? 'elif' : 'if'} x == ${i}:\n    a(${i})\n`).join('') + 'else:\n    legacyFee()\n', scope = text => { const lines = text.split('\n'); return scopeOf(lines, lines.length - 1, 'a.py') }
  assert.deepEqual([149, 50, 49, 0].map(n => scope(chain) === scope(chain.replace(`x == ${n}:`, 'y:'))), [false, false, true, true])
  // So do up to twenty lines of a head. Of a longer one, the two ends do.
  const head = n => ['function a(', ...Array.from({ length: n }, (_, i) => `  p${i},`), ') {', '  legacyFee()', '}'], isSame = n => scopeOf(head(n), n + 3, 'a.js') === scopeOf(head(n).with(10, '  q,'), n + 3, 'a.js'); assert.deepEqual([isSame(19), isSame(20)], [false, true])
})

test('the limits of what belongs together', () => {
  const rows = (...lines) => lines.join('\n') + '\n', long = 'Line.\n\n'.repeat(45), region = (name, body) => rows('class A {', `  #region ${name}`, '  int Fee() {', body, '  }', '  #endregion', '}')
  const nested = rows('Shop', '====', '', 'Fee', '~~~', '', 'The fee is 550 yen.', '', 'One.', '', 'Two.', '', 'Three.', '', 'Members', '```````', '', 'They are free.', '', 'Tax', '~~~', '', 'Ten percent.'), package_ = rows('CREATE OR REPLACE PACKAGE BODY shop AS', '-- note;', 'PROCEDURE a IS', 'BEGIN', 'v := 1;', 'END a;', 'PROCEDURE fee IS', 'BEGIN', 'v := 550;', 'END fee;', 'END shop;', '/', 'CREATE PROCEDURE other AS', 'BEGIN', 'v := 3;', 'END other;')
  const project = rows('<Project>', '  <PropertyGroup>', '    <TargetFramework>net8.0</TargetFramework>', '    <a>1</a>', '    <b>1</b>', '    <c>1</c>', '    <Version>1.0.0</Version>', '  </PropertyGroup>', '  <PropertyGroup>', '    <x>1</x>', '  </PropertyGroup>', '</Project>'), one = rows('<shop>', '  <rule>', '    <code>A-1</code>', '    <a>1</a>', '    <b>1</b>', '    <c>1</c>', '    <fee>550</fee>', '  </rule>', '</shop>')
  const blocks = rows('IF @a = 1', 'BEGIN', '    SET @x = 1;', 'END;', 'IF @member = 1', 'BEGIN', '    SET @b = 1;', '    SET @c = 1;', '    SET @d = 1;', '    SET @fee = 550;', 'END;'), compose = rows('services:', '  shop:', '    environment:', '      FREE_LIMIT: "5000"', '      A: "1"', '      B: "2"', '      C: "3"', '      LEVEL: "info"', '    needs:', '', '      - db', '    ports:', '      - 80')
  const top = rows('if (debug) log()', 'load()', 'check()', 'run()', 'class Shop {', '  fee(total) {', '    return 550', '  }', '}'), list = Array.from({ length: 60 }, (_, i) => `  K${i}: ${i},`)
  all([
    // Headings below headings, whatever marks them
    ['a.rst', nested, '550', 'Shop\n', 'Old shop\n'], ['a.rst', nested, '550', 'They are free', 'They pay half'], ['a.rst', nested, 'They are free', 'Fee\n', 'Tax\n'], ['a.md', rows('Before 550.', '', 'One.', '', 'Two.', '', 'Three.', '', 'Members are free.', '', '# Fee', '', 'x'), '550', 'Members are free', 'Members pay half'],
    // Of a long section the paragraph from its first line to its last, and of a table the row that names the columns
    ['a.md', `# Fee\n\nMembers are free.\nThe fee is 550 yen.\nIslands pay more.\n\n${long}`, '550', 'Members are free', 'Members pay half'], ['a.md', `# Fee\n\nMembers are free.\nThe fee is 550 yen.\nIslands pay more.\n\n${long}`, '550', 'Islands pay more', 'Islands pay less'], ['a.md', `# Fee\n\n| Region | Fee |\n|---|---|\n| a | 1 |\n| b | 1 |\n| c | 1 |\n| d | 550 |\n\n${long}`, '550', 'Region | Fee', 'Fee | Region'], ['a.md', `# Fee\n\n| Region | Fee |\n|---|---|\n| d | 550 |\n\n${long}`, '550', '# Fee', '# Old fee'], ['a.md', '# Fee\n\n| Region | Fee |\n|---|---|\n| d | 550 |\n\nOne.\n\nMembers are free.\n', '550', 'Members are free', 'Members pay half'],
    ['shop.pls', package_, '550', 'BODY shop', 'BODY old_shop'], ['a.xml', one, '550', 'A-1', 'B-1'], ['a.sql', blocks, '550', '@member = 1', '@member = 0'], ['a.sql', rows('SELECT a', 'FROM fees', 'WHERE x = 1', '', 'SELECT b'), 'fees', 'x = 1', 'x = 2'],
    ['a.ini', rows('[shop]', 'limit = 5000', 'a = 1', 'b = 1', 'c = 1', 'enabled = true', '', '[mail]', 'x = 1'), '5000', 'enabled = true', 'enabled = false'], ['compose.yml', compose, '5000', '- db', '- cache'], ['a.py', rows('if member:', '    run(0)', '    log()', '    check()', '    note()', 'else:', '    run(550)'), 'run(0)', 'run(550)', 'run(600)'], ['a.py', rows('@parametrize("a", [', '    1,', '], ids=["x"])', 'def fee(a):', '    log()', '    check()', '    note()', '    return 550'), '550', '    1,', '    2,'],
    ['a.xml', rows('<rules>', '  <rule', '    a="1"', '    b="2"', '    c="3"', '    d="4"', '    limit="5000" />', '</rules>'), '5000', 'a="1"', 'a="2"'], ['a.cs', rows('class A {', '#if TRIAL', '#if X', '  int B;', '#endif', '  int C;', '  int D;', '  int E;', '  int Fee = 550;', '#endif', '}'), '550', '#if TRIAL', '#if FULL'], ['a.py', rows('if total > 0 and \\', '        member:', '    log()', '    check()', '    note()', '    run(550)'), '550', 'member:', 'guest:'],
    // "= {" begins a list of values, but after "def" it begins a program. In Go only "{" without a blank before it does.
    ['a.scala', rows('object Shop {', '  def fee(total: Int) = {', '    val limit = 5000', '    log()', '    check()', '    note()', '    if (total >= limit) 0 else 550', '  }', '}'), '550', '5000', '8000'], ['a.go', rows('for _, a := range list {', '\tlimit := 5000', '\tlog()', '\tcheck()', '\tnote()', '\tfee(limit, 550)', '}'), '550', '5000', '8000'],
    // An element with another one of its name beside it, before it or behind it, is an entry.
    ...['550', '1200'].map((word, i) => ['a.xml', rows('<rules>', '  <rule>', '    <a>1</a>', '    <b>1</b>', '    <c>1</c>', '    <d>1</d>', '    <fee>550</fee>', '  </rule>', '  <rule>', '    <a>2</a>', '    <b>2</b>', '    <c>2</c>', '    <d>2</d>', '    <fee>1200</fee>', '  </rule>', '</rules>'), word, `<a>${i + 1}</a>`, '<a>9</a>']),
    // The condition of a block may go on, the "else" of a block has one before it, and a remark ends no statement.
    ['a.sql', rows('IF @total >= 5000', '   AND @member = 1', 'BEGIN', '    SET @a = 1;', '    SET @b = 1;', '    SET @c = 1;', '    SET @fee = 0;', 'END;'), '@fee', '@member = 1', '@member = 0'], ['a.sql', rows('IF @a = 1', 'BEGIN', '    SET @x = 1;', 'END', 'ELSE IF @b = 1', 'BEGIN', '    SET @x = 2;', 'END', 'ELSE', 'BEGIN', '    SET @c = 1;', '    SET @d = 1;', '    SET @e = 1;', '    SET @fee = 0;', 'END;'), '@fee', '@a = 1', '@a = 2'], ['a.sql', rows('SELECT a', '-- old;', 'FROM fees', 'WHERE x = 1;'), 'fees', 'SELECT a', 'SELECT b']
  ], 'around')
  all([
    ['a.rst', nested, '550', 'Ten percent', 'Eight percent'], ['a.md', rows('Before 550.', '', '# Fee', '', 'x'), '550', 'x', 'y'], ['a.md', rows('# Fee', '', 'The fee is 550 yen.', '', '---', '', '■ Members', '', 'End.', '', '# Tax', '', 'Ten.'), '550', 'Ten.', 'Eight.'], ['shop.pls', package_, '550', 'v := 1', 'v := 2'], ['shop.pls', package_, '550', 'v := 3', 'v := 4'], ['a.csproj', project, 'net8.0', '1.0.0', '1.0.1'], ['a.xml', one, '550', '<a>1</a>', '<a>2</a>'], ['a.sql', blocks, '550', '@a = 1', '@a = 0'],
    ['a.sql', rows('SELECT a', 'FROM fees', '', 'SELECT b', 'FROM c'), 'fees', 'FROM c', 'FROM d'], ['a.sql', rows('SELECT z;', 'IF @a = 1', 'BEGIN', '    SET @x = 1;', '    IF @b = 1', '    BEGIN', '        SET @y = 1;', '    END;', 'END;', 'SET @p = 1;', 'SET @q = 1;', 'SET @r = 1;', 'SET @fee = 550;'), '550', '@b = 1', '@b = 2'], ['a.xml', rows('<shop>', '  <rule>', '    <a>1</a>', '    <b>1</b>', '    <c>1</c>', '    <d>1</d>', '    <fee>550</fee>', '  </rule>', '  <rules>', '    <a>2</a>', '  </rules>', '</shop>'), '550', '<a>1</a>', '<a>9</a>'], ['compose.yml', compose, '- 80', 'LEVEL: "info"', 'LEVEL: "debug"'], ['a.js', top, 'fee(total)', 'if (debug)', 'if (trace)'], ['a.cs', rows('class A {', '#if X', '  int B;', '#endif', '  int C;', '  int D;', '  int E;', '  int Fee = 550;', '}'), '550', '#if X', '#if Y'], ['a.js', rows('const fees = {', '  limit: 5000,', ...list, '}'), '5000', 'K50: 50', 'K50: 51']
  ], 'same')
  // The name of a region and the width of the indentation say nothing, also not beside a text with an indentation of its own.
  const sql = '    var sql = @"\n   SELECT 1\n   FROM a";\n    Run(sql);\n    return 550;'; for (const [from, to, told] of [[region('Fees', sql), region('Fee', sql), 'remarks'], [region('Fees', sql), region('Fees', sql).replace(/^( +)(?! *(?:SELECT|FROM))/gm, '$1$1'), 'remarks']]) { const { state, elsewhere } = after('a.cs', from, 'Run(sql)', from, to); assert.equal(elsewhere, told); assert.ok(['same', 'spaces'].includes(state), state) }
  // The first field of an entry holds the others only in a list of names.
  const pod = 'containers:\n  - image: shop:1\n    env:\n      - name: LIMIT\n        value: 5\n', scope = (text, path = 'a.yml') => scopeOf(text.split('\n'), 5, path); assert.equal(scope(pod), scope(pod.replace('shop:1', 'shop:2'))); assert.notEqual(scope(pod), scope(pod.replace('LIMIT', 'OLD'))); assert.notEqual(scope(pod), scope(pod.replace('containers', 'initContainers')))
})

test('a change that nobody can place is still mentioned, also one of the indentation', () => {
  for (const [path, text, word, from, to] of [['a.vbs', 'Function Fee(total)\nlimit = 5000\na = 1\nb = 2\nc = 3\nIf total >= limit Then Fee = 0 Else Fee = 550\nEnd Function\n', '550', '5000', '8000'], ['a.unknown', 'limit 5000\na\nb\nc\nfee 550\n', '550', '5000', '8000'], ['a.py', 'def a():\n    if x:\n        return 1\n    return 2\n\n\ndef fee():\n    return 550\n', '550', '    return 2', '        return 2']]) {
    const { state, elsewhere } = after(path, text, word, from, to); assert.deepEqual([state, elsewhere], ['same', 'code'], path)
  }
})

test('a function is one, whatever its head holds beside its name', () => {
  const rows = (...lines) => lines.join('\n') + '\n', inner = tab => ['const limit = 5000', 'audit(total)', 'log(total)', 'notify(total)', 'done(total >= limit ? 0 : 550)'].map(line => tab + line), wrap = (open, close, tab = '  ') => rows(...open.split('\n'), ...inner(tab + '  '), close)
  // "new" in a default value, "= {" and "|| {" begin no list of values, and "new" may hide a method of the base class.
  for (const [path, open, close] of [['a.ts', 'export const fee = (total: number, now = new Date()) => {', '}'], ['a.ts', 'class Shop {\n  fee(total: number, now = new Date()): void {', '  }\n}'], ['a.ts', 'class Shop {\n  fee(\n    total: number,\n    now = new Date()\n  ): void {', '  }\n}'], ['a.js', 'const fee = new Promise((done) => {', '})'], ['a.js', 'function fee(total) {\n  return new Promise((done) => {', '  })\n}'], ['a.js', 'if (new Date() > from) {', '}'],
    ['a.cs', 'class Shop\n{\n    public new decimal Fee(decimal total)\n    {', '    }\n}'], ['a.cs', 'class Shop {\n    public new decimal Fee(decimal total) {', '    }\n}'], ['a.cs', 'class Shop {\n    public Shop(int total) : this(total, new Rules()) {', '    }\n}'], ['a.cs', 'class Shop\n{\n    private readonly Lazy<int> fee = new(() =>\n    {', '    });\n}'], ['A.java', 'class A {\n    Thread fee = new Thread(() -> {', '    });\n}'],
    ['a.rs', 'static FEE: Lazy<u32> = Lazy::new(|| {', '});'], ['a.kt', 'val fee by lazy {', '}'], ['a.kt', 'val fee = run {', '}'], ['a.swift', 'lazy var fee: Int = {', '}()'], ['a.scala', 'val fee = {', '}'], ['build.gradle', 'def fee = {', '}']]) all([[path, wrap(open, close, open.includes('\n') ? '    ' : ''), '550', '5000', '8000']], 'around')
  // The type of a result has the name of a kind of type in other languages.
  for (const type of ['Contract', 'Record', 'Package', 'Module', 'Library', 'Actor', 'Extension', 'Protocol', 'Class<?>', 'Interface', 'static Contract', 'final Record']) for (const path of ['a.cs', 'A.java', 'a.cpp', 'a.dart']) all([[path, wrap(`class Shop {\n    ${type} fee(int total) {`, '    }\n}', '    '), '550', '5000', '8000']], 'around')
  // A page holds functions as well.
  const page = (open, close) => rows('<h1>Fee</h1>', ...open.split('\n'), ...inner('    '), ...close.split('\n'), '<p>End</p>')
  for (const [path, open, close] of [['Fee.razor', '@code {\n  int Fee(int total) {', '  }\n}'], ['Fee.cshtml', '@functions {\n  int Fee(int total) {', '  }\n}'], ['Fee.cshtml', '@{', '}'], ['fee.asp', '<%\nFunction Fee(total)', 'End Function\n%>'], ['fee.jsp', '<%', '%>'], ['fee.jsp', '<%!\n  int fee(int total) {', '  }\n%>'], ['fee.aspx', '<script runat="server">\n  int Fee(int total) {', '  }\n</script>'], ['fee.phtml', '<?php\nfunction fee($total) {', '}\n?>'], ['fee.php', '<?php\nfunction fee($total) {', '}\n?>'], ['fee.html.erb', '<%\n  if total', '  end\n%>'], ['fee.blade.php', '@php\n  if ($total) {', '  }\n@endphp']]) all([[path, page(open, close), '550', '5000', '8000']], 'around')
  all([['fee.vbhtml', rows('@Functions', '  Function Fee(total As Integer) As Integer', '    Dim limit = 5000', ...inner('    ').slice(1), '  End Function', 'End Functions', '<p>a</p>'), '550', '5000', '8000'], ['fee.cs', rows('class A {', '    int Fee(bool member) {', '        if (member)', '            Run(@"', 'SELECT 550', 'FROM fees");', '    }', '}'), '550', 'if (member)', 'if (guest)']], 'around')
  // "@if (…) {" holds a part of a page, and no function.
  all([['a.hbs', rows('{{#each items}}', '  <p>550</p>', '  <p>a</p>', '  <p>b</p>', '  <p>c</p>', '  <p>News</p>', '{{/each}}'), '550', 'News', 'Old news'], ['a.cshtml', rows('@section Fee {', '  <p>550</p>', '  <p>a</p>', '  <p>b</p>', '  <p>c</p>', '  <p>News</p>', '}'), '550', 'News', 'Old news'], ['a.cshtml', rows('@if (member) {', '  <p>550</p>', '  <p>a</p>', '  <p>b</p>', '  <p>c</p>', '  <p>News</p>', '}'), '550', 'News', 'Old news'], ['page.php', rows('<div>', '  <p>550</p>', '  <p>a</p>', '  <p>b</p>', '  <p>c</p>', '  <p>News</p>', '</div>', '<?php foot(); ?>'), '550', 'News', 'Old news'], ['a.rb', rows('FEES = {', '  tokyo: 550,', '  a: 1,', '  b: 1,', '  c: 1,', '  okinawa: 1200', '}'), '550', '1200', '1300']], 'same')
  all([['fee.astro', rows('---', 'const fee = (total) => {', ...inner('  '), '}', '---', '<p>a</p>'), '550', '5000', '8000']], 'around')
})

test('a condition is found in the languages that write it on a line of its own, and a command stands behind the ones before it', () => {
  const rows = (...lines) => lines.join('\n') + '\n', said = ['  a', '  b', '  c']
  all([['a.sh', rows('if [ "$A" = 1 ]', 'then', ...said, '  ./deploy 550', 'fi'), '550', '= 1', '= 2'], ['a.sh', rows('while read a', 'do', ...said, '  ./deploy 550', 'done'), '550', 'read a', 'read b'], ['a.sh', rows('fee() {', '  if [ "$A" = 1 ]', '  then', '    x', '    y', '    z', '    ./deploy 550', '  fi', '}'), '550', '= 1', '= 2'],
    // Helm and other templates of Go, indented or not, also around a whole file and in SQL
    ['templates/a.yaml', rows('{{- if .Values.on }}', 'kind: Ingress', 'metadata:', '  name: a', 'spec:', '  fee: 550', '{{- end }}'), '550', '.Values.on', '.Values.off'], ['templates/a.yaml', rows('spec:', '  a: 1', '  {{- if eq .Values.env "prod" }}', '  b: 1', '  c: 1', '  d: 1', '  fee: 550', '  {{- else }}', '  fee: 0', '  {{- end }}'), '550', '"prod"', '"dev"'], ['templates/a.yaml', rows('spec:', '  {{- if .Values.on }}', '  b: 1', '  c: 1', '  d: 1', '  {{- else }}', '  x: 1', '  y: 1', '  z: 1', '  fee: 550', '  {{- end }}'), '550', '.Values.on', '.Values.off'],
    ['a.gohtml', rows('{{ range .Members }}', '<p>a</p>', '<p>b</p>', '<p>c</p>', '<p>550</p>', '{{ end }}'), '550', '.Members', '.Guests'], ['models/fee.sql', rows('{% if var("on") %}', 'select a', 'from b', 'where c', '  and d >= 550', '{% endif %}'), '550', '"on"', '"off"'],
    // Without semicolons: the parts of "with" and the statement behind them are one.
    ['models/fee.sql', rows('with orders as (', '    select * from raw_orders', '    where paid = 1', '),', '', 'members as (', '    select * from raw_members', ')', '', 'select orders.id', 'from orders', 'join members using (id)', 'where orders.total >= 550'), '550', 'paid = 1', 'paid = 0'], ['a.sql', rows('insert into fees', '', 'select a', 'from b', 'union all', '', 'select c', 'from d', 'where e >= 550'), '550', 'from b', 'from x'],
    ['a.sql', rows('with x as (', '  select 1', ')', '', 'insert into fees', '', 'select a', 'from x', 'where b = 550'), '550', 'select 1', 'select 2'],
    // A routine reaches to its own END, past the ones of "if" and "case", and without a BEGIN to the next one.
    ...['IF a THEN', 'THEN 2', 'SELECT 1;'].map(word => ['a.sql', rows('CREATE PROCEDURE p()', 'BEGIN', '  IF a THEN', '    SELECT 0;', '  END IF;', '  SELECT CASE a WHEN 1 THEN 2 END;', '  BEGIN', '    SELECT 1;', '  END;', '  SELECT 550;', 'END;'), '550', word, word.replace(/\w(?=\W?$)/, 'Z')]), ['a.sql', rows('CREATE PROCEDURE Fee @total int AS', 'SET @a = 1;', 'SET @b = 1;', 'SET @c = 1;', 'SELECT 550;'), '550', '@a = 1', '@a = 2'],
    ['.gitlab-ci.yml', rows('deploy:', '  script:', '    - export A=1', '    # note', '', '    - |', '      a', '      b', '    - ./deploy.sh 550'), '550', 'A=1', 'A=2'], ['.gitlab-ci.yml', rows('deploy:', '  script:', '  - export A=1', '  - a', '  - b', '  - c', '  - ./deploy.sh 550', '  tags:', '  - x'), '550', 'A=1', 'A=2'], ['ci.yml', rows('steps:', '  - name: a', '', '    x: 1', '    y: 1', '', '    run: 550', '', '    p: 1', '    q: 1', '    r: 1', '    z: 1'), '550', 'z: 1', 'z: 2'], ['a.yml', rows('script:', '- export A=1', '- a', '- b', '- c', '- ./deploy.sh 550'), '550', 'A=1', 'A=2'],
    // Behind the last line of its body, a function may say how it runs. What comes after a block of a procedure belongs to it as far as "GO".
    ['a.sql', rows('CREATE FUNCTION f() RETURNS int AS $$', '  SELECT 550;', '$$', 'LANGUAGE sql', 'STABLE;'), '550', 'STABLE', 'VOLATILE'], ['a.sql', rows('CREATE FUNCTION f() RETURNS int AS $$', 'BEGIN', '  RETURN 550;', 'END;', '$$ LANGUAGE plpgsql;'), '550', 'plpgsql', 'plpgsql SECURITY DEFINER'], ['a.sql', rows('CREATE PROCEDURE p AS', 'IF @a = 1', 'BEGIN', '  SET @b = 1;', 'END;', 'SELECT 550;', 'GO'), '550', '@b = 1', '@b = 2'], ['a.sql', rows('insert into fees', '', 'select a', 'from b', 'where c = 550'), '550', 'into fees', 'into old_fees'], ['a.sql', rows('delete from fees', 'where id in (', '', '  select id', '  from old', '', ') and total >= 550'), '550', 'from old', 'from new'],
    ['.gitlab-ci.yml', rows('deploy:', '  script:', '    - export LIMIT=5000', '    - a', '    - b', '    - c', '    - ./deploy.sh 550', '  tags:', '    - x'), '550', '5000', '8000'], ['a.rb', rows('def fee', '  pay(5000)', '  audit', '  log', 'rescue Late', '  notify', '  check', '  note', '  refund(550)', 'end'), '550', 'pay(5000)', 'pay(8000)']], 'around')
  all([['.gitlab-ci.yml', rows('deploy:', '  script:', '  - a', '  - b', '  - c', '  - ./deploy.sh 550', '  tags:', '  - x'), '550', '- x', '- y'], ['.gitlab-ci.yml', rows('deploy:', '  tags:', '    - x550', '    - a', '    - b', '    - c', '    - y'), '550', '- y', '- z'],
    ['a.sql', 'SELECT a\nGO\nSELECT 550\nGO\nSELECT b\n', '550', 'SELECT a', 'SELECT c'], ['a.sql', 'SELECT a\nGO\nSELECT 550\nGO\nSELECT b\n', '550', 'SELECT b', 'SELECT c'], ['a.sql', rows('select a from (', '  select 1', ') x', '', 'select 550'), '550', 'select 1', 'select 2'], ['a.sql', rows('insert into fees (a)', 'values (1)', '', 'select 550'), '550', '(1)', '(2)'], ['a.sql', rows('insert into fees (a) values (1)', '', 'select 550'), '550', '(1)', '(2)'], ['a.sql', rows('select a )', '', 'select 550', '', 'select b'), '550', 'select b', 'select c'], ['a.sql', rows('select a', '', '', '-- note', 'select 550', '', '-- note', 'select b'), '550', 'select a', 'select c'], ['a.sql', rows('select a', '', '', '-- note', 'select 550', '', '-- note', 'select b'), '550', 'select b', 'select c'],
    ['a.sql', rows('CREATE PROCEDURE p()', 'BEGIN', '  SELECT 1;', 'END;', '', '-- note', 'SELECT 550;'), '550', 'SELECT 1', 'SELECT 2'], ['a.sql', rows('CREATE FUNCTION f() RETURNS int AS $$', '  SELECT 1;', '$$ LANGUAGE sql;', '', 'CREATE TABLE a (', '  b int DEFAULT 550', ');'), '550', 'SELECT 1', 'SELECT 2'],
    ['a.sql', rows('with x as (select 1)', 'insert into fees select a from x', '', 'select 550'), '550', 'select a', 'select c'], ['a.sql', rows('with x as (select 1)', 'update fees set a = 1', '', 'select 550'), '550', 'a = 1', 'a = 2'], ['ci.yml', rows('job:', '  run:', '    a: 1', '    b: 1', '    c: 1', '    d: 1', '  name: 550'), '550', 'a: 1', 'a: 2'],
    ['.gitlab-ci.yml', rows('deploy:', '  script:', '    - a', '    - b', '    - c', '    - ./deploy.sh 550', '  tags:', '    - x'), '550', '- x', '- y'], ['a.sql', rows('select a', 'from b', '', 'select c', 'from d', 'where e >= 550'), '550', 'from b', 'from x'], ['templates/a.yaml', rows('{{- if .Values.a }}', 'a: 1', '{{- end }}', 'b: 1', 'c: 1', 'd: 1', 'fee: 550'), '550', '.Values.a', '.Values.b']], 'same')
})

test('how something looks, a remark and another part of the file do not call for another look', () => {
  const rows = (...lines) => lines.join('\n') + '\n', cs = rows('class A {', '    int Fee(int total) {', '        var limit = 5000; // yen', '        Audit(total);', '        Log(total);', '        Notify(total);', '        return total >= limit ? 0 : 550;', '    }', '}'), vue = rows('<template>', '  <div class="cart mt-4" style="color: red" :class="size">', '    <p>a</p>', '    <p>b</p>', '    <p>c</p>', '    <p>550</p>', '  </div>', '</template>'), jsx = rows('const A = () => (', '  <ul className="big" hidden={gone}>', '    <li>a</li>', '    <li>b</li>', '    <li>c</li>', '    <li>550</li>', '  </ul>', ')')
  for (const [path, text, from, to, why] of [['a.cs', cs, '// yen', '// in yen', 'remarks'], ['a.cs', cs, ' // yen', '', 'remarks'], ['a.cs', cs, 'Audit(total);', 'Audit(total); // TODO', 'remarks'], ['a.cs', cs, 'int total) {', 'int total) { /* free */', 'remarks'], ['a.js', cs.replace('class A {\n    int Fee(int total)', 'class A {\n    fee(total)'), 'total) {', 'total) { /* free */', 'remarks'],
    ['a.vue', vue, 'mt-4', 'mt-6', 'remarks'], ['a.vue', vue, '"color: red"', '"color: blue"', 'remarks'], ['a.vue', vue, 'class="cart mt-4" ', '', 'remarks'], ['a.vue', vue.replace('class="cart mt-4" ', '\n    class="cart"\n    '), '    class="cart"\n', '', 'remarks'], ['a.jsx', jsx, '"big"', '"small"', 'remarks'], ['a.cs', rows('#pragma warning disable CS1', cs), 'CS1', 'CS2', 'remarks'],
    // Behind the end of a routine another statement begins, whatever the routine is made of.
    ['a.sql', rows('CREATE FUNCTION a() RETURNS int AS $$', 'BEGIN', '  RETURN 1;', 'END;', '$$ LANGUAGE plpgsql;', '', 'CREATE TABLE fees (', '  amount int DEFAULT 550', ');', '', 'CREATE TABLE other (', '  note text', ');'), 'note text', 'memo text', 'code'], ['a.sql', rows('CREATE VIEW a AS', 'SELECT 1;', '', 'SELECT 550;', '', 'SELECT 2;'), 'SELECT 2', 'SELECT 3', 'code'],
    ['page.php', rows('<?php head(); ?>', '<div>', '  <p>a</p>', '  <p>b</p>', '  <p>550</p>', '  <p>c</p>', '  <p>d</p>', '  <p>e</p>', '</div>', '<p>News</p>', '<?php foot(); ?>'), 'News', 'Old news', 'code'], ['config.php', rows('<?php', 'return array(', "    'fee' => 550,", "    'a' => 1,", "    'b' => 1,", "    'c' => 1,", "    'd' => 1,", "    'mail' => 'x',", ');'), "'x'", "'y'", 'code']]) {
    const { state, elsewhere } = after(path, text, '550', from, to); assert.deepEqual([state, elsewhere], [to || !from.includes('\n') ? 'same' : 'moved', why], `${path}: ${from}`)
  }
  // A look that hides something, or that a program works out, is more than a look.
  const page = rows('<div class="cart">', '  <p>a</p>', '  <p>b</p>', '  <p>c</p>', '  <p>550</p>', '</div>')
  all([['a.vue', vue, '550', 'mt-4', 'd-none'], ['a.vue', vue, '550', 'color: red', 'display: none'], ['a.vue', vue, '550', ':class="size"', ':class="wide"'], ['a.jsx', jsx, '550', '"big"', '"big hidden"'], ['a.jsx', jsx, '550', '{gone}', '{!gone}'], ['a.jsx', jsx.replace('"big"', '{big}'), '550', '{big}', '{small}'], ['a.html', page, '550', 'class="cart"', "class='cart is-hidden'"], ['a.erb', page.replace('"cart"', '"cart <%= free %>"'), '550', '<%= free %>', '<%= paid %>'], ['a.liquid', page.replace('"cart"', '"cart {{ free }}"'), '550', '{{ free }}', '{{ paid }}'], ['a.cshtml', page.replace('"cart"', '"cart @free"'), '550', '@free', '@paid']], 'around')
  // Another case of a switch, before the one that was found, holds nothing of it. Neither does a remark behind the head.
  const scope = text => { const lines = text.split('\n'); return scopeOf(lines, lines.findIndex(line => line.includes('legacyFee')) + 1, 'a.js') }, cases = rows('function a(b) { // old', '  switch (b) {', '    case 1:', '      return x()', '    case 2:', '      return legacyFee()', '  }', '}')
  for (const [from, to] of [['    case 2:', '    case 3:\n      return y()\n    case 2:'], ['case 1:', 'case 1: // first'], ['// old', '// new'], [' // old', '']]) assert.equal(scope(cases), scope(cases.replace(from, to)), from)
  assert.notEqual(scope(cases), scope(cases.replace('case 2', 'case 4'))); assert.notEqual(scope(cases), scope(cases.replace('switch (b)', 'switch (c)')))
})

test('a file with tens of thousands of entries is read entry by entry, and quickly', () => {
  const list = n => ['[ {', ...Array.from({ length: n }, (_, i) => [`  "id" : ${i},`, `  "a" : 1,`, `  "b" : 1,`, `  "c" : 1,`, `  "fee" : ${550 + i}`, '}, {']).flat().slice(0, -1), '} ]', ''], big = list(20000), at = big.findIndex(line => line.includes(': 15550')), now = quoted('a.json', big, at), first = quoted('a.json', big, 5)
  assert.deepEqual([now(big.with(at - 4, '  "id" : 7,')), now(big.with(at - 10, '  "id" : 7,')), now(big.with(at + 2, '  "id" : 7,')), first(big.with(1, '  "id" : 7,')), first(big.with(7, '  "id" : 7,'))], ['around', 'same', 'same', 'around', 'same'])
  const few = ['const a = [{', '  x: 1', '}, {', '  y: 2', '}]'], between = lines => scopeOf(lines, 3, 'a.js'); assert.deepEqual([between(few) === between(few.with(1, '  x: 3')), between(few) === between(few.with(0, 'const b = [{'))], [true, false])
  // A page on one line, with a remark in each of its parts
  const page = '<li class="item"><a href="/a">Item <!-- -->1<!-- --> yen</a></li>'.repeat(12000) + '<p>free from 5000</p>', start = Date.now(), item = { lines: [1, 1], excerpt: '…' + page.slice(-400), expect: '5000', ...describe('a.html', [page, ''], [page, ''], [1, 1], '…' + page.slice(-400), '5000') }; assert.equal(compare(item, 'a.html', Buffer.from(page + '\nx\n'), Buffer.from(page + '\n')).state, 'same'); assert.ok(Date.now() - start < 4000, `${Date.now() - start} ms`)
  // Neither "#if" nor the lines above a line are worked out again for every line that is found.
  const header = Array.from({ length: 60000 }, (_, i) => i % 10 === 0 ? '#ifdef A' + i : i % 10 === 9 ? '#endif' : `#define FEE_${i} ${i}`), chain = ['def fee(x):', ...Array.from({ length: 4000 }, (_, i) => [`    ${i ? 'elif' : 'if'} x == ${i}:`, `        return fee(${i})`]).flat()], rows = ['export const rows = [{', ...Array.from({ length: 8000 }, (_, i) => [`  id: ${i},`, `  fee: ${i}`, '}, {']).flat(), '}]']
  const deep = [...Array.from({ length: 3000 }, (_, i) => ' '.repeat(i) + '{ "a": ['), ' '.repeat(3000) + '"fee"', ...Array.from({ length: 3000 }, (_, i) => ' '.repeat(2999 - i) + ']}')], began = Date.now(); scopeOf(deep, 3001, 'a.json'); assert.ok(Date.now() - began < 3000, `${Date.now() - began} ms`)
  for (const [path, lines] of [['a.h', header], ['a.py', chain], ['a.js', rows]]) { const began = Date.now(); for (let n = lines.length - 3000; n < lines.length; n++) scopeOf(lines, n, path); assert.ok(Date.now() - began < 10000, `${path}: ${Date.now() - began} ms`) }
})
