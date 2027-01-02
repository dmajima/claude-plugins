// Adds up the stock of each warehouse. Usage: node src/summary.js stock.csv
import { readFileSync } from 'node:fs'

const totals = new Map()
for (const line of readFileSync(process.argv[2], 'utf8').trim().split(/\r?\n/).slice(1)) {
  const [warehouse, , count] = line.split(',')
  totals.set(warehouse, (totals.get(warehouse) ?? 0) + Number(count))
}
for (const [warehouse, total] of totals) console.log(warehouse + ',' + total)
