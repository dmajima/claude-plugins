// Use after redaction. The input and any private details stay off the command line.
import { readFileSync } from 'node:fs'

const input = readFileSync(0, 'utf8')
const check = process.argv[2] === '--check'
const unsafeMarkup = /<img\b|!?\[[^\]]*]\(\s*(?:javascript|data|vbscript|file):|!\[[^\]]*]\(\s*https?:/i
if (unsafeMarkup.test(input)) {
  console.error('Unsafe markup in comment')
  process.exit(1)
}
let fence = ''
const escaped = input.split('\n').map(line => {
  const marker = /^ {0,3}(`{3,}|~{3,})(.*)$/.exec(line)
  if (fence) {
    if (marker && marker[1].startsWith(fence) && !marker[2].trim()) fence = ''
    return line
  }
  if (marker) {
    fence = marker[1]
    return line
  }
  // Retain intentional Markdown links and inline code.
  return line.replace(/\[[^\]\n]*]\([^)]+\)|`[^`]*`|(?<![\\\w])(?:[#!]\d+|@[A-Za-z0-9_./-]+)/g,
    token => /^[#@!]/.test(token) ? '\\' + token : token)
}).join('\n')
if (check) {
  if (escaped !== input) {
    console.error('Unescaped issue or user reference')
    process.exitCode = 1
  }
} else process.stdout.write(escaped)
