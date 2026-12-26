// Words that would tell an outsider which project is being investigated. No list of them is complete,
// so a text that leaves stops at the certain ones and shows the doubtful ones to a person.
import { hostOf, isOfficial } from './kinds.mjs'
import { readAddress } from './links.mjs'

const R = String.raw

const TICKET = /\b[A-Z][A-Z0-9_]+-\d+\b/g, NUMBER = /(?<![\w&/#])#\d{2,6}\b/g
// Standards and products look like tickets: UTF-8, SHA-256, ISO-8601, GPT-4.
const STANDARD = /^(?:UTF|UCS|ISO|IEC|IEEE|JIS|RFC|CVE|CWE|CVSS|SHA|MD|AES|RSA|DES|TLS|SSL|HTTP|HTML|CSS|ECMA|ES|IE|WCAG|PEP|JSR|KB|CP|EUC|IPV|FIPS|NIST|ANSI|PCI|SOC|PDF|USB|WIN|MP|GPT|COVID)-/
// Machines, private addresses, shared folders, mail addresses, and the folders of somebody's computer.
const PLACE = new RegExp([R`(?<![\w.-])(?:[\w-]+\.)+(?:local|localdomain|internal|intranet|intra|corp|lan)(?![\w-]|\.\w)`, R`(?<![\w:])f[cd][0-9a-f]{2}(?::[0-9a-f]{0,4}){2,7}(?![\w:])`, R`\b(?:10|127)(?:\.\d{1,3}){3}\b|\b192\.168(?:\.\d{1,3}){2}\b|\b172\.(?:1[6-9]|2\d|3[01])(?:\.\d{1,3}){2}\b`, R`\\\\[\w.-]+\\[\w$.-]+`,
  // "react@18.2.0" names a version and ".env.local" a file that everybody has.
  R`(?<![\w.+-])[\w.+-]+@(?!\d+\.)[\w-]+(?:\.[\w-]+)*\.[a-z]{2,24}\b`, R`\b[a-z]:[\\/](?!(?:program files|windows|programdata|inetpub|users[\\/]public|te?mp|path)\b)[^\s\\/:*?"<>|]+[\\/][^\s"'<>|]*`, R`(?<![\w.~])/(?:home|users)/(?!(?:user|username|you|me|runner|node|app|name)\b)[\w.-]+(?:/[^\s"'<>|]*)?`].join('|'), 'gi')
// The same on every machine, or no address at all but a version such as 10.1.0.0.
const NOWHERE = /^127\.|\.0\.0$|^(?:host|gateway)\.docker\.internal$|^(?:kubernetes\.default\.svc\.)?cluster\.local$|@example\.(?:com|org|net)$|^git@(?:github\.com|gitlab\.com|bitbucket\.org|codeberg\.org|ssh\.dev\.azure\.com)$/i
const HOST = /\b(?:[\w-]+\.)+(?:com|net|org|jp|io|dev|app|cloud|info|biz|co|ai)\b/gi
// Names such as OrderService, get_price or FREE_LIMIT, not ordinary words.
const IDENTIFIER = /\b(?:[a-z]+[A-Z]\w*|[A-Z][a-z0-9]+[A-Z]\w*|\w+_\w+)\b/g
const HASH = /(?<![\w-])[0-9a-f]{7,40}(?![\w-])/gi
const PATHS = [/[\w.@-]+(?:[\\/][\w.@-]+)+/g, /[\p{L}\p{N}_.@-]+(?:[\\/][\p{L}\p{N}_.@-]+)+/gu]
const CODE_FILE = /[\w.-]+[\\/][\w.\\/-]+\.\w{1,6}\b|\b[\w-]+\.(?:cs|vb|fs|js|mjs|cjs|ts|tsx|jsx|vue|svelte|py|rb|php|java|kt|go|rs|swift|c|cc|cpp|h|hpp|sql|cshtml|vbhtml|razor|as[cphm]x|asax|liquid|config|json|ya?ml|xml|toml|ini|env|properties|resx|csproj|vbproj|sln|sh|ps1|bat)\b/gi
const PRODUCT = /^(?:node|deno|bun|vue|next|nuxt|react|express|angular|ember|backbone|three|d3|chart|moment|day)\.js$|^(?:iPhone|iPad|iOS|iCloud|macOS|PayPal|PayPay|YouTube|LinkedIn|TikTok|eBay|FedEx|MasterCard|GitHub|GitLab|JavaScript|TypeScript|PowerPoint|OneDrive|SharePoint|WordPress|MySQL|PostgreSQL|MariaDB|MongoDB|GraphQL|OAuth)$/i
const URL_LIKE = /(?:https?:\/\/)?(?:[\w-]+\.)+[a-z]{2,}(?:\/[^\s)<>\]]*)?/gi
// A path of nothing but such words is found in many projects: config/database.yml, src/index.ts.
const USUAL = new Set(('app apps api assets bin build client config controllers database db dev docs environment index init lib libs main middleware migrations models package pages ' +
  'public routes schema scripts server settings setup spec src static styles templates test tests tsconfig views web www _app _document readme license ' +
  'appsettings launchsettings program startup global nuget directory packages assemblyinfo application bootstrap logback log4j2 pom gradle gradlew manifest androidmanifest info composer artisan phpunit gemfile rakefile podfile cargo go ' +
  'docker-compose compose dockerfile makefile requirements pyproject manage wsgi asgi urls admin forms tasks conftest tox pipfile next nuxt vite vitest webpack rollup babel jest playwright cypress eslint prettier stylelint postcss tailwind turbo gulpfile gruntfile ' +
  'firebase netlify vercel changelog contributing security codeowners favicon logo robots sitemap openapi swagger utils helpers constants types common base core home login error layout header footer menu .env .gitignore .gitattributes .editorconfig .npmrc .github workflows ' +
  'package-lock npm-shrinkwrap pnpm-lock pnpm-workspace yarn bun uv poetry pdm lerna nx renovate dependabot mkdocs wrangler nginx httpd apache2 php my postgresql pg_hba redis supervisord crontab hosts host local service-worker deployment ingress service configmap kustomization values chart skaffold helmfile ' +
  'variables outputs versions providers terraform azure-pipelines buildspec appspec serverless samconfig cdk procfile jenkinsfile architecture overview usage faq roadmap notice authors claude agents gemini skill hooks plugin marketplace mcp .mcp .claude .codex .copilot copilot-instructions .agents .cursor .vscode .idea .devcontainer devcontainer ' +
  'launch extensions action release deploy ci lint codeql .babelrc .eslintrc .prettierrc .nvmrc .dockerignore .htaccess .tool-versions machine nlog log4net phpcs phpstan wp-config google-services proguard-rules gradle-wrapper').split(' '))
