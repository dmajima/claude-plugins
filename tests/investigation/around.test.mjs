// Whoever quotes one line of a function, a statement or an entry of data relies on its other lines. Change each of them and see that it is told.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { commentsIn } from '../../plugins/investigation/references/scripts/ledger/comments.mjs'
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