const isUsual = path => path.toLowerCase().split(/[\\/]/).every(part => USUAL.has(part.replace(/(?<!^)\..*$/, '')))
// Names that say nothing about a project.
const MACHINE = /\[bot\]$|^(?:git(?:hub|lab)(?:[ -](?:actions|ci|copilot))?|azure[ -](?:devops|pipelines)|bitbucket(?:[ -]pipelines)?|circleci|travis(?:[ -]ci)?|docker|dependabot|renovate|root|admin(?:istrator)?|developer|dev|user|guest|anonymous|nobody|ubuntu|vagrant|automation|release|bot|test|build|jenkins|system|unknown|ci)$|^(?:claude|codex|copilot|cursor|gemini|devin|jules|aider)(?:[ -](?:code|ai|agent|bot|cli|opus|sonnet|haiku|fable|\d).*)?$/i

const foreign = name => /[^\x00-\x7f]/.test(name)
const escape = word => word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
const officialOf = q => [...(q.official ?? []), ...(q.matrix?.options ?? []).flatMap(o => o.official ?? [])]
const unique = list => [...new Set(list ?? [])]

function privateWords(ledger, hits, repos) {
  const sure = new Set(), short = new Set()
  for (const repo of repos.values()) {
    // A short Latin name such as "csv" is also an ordinary word. Two Japanese characters are already a name.
    for (const name of repo.privateNames()) (name.length >= (foreign(name) ? 2 : 4) ? sure : short).add(name)
    for (const name of repo.authors().filter(name => !MACHINE.test(name))) {
      const parts = name.split(/\s+/)
      // "Will" is also a word, and a family name alone may belong to somebody else.
      if (foreign(name) || parts.length > 1 || name.length >= 5) sure.add(name)
      if (foreign(name)) sure.add(parts.join(''))
      for (const part of parts) if (part.length >= (foreign(part) ? 2 : 4)) short.add(part)
      if (/^\p{Script=Han}{3,5}$/u.test(name)) short.add(name.slice(0, 2))
    }
  }
  for (const item of [...ledger.evidence, ...hits]) if (item.path?.includes('/')) sure.add(item.path)
  for (const [ticket] of `${ledger.origin} ${ledger.request}`.matchAll(TICKET)) if (!STANDARD.test(ticket)) sure.add(ticket)
  // A name that belongs to an official place is public.
  const open = new Set(ledger.questions.flatMap(officialOf).join(' ').toLowerCase().split(/[^\w-]+/))
  return [...[sure, short].map(words => [...words].filter(word => !open.has(word.toLowerCase()))), open]
}

// Files of the project that a reader outside knows nothing about. Everybody has a package.json.
const ownFiles = repos => [...new Set(repos.flatMap(repo => repo.paths().map(path => path.split('/').at(-1))))].filter(name => /.\.\w+$/.test(name) && name.length >= (foreign(name) ? 4 : 6) && !isUsual(name))
// Written apart, together or with another sign: "Acme Shop" and "acmeShop" are acme-shop.
const otherwise = name => { const parts = name.split(/[-_.\s]+|(?<=[a-z0-9])(?=[A-Z])/).filter(Boolean); return parts.length > 1 && parts.join('').length >= 6 ? new RegExp(`(?<![\\w-])${parts.map(escape).join('[-_.\\s]*')}(?![\\w-])`, 'i') : null }

// File names and identifiers of the project. They may also be names of a public library. A class is mostly called like its file.
function ownWords(ledger, hits, repos) {
  const words = new Set([...ledger.evidence, ...hits].filter(item => item.path).map(item => item.path.split('/').at(-1)))
  for (const repo of repos) for (const path of repo.paths()) { const name = path.split('/').at(-1).replace(/\..*$/, ''); if (name.length >= 6 && name.match(IDENTIFIER)?.[0] === name) words.add(name) }
  for (const item of ledger.evidence) for (const [name] of (item.excerpt ?? '').matchAll(IDENTIFIER)) if (name.length >= 5) words.add(name)
  return [...words]
}

// Full-width letters read like the others: ＰＲＯＪ－７７ is PROJ-77.
const plainly = text => text.normalize('NFKC')
function wordsIn(text, words) {
  const low = text.toLowerCase()
  return words.filter(word => { const plain = plainly(word); return low.includes(plain.toLowerCase()) && new RegExp(`(?<!\\w)${escape(plain)}(?!\\w)`, 'i').test(text) })
}

// stop: must not leave. look: a person decides. told: the user allowed it. `strict` is for readers outside the team, who need no name of the code.
export function namesIn(given, { ledger, hits }, repos, { strict = false } = {}) {
  const full = plainly(given)
  // Only the declared place is public. Another owner on the same host is not, and "github.com" alone does not open the repository of the project.
  const all = [...repos.values()], plain = url => url.toLowerCase().replace(/^https?:\/\//, '').replace(/^www\./, ''), mine = all.flatMap(repo => repo.remotes()).map(remote => `${remote.host}/${remote.path}`.toLowerCase().split('/').slice(0, 3).join('/'))
  const declared = ledger.questions.flatMap(officialOf).map(entry => plain(entry).replace(/\/$/, ''))
  const text = full.replace(URL_LIKE, url => ledger.questions.some(q => isOfficial(/^https?:/i.test(url) ? url : 'https://' + url, q)) && !mine.some(own => (plain(url) + '/').startsWith(own + '/') && !declared.some(entry => entry.includes('/') && own.startsWith(entry))) ? '' : url)
  const [sure, short, open] = privateWords(ledger, hits, repos)
  const own = wordsIn(text, ownWords(ledger, hits, all)).filter(word => !open.has(word.toLowerCase()) && !PRODUCT.test(word)), files = wordsIn(text, ownFiles(all))
  // Pages that the ledger cites are public. Any other host may be one of ours.
  const cited = new Set(ledger.evidence.filter(e => e.url).map(e => hostOf(e.url))), hosts = unique(text.match(HOST)).filter(host => !cited.has(host.toLowerCase().replace(/^www\./, '')) && !/^example\.(?:com|org|net)$/i.test(host))
  const tickets = unique(text.match(TICKET)).filter(ticket => !STANDARD.test(ticket))
  // A page of a repository may open for its members only.
  const members = unique(ledger.evidence.filter(e => e.url && full.includes(e.url)).flatMap(e => { const at = readAddress(e.url); return at?.server ? [`${at.host}/${at.path}`] : [] }))
  const hashes = unique(text.match(HASH)).slice(0, 50).filter(hash => (strict && /\d/.test(hash) && /[a-f]/i.test(hash)) || all.some(repo => repo.hasCommit(hash)))
  // The address of a page may end in a path of the project. Two parts such as "docs/api" can be chance.
  const endings = path => [path, ...path.split(/[\\/]/).map((_, i, parts) => parts.slice(i + 1)).filter(rest => rest.length >= 3).map(rest => rest.join('/'))]
  const paths = unique(PATHS.flatMap(rule => text.match(rule) ?? [])).flatMap(path => endings(path).find(end => all.some(repo => repo.holds(end))) ?? [])
  const stop = [...wordsIn(text, sure), ...(text.match(PLACE) ?? []).filter(place => !NOWHERE.test(place)), ...hashes, ...paths.filter(path => !isUsual(path)), ...files]
  const look = [...wordsIn(text, short), ...[...sure, ...short].flatMap(name => otherwise(name)?.exec(text)?.[0] ?? []), ...tickets, ...(text.match(NUMBER) ?? []), ...own, ...hosts, ...members, ...paths.filter(isUsual)]
  if (strict) {
    stop.push(...own, ...tickets, ...(text.match(CODE_FILE) ?? []).filter(word => !PRODUCT.test(word)))
    look.push(...(text.match(IDENTIFIER) ?? []).filter(word => !PRODUCT.test(word)))
  }
  // The user may tell a customer the name of a product or the address of the support.
  const told = new Set(ledger.questions.flatMap(q => q.public ?? []).map(word => word.toLowerCase())), free = word => told.has(word.toLowerCase()), seen = word => low.includes(word.toLowerCase())
  const low = full.toLowerCase(), kept = unique(stop).filter(word => !free(word))
  return { stop: kept, look: unique(look).filter(word => !free(word) && !kept.some(other => other.toLowerCase() === word.toLowerCase())), told: unique(ledger.questions.flatMap(q => q.public ?? [])).filter(seen) }
}
