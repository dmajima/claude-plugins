// Where the values of secrets stand in a text. secrets.mjs judges names and values, this module knows the ways in which the two are written together.
import { commentsIn, familyOf, kindName } from './comments.mjs'
import { formats, isSecret, isWords, keyword, looksMade, placed, secrecy, shapes, typed } from './secrets.mjs'

const R = String.raw, rule = (source, flags = 'dgi') => new RegExp(source, flags)
const NAME = R`(?<![\w.$@-])(?:\$env:)?(?<name>[\w.$@-]{1,200})`, SPOKEN = R`(?<name>(?:パスワード|パスフレーズ|パスコード|暗証番号|シークレット(?:キー)?|秘密鍵|合言葉|ＰＷ|トークン|(?:API|アクセス|秘密|共有|署名|マスター|認証|ライセンス|暗号化?)\s?キー))(?:[（(][^（）()\r\n]{1,20}[）)])?`
// "API key" and "Access Key" are names of two words.
const TWO = R`(?:(?:api|access|secret|private|client|account|signing|encryption|shared|master)[ ])?`
const QUOTED = R`(?:[@$]{1,2}|[rubfln]{1,2})?(?<q>["'\x60])(?<value>(?:\\.|(?!\k<q>)[^\\\r\n])+)(?=\k<q>)`

// ---- Side by side in any text: password = "…", "password": "…", const password: string = "…", setPassword("…"), storePassword '…'
const beside = [
  rule(NAME + R`(?:["'\])]*\s*(?::\s*[&*]?[A-Za-z][\w.<>[\]|?]{0,40}\s*|\{[^{}\n]{0,80}\}\s*)?(?:=>|:=|[?+|]{0,2}=|!?={2,3}|:|\|\||\?\?|\bor\b)\s*(?:\\\r?\n\s*)?|\s+(?:as\s+)?string\s*=\s*)` + QUOTED), rule(R`(?<![\w.$@-])(?!pass\b)(?<name>[\w.$@-]{0,199}[\w$@-])(?:\s*\(\s*|[ \t]+)` + QUOTED),
  // Handed to a function beside its name, and compared: define('DB_PASSWORD', '…'), headers.set("X-Api-Key", "…"), password.equals("…")
  rule(R`(?:\b|_)(?:define|(?:get|set|put)?_?env(?:iron(?:ment)?(?:\.get|variable)?)?|get\w*|set\w*|add\w*|put|fetch|append|header)\s*\(\s*["'](?<name>[\w.-]{1,200})["']\s*,\s*` + QUOTED), rule(R`(?<![\w.$@-])(?<name>[\w.$@-]{1,200}?)\.(?:equals\w*|compareTo\w*)\s*\(\s*` + QUOTED),
  // What to take when nothing is given: getenv("DB_PASSWORD") ?: "…", .unwrap_or("…"), .orElse("…"), default="…", | default('…'), fetch("DB_PASSWORD") { "…" }
  rule(NAME + R`(?:<[\w-]+>)?["'\])}]*\s*(?:\?:|\/\/|\.(?:unwrap_or(?:_else)?|or_else|orElse(?:Get)?|getOrElse|getOrDefault|default|fallback)\s*\((?:\s*\|_?\||\s*\(\)\s*->)?|(?:,\s*[\w.]+\s*=\s*[^,()"']{1,60})?,\s*default(?:_value)?\s*=|\|\s*default(?:\s*\(|\s)|\{(?=\s*["'][^"'{}]*["']\s*\}))\s*` + QUOTED),
  // One step further in: "password": ["…"], "credentials": { "value": "…" }
  rule(NAME + R`["']?\s*[:=]\s*(?:[[(]|\{\s*["']?(?:value|text|data|plain|raw)["']?\s*:)\s*` + QUOTED),
  // Handed to a function that hashes or encodes it: 'password' => Hash::make('…'), password = MD5('…'), .password(encoder.encode("…"))
  rule(NAME + R`["'\]]*\s*(?:=>|[?|]{0,2}[:=]|\()\s*(?:(?:await|new|yield)\s+)?(?<callee>[\w$\\.:>-]{1,80}(?:\(\)[\w$\\.:>-]{1,60})?)\s*\(\s*(?:[\w$.>-]{1,60}\s*,\s*)?` + QUOTED),
  // password.set("…"), and what a test types into a field: fill('#password', '…'), $('#password').val('…'), getElementById('password').value = '…'
  rule(NAME + R`\.(?:set|val|value|setValue)\s*\(\s*` + QUOTED), rule(R`(?:\b|_)(?:fill|type|input|send_?keys)\w{0,20}\s*\(\s*["'](?:[#.]|\w*\[name=["']?)?(?<name>[\w-]{1,200})["'\]]*\s*,\s*` + QUOTED), rule(R`["'](?:[#.]|\w*\[name=["']?)?(?<name>[\w-]{1,200})["'\]]*\s*\){1,3}\s*\.(?:val|value|type|fill|send_?keys|set(?:value|text|input)?)\s*(?:=|\()\s*` + QUOTED),
  // user.type(screen.getByLabelText('Password'), '…'), fill_in 'password', with: '…'
  rule(R`(?:\b|_)(?:fill|type|input)\w{0,20}\s*\(\s*[\w.$]{1,80}\(\s*["'](?<name>[\w -]{1,60})["'][^()\n]{0,60}\)\s*,\s*` + QUOTED), rule(R`\bfill_in\s*\(?\s*["'](?<name>[\w -]{1,60})["']\s*,\s*with:\s*` + QUOTED),
  // The arguments of a container: ["--password", "…"]
  rule(R`["']--?(?<name>[a-z][\w-]{0,60})["']\s*,\s*(?!["']-)` + QUOTED),
  // JSON inside a string or a log, a number, and the default of a variable
  rule(NAME + R`\\+["']\s*[:=]\s*\\+["'](?<value>(?:(?!\\+["'])[^\r\n])+)(?=\\+["'])`), rule(NAME + R`\\+["']\s*[:=]\s*(?<value>[^\s"'\\,}&]+)`), rule(NAME + R`["']\s*:\s*(?<value>\d{4,20})(?=\s*[,}\]\r\n])`), rule(R`\$\{(?<name>[\w.]{1,200}):?[-=?+:]?(?<value>[^{}"'\s]+)(?=\})`),
  // Neighbours in XML and on a page
  /&lt;(?<name>[\w:.-]{1,100})(?:\s[^&]*)?&gt;(?<value>[^&\s]+)(?=&lt;\/)/dg, /<key>(?<name>[^<]{1,200})<\/key>\s*<string>(?<value>[^<]+)/dgi, /<(?:t[hd]|dt|label|strong|b)\b[^<>]*>\s*(?<name>[^<>]{2,60}?)\s*[:：]?\s*<\/\w+>\s*<(?:td|dd|code|span)\b[^<>]*>\s*(?:<code>)?(?<value>[^\s<>\x80-\uffff]{4,200})(?=\s*<\/)/dgi,
  // <name>db.password</name> <value>…</value>, <param-name>…</param-name> <param-value>…</param-value>, with another element between them at most
  /<(?:[\w:.-]{0,60}[-_:.])?(?:name|key)>\s*(?<name>[^<>]{1,200}?)\s*<\/[\w:.-]{1,80}>\s*(?:<!--[^<>]{0,300}-->\s*)?(?:<(?<other>[\w:.-]{1,60})>[^<>]{0,300}<\/\k<other>>\s*){0,2}<(?:[\w:.-]{0,60}[-_:.])?(?:value|string|text)\b[^<>]{0,200}>\s*(?:<!\[CDATA\[)?(?<value>[^<]{1,2000}?)(?=\s*(?:\]\]>|<))/dgi,
  // Lists of names and values, and the variable of a template
  rule(R`(?<![\w-])(?:name|key|\w{1,40}Key)["']?\s*[:=]\s*["']?(?<name>[\w.-]{1,200})["']?[ \t]*,?\s*["']?(?:value|\w{1,40}Value)["']?\s*[:=][ \t]*` + QUOTED), rule(R`(?<![\w-])(?:value|\w{1,40}Value)["']?\s*[:=][ \t]*` + QUOTED + R`["'],?\s*["']?(?:name|key|\w{1,40}Key)["']?\s*[:=]\s*["']?(?<name>[\w.-]{1,200})`),
  /\bvariable\s+"(?<name>[^"]{1,200})"\s*\{[^{}]*?\bdefault\s*=\s*"(?<value>[^"]+)(?=")/dg
]
// ---- Without quotation marks. In code this would be a call or a variable, so it counts only in settings, scripts and logs.
// Only the name is consumed, because a value may hold the next name: Environment=DB_PASSWORD=…
const assigned = rule(NAME + R`=(?=(?<value>(?!\$\()[^\s"'\x60,;&|<>()]+))`), header = rule(NAME + R`:[ \t]*(?=(?<value>[^\s"'\x60,;]+)\s*(?:$|[,;|]|\\[nrt]))`), option = /(?<![\w-])--?(?<name>[a-z][\w-]{0,60})(?:=|[ \t]+(?:[\\^`]\r?\n[ \t]*)?)["']?(?<value>[^\s"'`-][^\s"'`]*)/dgi
// "パスワード": "…", **パスワード**: …, 【パスワード】…
const named = rule(SPOKEN + R`["'\x60*_」』】\])）]{0,4}\s*(?:[:：=＝]|(?<=】))\s*[*_]{0,3}\s*["'\x60「『]?(?<value>[!-~]{4,200}?)(?=["'\x60」』\s]|[^!-~]|$)`)
const lines = [
  rule(R`^[ \t]*(?:[-+][ \t]*)?(?:(?:export|set|setx|env|arg|local|readonly|declare)[ \t]+)?["']?(?<name>[\w.$@-]{1,200})["']?[ \t]*[:?+]?(?:=>|[:=：＝](?!>))[ \t]*(?<value>[^\s"'#;](?:(?![ \t]+(?:[#;]|[^\x00-\x7f])|["'][,;]?[ \t]*$)[^\r\n])*)`, 'dgim')
]
const plain = [
  /^[ \t]*-[ \t]+["']?--?(?<name>[a-z][\w-]{0,60})["']?[ \t]*\r?\n[ \t]*-[ \t]+["']?(?<value>[^\s"'-][^\s"']*)/dgim,
  /^[ \t]*(?:SetEnv|setenv|env|export|setx?|fastcgi_param|uwsgi_param|proxy_set_header|add_header|RequestHeader[ \t]+set)[ \t]+["']?(?<name>[\w.-]{1,200})["']?[ \t]+["']?(?<value>[^\s"';=][^\s"';]*)/dgim,
  // A block of text, a value on the next line, and a list in braces
  /^(?<indent>[ \t]*)(?:-[ \t]+)?["']?(?<name>[\w.-]{1,200})["']?[ \t]*:[ \t]*[|>][+-]?[ \t]*\r?\n(?<value>(?:\k<indent>[ \t]+[^\r\n]*(?:\r?\n|$))+)/dgim, /^(?<indent>[ \t]*)(?:-[ \t]+)?["']?(?<name>[\w.-]{1,200})["']?[ \t]*:[ \t]*\r?\n(?:[ \t]*(?:#[^\r\n]*)?\r?\n){0,20}\k<indent>[ \t]+(?:(?:value|text|data|plain|raw|default)[ \t]*:[ \t]*["']?)?(?<value>(?!-[ \t]|["']?[\w.$-]+["']?[ \t]*:|[#{[|>&*!"'])\S[^\r\n"']*)/dgim,
  /(?:(?<![$#%{])\{|,)\s*["']?(?<name>[\w.-]{1,200})["']?\s*:[ \t]*(?<value>[^\s"',{}[\]]+)(?=\s*[,}])/dgi, /(?<![\w.-])(?<name>[\w.-]{1,200})["']?\s*:\s*\{\s*["']?(?:value|text|data|plain|raw)["']?\s*:[ \t]*(?<value>[^\s"',{}[\]]+)/dgi,
  /(?<![\w-])name["']?\s*:\s*["']?(?<name>[\w.-]{1,200})["']?[ \t]*,?\s*["']?value["']?\s*:[ \t]*(?<value>[^\s#"'](?:(?![ \t]+#)[^\r\n])*)/dgi, /(?<![\w-])value["']?\s*:[ \t]*(?<value>[^\s#"'](?:(?![ \t]+#)[^\r\n])*?)(?:[ \t]+#[^\r\n]*|[ \t]*)\r?\n\s*["']?name["']?\s*:\s*["']?(?<name>[\w.-]{1,200})/dgi
]
// "password …" alone on its line, as in the settings of many servers, and "password: …" with one word up to the end of the line
// Where nginx and Apache pass a request on
const onward = /^(?:proxypass\w*|(?:proxy|fastcgi|uwsgi|scgi|grpc|memcached)_pass)$/i
const spaced = [/^[ \t]*(?!(?:proxy|fastcgi|uwsgi|scgi|grpc|memcached)_pass\b)(?<name>[\w.-]{1,200})[ \t]+(?<value>[^\s"'=:;#{][^\s;]*)[ \t]*;?[ \t]*(?:#[^\r\n]*)?$/dgim, /^(?:[^#;"'\r\n]*[ \t])?(?<name>[\w.-]{0,60}passw(?:or)?d)[ \t]+(?<value>[^\s"'=:;#{][^\s;]*)/dgim], ending = rule(R`(?<![\w.$@/-])(?<name>[\w.$@-]{1,200})[ \t]*(?:=>|[:=](?![-=+?>]))[ \t]*(?=(?<value>(?:(?![;,&][\w .-]{1,40}[=:])[^\s"'\x60<>」』）】。、])+)[ \t]*(?:$|[;,&」』）】。、]))`, 'dgim')
const memo = [rule(R`^[ \t\u3000]*(?:[・■●◆○*-][ \t\u3000]*)?` + SPOKEN + R`[ \t\u3000]+(?<value>[!-~]{4,200})[ \t\u3000]*$`, 'dgim'), /^[ \t]*(?<name>[\w.-]{1,200})[ ]*\t[ \t]*(?<value>[^\s"'=:;#{*][^\s;]*)[ \t]*$/dgim]
const LABEL = R`(?<![\w.$@-])(?<name>${TWO}[\w.$@-]{1,200})["'\]*_\x60]{0,3}\s*(?:=>|[:=：＝](?!>))[*_]{0,3}\s*(?:string\(\d+\)\s*)?`
const reported = rule(LABEL + R`["'\x60]?(?<value>[^\s"',;&\x60]+)`), encoded = rule(R`(?<![\w.$-])(?<name>[\w.-]{1,200})%3D(?<value>[^\s%&"']+)`)
// ---- In sentences. "The password is wrong" and 「パスワードは必須です」 tell nothing. Where a sentence can only mean the value, any word is one. Elsewhere it must look generated.
// "cannot pass it to …"
const VERBLESS = R`(?<![\w.$@-])(?!pass\b)(?<name>${TWO}[\w.$@-]{0,199}[\w$@-])`
const LINK = R`(?:\s+(?:hash|value|is|was|to|now|set|changed|reset|has|been|be|as))`, WHOSE = R`(?:\s+(?:hash|value|is|was|to|now|set|changed|reset|has|been|be|as|(?:for|of|on)\s+(?:(?:the|this|user|account|login)\s+)?[^\s"'\x60=:,;]{1,60}))`
// 「パスワードは次のとおりです。」 and "The password is as follows:" point at the value: behind them, or alone on the next line.
const POINTS = [SPOKEN + R`(?:[（(][^（）()]{1,40}[）)])?(?:は|が)?[、,]?\s*(?:次|以下|下記|こちら|これ)(?:の(?:とおり|通り|もの|値|文字列))?(?:です|でした|である|だ|になります|となります|を(?:使|ご?利用|入力|設定)[^。:：\s]{0,14})?`, VERBLESS + R`(?:\s?\([\w -]{1,40}\))?(?:\s+(?:for|of)\s+[\w .-]{1,40}?)?\s+(?:is|was)\s+(?:now\s+)?(?:as\s+follows|below|the\s+following|this|here)`]
const pointed = POINTS.map(words => rule(words + R`\s*(?:[:：。.]|->|→|⇒)\s*["'\x60「]?(?<value>[!-~]{4,200}?)(?=["'\x60」]?[.。]?\s*$)`, 'dgim'))
// "Enter your password here:" and "Password:" may also stand above a button, so behind them only a generated word is the value.
const pointing = [...POINTS.map(words => [words + R`\s*[:：。.]?\s*$`, 3]), [SPOKEN + R`\s*[:：]\s*$`, 1], [VERBLESS + R`(?:\s+(?:as\s+follows|below|here))?\s*[:.]\s*$`, 1]].map(([words, most]) => [new RegExp(words, 'i'), most])
const certain = [...pointed, rule(SPOKEN + R`(?:は|が)[、,]?\s*["'\x60「]?(?<value>[!-~]{4,200}?)(?=["'\x60」]?\s*(?:です|でした|である|だった|だ(?:。|$)))`), rule(SPOKEN + R`を\s*["'\x60「]?(?<value>[!-~]{4,200}?)(?=["'\x60」]?\s*(?:に|へ)\s*(?:変|更新|リセット|戻|差し替え|置き換え))`), rule(VERBLESS + LINK + R`{1,6}\s+(?=${QUOTED})`), rule(SPOKEN + R`\s*["'「](?<value>[!-~]{4,200}?)(?=["'」])`), rule(SPOKEN + R`\s*\x60(?<value>[^\s\x60._()\x80-\uffff]{4,200})(?=\x60)`)]
const likely = [rule(VERBLESS + WHOSE + R`{0,6}\s+(?=["'\x60]?(?<value>[^\s"'\x60,;()<>]{6,200})(?![\w(]))`), rule(SPOKEN + R`(?:は|が|を|には|として|について(?:は|も)?|\s*(?:->|→|⇒|[（(](?:[^（）()\x00-\x7f]{1,12}(?:は|[:：]))?))?[、,]?\s*["'\x60「]?(?<value>[^\s"'\x60\x80-\uffff]{6,200})`), rule(VERBLESS + R`\s*(?:->|→|⇒)\s*["'\x60]?(?<value>[^\s"'\x60,;()<>]{6,200})`)]
// "Use … as the password"
const handed = /\b(?:use|using|enter|type)\s+["'`]?(?<value>[^\s"'`,;()<>]{6,200})["'`]?\s+as\s+(?:(?:the|your|its|a|new|initial|temporary|default)\s+){0,3}(?:password|passphrase|passcode|secret|token)\b/dgi
// Log in as `admin` / `…`
const login = /(?:\b(?:log(?:ged)?\s?[io]n|sign(?:ed)?\s?in|logon)\b|ログイン|サインイン)(?:[\s:：は]|as|with|using|user|id|情報|名|には|用)*(["'`])[\w.@+-]{1,100}\1\s*\/\s*\1(?<value>[!-~]{3,200}?)(?=\1)/dgi
const couple = [rule(R`\b(?:id|user(?:name)?|login|account|mail)\s*[/／・]\s*(?:pw|pwd|pass(?:word)?|パスワード)\s*[:：=は]?\s*["'\x60「]?[^\s/／"'\x60]{1,100}\s*[/／]\s*(?<value>[!-~]{3,200})`), rule(R`(?:ユーザー?(?:名|ID)?|ログイン(?:名|ID)?|アカウント|メール(?:アドレス)?)\s*[/／・と]\s*パスワード\s*[:：=は]?\s*["'\x60「]?[!-~]{1,100}?\s*[/／]\s*(?<value>[!-~]{3,200})`)]
// "- password: `…` (production)" gives a value, "password: must hold a digit" does not.
const sentence = rule(R`(?<![\w.$@-])(?<name>${TWO}[\w.-]{1,200})[*_\x60]{0,3}(?:\s?\([\w -]{1,40}\)[*_\x60]{0,3})?(?<sign>\s*(?:::|[:：=＝])(?:[*_]{1,3}|<\/\w{1,10}>)?\s*)(?:\*{1,2}|_{1,2})?(?<open>[\x60"「])?(?<value>(?![*&])[!-~]{4,200}?)(?=(?<end>[\x60"」*]|\s*$|\s*[^\x00-\x7f]|\s+[/|(]|\s*(?:\*\/|-->))|\s)`)
// The part of a line that talks to people. A wrong guess only means that a line of code is read as a sentence too.
const remark = /(?:^\s*(?:\/\/+|\/\*+|\*+(?=\s)|#+|;+|--+|'|%+|<!--|@\*|rem\s)|[\s;,(){}>](?:\/\/+|\/\*+|#+(?=\s)|--+(?=\s)|<!--))\s*(?<said>\S.*)$/di

// "Authorization: Bearer …" in a command or in a program
const bearer = /\bAuthorization["']?\s*[:=,]\s*["']*(?:Bearer|Token|ApiKey)\s+(?<value>[^\s"'`,\]\\]{6,})/dgi
const headers = [/\bAuthorization["']?\s*[:=]\s*[["']*(?:(?:Token|ApiKey|Digest|Negotiate|NTLM|Bearer|Basic|AWS4-HMAC-SHA256)\s+)?(?<value>[^\s"',\]]{6,})/dgi, /\b(?:Set-)?Cookie["']?\s*[:=]\s*[["']*(?<value>[^\s"'\]=;]+=[^"'\]\r\n]*)/dgi, /[\s;+](?:connect\.sid|[\w-]{1,40}_session|\.ASPXAUTH)=(?<value>[^\s;&"']+)/dgi]
const personal = [/(?<value>(?<![\w.+-])(?!git@)[\w.+-]{1,64}(?:@|%40)[\w-]{1,63}(?:\.[\w-]{1,63}){0,4}\.[a-z]{2,24})(?![\w-])/dgi]
const phone = /(?<![\w.０-９+-])(?:\+81|\+\d{1,3}|\(?[0０])[\d０-９()（）‐－ー -]{7,18}[\d０-９](?![\w０-９-])/g, card = /(?<![\d-])(?:[3-6]|2[2-7])(?:\d[ -]?){10,17}\d(?![\d-])/g
const isCard = digits => /^(?:3(?:0[0-5]|[689]\d)\d{11}|3[47]\d{13}|(?:[456]\d|35|2[2-7])\d{14}|[456]\d{16,18})$/.test(digits) && luhn(digits)
const luhn = digits => [...digits].reverse().reduce((sum, c, i) => sum + (i % 2 ? (c * 2) % 10 + Math.floor(c / 5) : +c), 0) % 10 === 0

// ---- The kind of a file. In a program a value stands in quotation marks, and a bare word is a name. Every other file may hold bare values, also one of a kind that nobody here knows.
const programs = new Set(('c cc cpp cxx h hpp hh m mm rs proto thrift sol zig cs csx java kt kts scala groovy gradle swift dart go js mjs cjs jsx ts mts cts tsx coffee css scss less sass styl php phtml inc sql psql pls plsql prc lua hs elm py pyi pyw rb rake pl pm t ps1 psm1 psd1 vb bas vbs cls asp ' +
  'lisp el clj cljs scm ml mli fs fsx fsi pas tex erl hrl pug jade haml slim html htm xhtml vue svelte astro jsp jspx tag tcl aspx ascx master asax ashx cshtml vbhtml razor r jl ex exs nim graphql gql cob cbl abap f90 jenkinsfile gemfile rakefile vagrantfile podfile').split(' '))
// A program fills these in, and they become what stands before the ending: config.yml.erb
const fillers = new Set('erb ejs liquid twig j2 jinja jinja2 njk hbs handlebars mustache tmpl gotmpl tpl'.split(' '))
const prose = new Set('md markdown mdx rst adoc asciidoc org'.split(' '))
// A file that is named after a language holds captions. db.yml, ci.yml and qa.properties are named after something else, and so is the folder "values" of a chart. Only the one below "res" belongs to an app.
const LANGUAGES = 'af|am|ar|az|be|bg|bn|bs|ca|cs|cy|da|de|el|en|eo|es|et|eu|fa|fi|fr|ga|gl|gu|he|hi|hr|hu|hy|id|is|it|ja|ka|kk|km|kn|ko|ky|lo|lt|lv|mk|ml|mn|mr|ms|my|nb|ne|nl|nn|no|pa|pl|ps|pt|ro|ru|si|sk|sl|sq|sr|sv|sw|ta|te|th|tl|tr|uk|ur|uz|vi|zh|zu'
const CAPTIONS = new RegExp(R`(?:^|\/)(?:locales?|i18n|l10n|lang|languages?|translations?|messages|res\/values(?:-[\w+-]+)?)\/|(?:^|\/)(?:messages?|labels?|strings|texts?|validation)(?:[-_.][\w-]+)*\.(?:properties|json|ya?ml|php|xml)$|\.(?:po|pot|resx|strings|arb|xlf|xliff|ftl)$|(?:^|\/)(?:${LANGUAGES})(?:[-_](?:[a-z]{2}|hans|hant|latn|cyrl|arab|419)){0,2}\.(?:json|ya?ml|properties|php)$`, 'i')
export const isTable = path => /\.(?:csv|tsv)$/i.test(path)
function kindOf(path, text) {
  const base = path.split('/').at(-1), endings = base.toLowerCase().split('.').slice(1), own = endings.filter(ending => !fillers.has(ending))
  if (prose.has(kindName(path)) || /^(?:readme|license|changelog|contributing|authors|notice)$/i.test(base)) return 'prose'
  // A page of a manual, but not app.log.1
  if (endings.length === 1 && /^[1-9]$/.test(endings[0])) return 'prose'
  if (CAPTIONS.test(path)) return 'captions'
  if (/\.(?:json[5cl]?|webmanifest|ipynb|har)$/i.test(base)) return 'data'
  if (/\.(?:ba|da|k|z|fi)?sh$|\.(?:ba|z)shrc$/i.test(base) || /^#!.*\b(?:ba|da|k|z)?sh\b/.test(text)) return 'shell'
  if (programs.has(own.at(-1) ?? base.toLowerCase()) || (endings.length && !own.length)) return 'code'
  // In XML every value stands in quotation marks or between tags. The settings of Apache and of others also begin with "<", and hold bare values.
  return /^\s*(?:<\?xml|<!DOCTYPE)\b/i.test(text) || (familyOf(own.at(-1)) === 'markup' && /^\s*</.test(text)) ? 'markup' : 'settings'
}

// PWD is the folder a shell stands in, unless something else than a path follows.
const weigh = (name, value) => /^\$?(?:OLD)?PWD$/.test(name) && !/^(?:[.~]|[a-z]:)*[\\/]|^[$%]/i.test(value) ? 3 : secrecy(name)
// What a rule finds. What stands in the place of the value may be the name of the next pair: "db:" or "token:", and "password": "…" in the next line. So the next search begins behind the name.
// Whoever reads along sets `past.end` to the end of a long value: "password=password=…" may go on for thousands of signs, and nothing in it has to be looked at again.
function* walk(rule, text, past) {
  const next = new RegExp(rule)
  for (let found; (found = next.exec(text));) {
    yield found
    const end = next.lastIndex, from = found.indices.groups.name?.[1] ?? end
    // Go back to the next word that could be such a name. It stands close by, and a line without an end is not read again and again.
    let at = from < end && end - from <= 1000 ? text.slice(from, end + 40).search(keyword) : -1
    if (at >= 0) for (at += from; at > from && /[\w.$@-]/.test(text[at - 1]);) at--
    next.lastIndex = Math.max(found.index + 1, at < 0 ? end : Math.min(at, end), past.end)
  }
}
// A value goes on to the end of its quotation marks, or to the next blank. What stands behind a comma in it must not stay readable.
const closing = { '"': '"', "'": "'", '`': '`', '「': '」' }
function endOf(text, from, to, open = text[from - 1]) {
  const mark = closing[open]
  if (mark) {
    let at = to
    while (at < text.length && text[at] !== mark && text[at] !== '\n') at += text[at] === '\\' && mark !== '」' ? 2 : 1
    if (text[at] === mark) return at
  }
  return to + /^(?:[^\s"'`,;&|<>()[\]{}\\\x80-\uffff]|[^\s\w\\\x80-\uffff](?![\s,;)\]}>"'`]|$|\w{1,6};|["']?[\w.-]{1,40}(?: [\w.-]{1,40})?["']?\s*[=:]))*/.exec(text.slice(to, to + 300))[0].length
}

// Look for many words at once: by their first two signs, then by their lengths, the longest first. A search may have met thousands of values.
export function finder(words) {
  const heads = new Map()
  for (const word of words.keys()) { const head = word.slice(0, 2); heads.set(head, (heads.get(head) ?? new Set()).add(word.length)) }
  for (const [head, sizes] of heads) heads.set(head, [...sizes].sort((a, b) => b - a))
  return (line, at, fits = () => true) => { for (const size of heads.get(line.slice(at, at + 2)) ?? []) { const word = line.slice(at, at + size); if (words.has(word) && fits(word, at)) return word } }
}
const finders = new WeakMap()
// Does this part stand as a word of its own?
export const isApart = (text, from, to) => !(/\w/.test(text[from - 1] ?? '') && /\w/.test(text[from])) && !(/\w/.test(text[to] ?? '') && /\w/.test(text[to - 1]))
// Where these values stand in a text, as [from, to]. In a Map, those that count only as words of their own are marked with true. `isName` tells of a word that everybody uses for something else.
export function placesOf(values, text, isName = () => false) {
  const words = values instanceof Map ? values : new Map(values.map(value => [value, false])), fits = (value, at) => (!words.get(value) || isApart(text, at, at + value.length)) && !isName(value), found = []
  if (words.size < 20) { for (const value of words.keys()) for (let at = text.indexOf(value); at !== -1; at = text.indexOf(value, at + value.length)) if (fits(value, at)) found.push([at, at + value.length]); return found }
  if (!finders.has(values)) finders.set(values, finder(words))
  const find = finders.get(values)
  // Two values may lie over each other, so every place counts.
  for (let at = 0; at < text.length; at++) { const value = find(text, at, fits); if (value) found.push([at, at + value.length]) }
  return found
}

// people: a log, data or a statement. notes: a sentence that an author wrote. head: the first line of a table that is shown in part.
// tied: only the values that belong to a name, without those that merely stand in its line. known: values, or the places of what is known in a text.
// subject: the text begins with the subject of a commit.
export function findSpans(text, { path = '', people = false, known = [], notes = false, tied = false, head, subject = false } = {}) {
  const found = [], kind = notes || people ? 'open' : kindOf(path, text), loose = people ? 'log' : { code: 'code', prose: 'code', open: 'code', captions: 'captions', data: 'data' }[kind]
  // What closes the text around a value is not a part of it: "(using password: NO)"
  const closed = value => { let kept = value.trimEnd(); for (let last; (last = kept.at(-1)) && (last === '\\' || (')]}'.includes(last) && !kept.includes('([{'[')]}'.indexOf(last)])));) kept = kept.slice(0, -1); return kept }
  const add = (start, value) => { const kept = closed(value); if (kept) found.push([start, start + kept.length]) }
  // The words behind the scope of a commit: "password: allow symbols"
  const scoped = subject ? /^[\w.-]+(?:\([\w./-]+\))?!?:\s+(?=[A-Za-z]+\s+\S)/.exec(text)?.[0].length : undefined
  const run = (rules, part, offset, { level, soft = loose, whole = false, most = 3 } = {}) => {
    for (const one of rules) {
      const past = { end: 0 }
      for (const { groups, indices } of walk(one, part, past)) {
        const [from, to] = indices.groups.value, value = closed(groups.value.trim()), named = indices.groups.name
        if (!isSecret(level ?? Math.min(most, weigh(groups.name, value)), value, soft) || isRound(part, named?.[0] ?? 0, groups.name) || offset + from === scoped) continue
        // getSecret("shop-db-password") tells where the secret lies.
        if (groups.callee !== undefined && !turning.test(groups.callee)) continue
        if (groups.name === 'Secret' && /^[a-z\d]+(?:-[a-z\d]+)+$/.test(value) && isWords(value, 1)) continue
        if (named && ((getter.test(groups.name) && /^\s*\(\s*["'`]$/.test(part.slice(named[1], from))) || getter.test(groups.callee?.replace(/.*(?:::|->)/, ''))) && isWords(value, 1)) continue
        // Hidden here, but no reason to hide them elsewhere: "credentials: shop-prod-profile" names an account.
        if (tied && level === undefined && weigh(groups.name, value) < 3 && /[-_.:/]/.test(value) && isWords(value, 1)) continue
        add(offset + from, part.slice(from, whole ? endOf(part, from, to, groups.open) : to))
        if (to - from > 1000) past.end = to
      }
    }
  }
  const words = (part, offset) => { run(certain, part, offset, { whole: true }); run(likely, part, offset, { most: 1 }); run([handed], part, offset, { level: 1 }); run(couple, part, offset, { level: 3, whole: true }) }
  run(formats, text, 0, { level: 9 }); run(shapes, text, 0, { level: 1 }); run(typed, text, 0, { level: 3, soft: undefined, whole: true }); run(placed, text, 0, { level: 3, soft: undefined })
  if (/\binsert\b/i.test(text)) inInserts(text, add)
  if (/^COPY\s/im.test(text)) inCopies(text, add)
  if (kind !== 'code' && kind !== 'captions') run([login], text, 0, { level: 1 })

  const rows = text.split('\n'), starts = [0]
  for (const row of rows) starts.push(starts.at(-1) + row.length + 1)
  const { fenced, coded } = kind === 'prose' ? fences(rows) : {}, isPage = /\.x?html?$/i.test(path), talks = isPage || ['settings', 'markup'].includes(kind), silent = kind === 'code' && keyword.test(text) ? commentsIn(path, rows) : null
  for (const [from, to] of regions(rows, fenced)) {
    const part = rows.slice(from, to).join('\n'), at = starts[from], open = ['settings', 'shell', 'open'].includes(kind) || fenced?.has(from)
    run(beside, part, at); run([named], part, at, { whole: true }); inTags(part, at, add, { page: kind === 'code', soft: loose })
    // Text inside quotation marks may be a header, an address, a command or the settings of a connection.
    for (const { groups, indices } of part.matchAll(/(?<q>["'`])(?<value>(?:\\.|(?!\k<q>)[^\\\r\n])+)\k<q>/dg)) if (keyword.test(groups.value)) { const start = at + indices.groups.value[0]; run([assigned, header], groups.value, start, { soft: 'code', whole: true }); inConnection(groups.value, start, add) }
    if (people || notes) words(part, at)
    if (kind === 'settings' || people) run(memo, part, at)
    if (!people && !notes) run([bearer], part, at, { level: 2 })
    if (people) { run([reported, assigned, option], part, at, { whole: true }); run([encoded], part, at) }
    // In a shell the value ends with the word. A line of settings belongs to it as a whole.
    else if (open && !notes) { if (kind !== 'shell') run(lines, part, at, { soft: undefined }); run(plain, part, at, { soft: undefined }); run([assigned, option], part, at, { soft: undefined, whole: true }); run([ending], part, at, { soft: 'code', whole: true }); if (/(?:\.(?:conf|cnf|cfg|ini|ovpn)|rc)$/i.test(path)) run(spaced, part, at, { soft: undefined }) }
    // Between the tags of XML and in its comments a line may be a setting or a sentence. One word at its end is no sentence.
    else if (kind === 'markup') run([ending], part, at)
    // The options of PowerShell need no quotation marks either.
    else if (notes || /\.psm?1$/i.test(path)) run([option], part, at, { whole: true })
    if (open) inConnection(part, at, add, people)
    if (people) run(headers, part, at, { level: 9 })
    for (let i = from; i < to; i++) {
      if (!keyword.test(rows[i])) continue
      const written = kind === 'prose' && !fenced.has(i) && !coded.has(i), said = written || kind === 'open' || kind === 'data' ? null : remark.exec(rows[i]) ?? (silent?.has(i) ? /(?<said>\S.*)$/d.exec(rows[i]) : null)
      if (written) inSentence(rows[i], starts[i], add)
      else if (kind === 'settings' || isPage) inSentence(rows[i], starts[i], add, { code: true, page: isPage })
      // Tables and notes stand between "```" and in plain texts as well.
      if (written || fenced?.has(i) || kind === 'settings' || people) inCells(rows, i, starts[i], add)
      if (written || fenced?.has(i)) words(rows[i], starts[i])
      // On a page, the words between its tags. What a ">" follows stands in one. A picture may be written into a line, so nothing here may look back.
      else if (talks && !people) for (const { 0: part, index } of rows[i].matchAll(/[^<>]+/g)) if (rows[i][index + part.length] !== '>') words(part, starts[i] + index)
      if (said) { inSentence(said.groups.said, starts[i] + said.indices.groups.said[0], add, { code: true }); words(said.groups.said, starts[i] + said.indices.groups.said[0]) }
      if (!tied) nearName(rows[i], starts[i], add, { whole: ['settings', 'shell', 'captions'].includes(kind) || Boolean(fenced?.has(i)) })
      underName(rows, i, starts, add, { isBare: kind !== 'code' })
      if (written || people || notes || (kind === 'settings' && /(?:^|\/)[^.]*$|\.(?:txt|text|memo|eml)$/i.test(path))) belowPointer(rows, i, starts, add)
    }
  }
  if (!['code', 'captions', 'shell', 'markup', 'data'].includes(kind)) inColumns(rows, starts, head, add, { table: isTable(path), listed: i => kind !== 'prose' || fenced.has(i) })
  if (people) {
    run(personal, text, 0, { level: 9 })
    for (const match of text.matchAll(card)) if (isCard(match[0].replace(/\D/g, ''))) add(match.index, match[0])
    for (const match of text.matchAll(phone)) if (/^(?:0[1-9]\d{8,9}|81[1-9]\d{8,9}|(?!0|81)\d{10,13})$/.test(match[0].normalize('NFKC').replace(/\D/g, ''))) { const open = /^\((?!.*\))/.test(match[0]) ? 1 : 0; add(match.index + open, match[0].slice(open)) }
  }
  // A manual or a file of settings that somebody handed over is written like any other of its kind. The lines of a log are not.
  if (people && /\.(?!(?:txt|text|log|out|err|csv|tsv|eml|\d+)$)\w+$/i.test(path)) found.push(...findSpans(text, { path, tied, head }))
  for (const range of known.spans ? known.spans(text, path) : placesOf(known, text)) found.push(range)
  // Several rules may see the same value, one of them more of it than another.
  const merged = []
  for (const [start, end] of found.sort((a, b) => a[0] - b[0])) {
    if (merged.length && start <= merged.at(-1)[1]) merged.at(-1)[1] = Math.max(merged.at(-1)[1], end)
    else merged.push([start, end])
  }
  return merged
}

// Most lines name no secret. Look only at those that do, with a few lines around them for names and values on different lines.
function* regions(rows, fenced) {
  let from = -1, to = 0
  // Settings shown in a document are read apart from the text around them.
  const split = function* () { for (let i = from + 1, start = from; i <= to; i++) if (i === to || (fenced && fenced.has(i) !== fenced.has(start))) { yield [start, i]; start = i } }
  for (const [i, row] of rows.entries()) {
    if (!keyword.test(row)) continue
    if (from >= 0 && i - 3 > to) { yield* split(); from = -1 }
    if (from < 0) from = Math.max(0, i - 3, to)
    to = Math.min(rows.length, i + 5)
  }
  if (from >= 0) yield* split()
}

// Lines of a document that show settings or commands. A program in another language is treated as code.
function fences(rows) {
  const fenced = new Set(), coded = new Set()
  let open = null
  rows.forEach((row, i) => { const mark = /^\s*(?:```|~~~)\s*(\w*)/.exec(row); if (mark) open = open === null ? mark[1].toLowerCase() : null; else if (open !== null) (/^(?:|sh|bash|zsh|shell|console|bat|cmd|ya?ml|ini|env|dotenv|properties|toml|conf|dockerfile|text|txt)$/.test(open) ? fenced : coded).add(i) })
  return { fenced, coded }
}

// Server=…;User Id=…;Password=… Only a semicolon ends such a value, whatever other signs it holds. In a log the last one ends with the word.
const pair = /(?<=^|[;"'`>=:\s])(?<name>[a-z][\w .-]{0,38}?)\s*=\s*(?<value>"[^"\r\n]*"|'[^'\r\n]*'|(?:&\w{2,6};|[^;\r\n])*)(?<end>;|$)/dgim
function inConnection(text, offset, add, reported) {
  if (!/;\s*[\w .-]{1,40}=/.test(text)) return
  for (const { groups, indices } of text.matchAll(pair)) {
    // The last quotation mark may be the one that closes all of it.
    const inner = /^(["'])(.*)\1$/.exec(groups.value)?.[2], last = groups.end ? groups.value : groups.value.replace(/(["'`])[\s,)\]}]*$/, (tail, mark) => groups.value.split(mark).length % 2 ? tail : ''), value = inner ?? (reported && !groups.end ? last.split(/\s/)[0] : last), name = /(?:[\w.-]+ )?[\w.-]+$/.exec(groups.name)[0]
    if (isSecret(weigh(name, value), value)) add(offset + indices.groups.value[0] + (inner === undefined ? 0 : 1), value)
  }
}

// <add key="DbPassword" value="…" />, <property name="password">…</property>, <password><![CDATA[…]]></password>. On a page a bare word between tags is a caption.
const tag = /<(?<tag>[\w:.\x80-\uffff-]{1,100})(?<rest>(?:\s(?:[^<>"']|"[^"<]*"|'[^'<]*')*)?)>/dg, attribute = /(?<![\w:.-])(?<key>[\w:.-]{1,60})\s*=\s*(?<q>["'])(?<value>(?:(?!\k<q>)[^<])*)\k<q>/dg
const content = /\s*(?:<(?:value|string|text)\b[^<>]*>\s*)?(?:<!\[CDATA\[)?(?<value>(?:(?!\]\]>|<)[\s\S]){1,2000}?)(?=\s*(?:\]\]>|<\/))/diy
function inTags(text, offset, add, { page, soft }) {
  for (const { groups, indices } of text.matchAll(tag)) {
    const names = [groups.tag], values = []
    for (const { groups: { key, value }, indices: places } of groups.rest.matchAll(attribute)) {
      if (/^(?:key|name|id)$/i.test(key) || (/^type$/i.test(key) && /^password$/i.test(value))) names.push(value)
      if (/^(?:default|initial)?value$/i.test(key)) values.push([indices.groups.rest[0] + places.groups.value[0], value])
    }
    const level = Math.max(...names.map(secrecy)), own = secrecy(groups.tag)
    if (!level) continue
    for (const [at, value] of values) if (isSecret(level, value.trim(), soft)) add(offset + at, value)
    content.lastIndex = indices[0][1]
    const inside = groups.rest.endsWith('/') ? null : content.exec(text)
    if (inside && isSecret(page ? Math.max(own, Math.min(level, 1)) : level, inside.groups.value.trim(), soft)) add(offset + inside.indices.groups.value[0], inside.groups.value)
  }
}

// insert into users (name, password) values ('a', '…'), ('b', '…')
function inInserts(text, add) {
  for (const { 1: columns, 0: whole, index } of text.matchAll(/\binsert\s+(?:(?:\w+\s+){0,2}?[\w.$"`[\]\x80-\uffff]+\s*)?\(([^()]{1,4000})\)\s*(?:output\s[^()]*?)?values?\s*/gi)) {
    const levels = columns.split(',').map(name => secrecy(name.trim().replace(/^["'`[]+|["'`\]]+$/g, '')))
    if (!levels.some(Boolean)) continue
    const cell = /\s*(?:N?'(?<value>(?:[^'\\]|\\.|'')*)'|\w{1,40}\s*\((?<call>(?:[^()]|\([^()]*\))*)\)|(?:[^,()']|\((?:[^()]|\([^()]*\))*\))*)\s*(?<end>[,)])/dy
    for (let at = index + whole.length, open, item; (open = /^\s*,?\s*\(/.exec(text.slice(at, at + 200)));) {
      cell.lastIndex = at + open[0].length
      for (let k = 0; (item = cell.exec(text)); k++) {
        if (item.groups.value && isSecret(levels[k] ?? 0, item.groups.value)) add(item.indices.groups.value[0], item.groups.value)
        // MD5('…'), HASHBYTES('SHA2_256', '…')
        if (item.groups.call && levels[k]) for (const { 1: value, indices } of item.groups.call.matchAll(/'((?:[^'\\]|\\.|'')*)'/dg)) if (isSecret(levels[k], value, 'code')) add(item.indices.groups.call[0] + indices[1][0], value)
        if (item.groups.end === ')') break
      }
      if (!item) break
      at = cell.lastIndex
    }
  }
}

// COPY users (id, name, password) FROM stdin; and one row for each line, up to "\."
function inCopies(text, add) {
  for (const { 1: columns, 0: whole, index } of text.matchAll(/^COPY\s+[\w."]+\s*\(([^()]{1,4000})\)\s+FROM\s+stdin[^\n]*\n/gim)) {
    const levels = columns.split(',').map(name => secrecy(name.trim().replace(/^"|"$/g, '')))
    if (levels.some(Boolean)) for (let at = index + whole.length, end; at < text.length && !text.startsWith('\\.', at); at = end + 1) {
      end = text.indexOf('\n', at); if (end < 0) end = text.length
      let from = at; for (const [k, cell] of text.slice(at, end).split('\t').entries()) { if (isSecret(levels[k] ?? 0, cell)) add(from, cell); from += cell.length + 1 }
    }
  }
}

// A generated value in the same line as such a name belongs to it, whatever stands between them: getenv("DB_PASSWORD", "…"), SetEnv, a declaration.
const token = /(?:(?!["'`<>()[\]{}|,;=:]|&\w+=)[!-~]){6,}(?:={1,2}(?![\w"'`$({[]))?/g
function made(part, offset, add, isFree = () => true) {
  for (const { 0: piece, index } of part.matchAll(token)) { const lead = /^[-+*/\\.@$]*/.exec(piece)[0].length; if (looksMade(piece.slice(lead)) && isFree(index)) add(offset + index + lead, piece.slice(lead)) }
}
// Functions that turn a value into something else
const turning = /hash|crypt|encode|decode|md5|sha\d|digest|make|pbkdf2|argon2|password|secure|(?:aws|to|ptr)\.\w{0,20}string/i
const getter = /(?:^|\.)(?:[gG]et|[fF]etch|[rR]ead|[lL]oad|[fF]ind|[lL]ook_?[uU]p|[rR]esolve|[rR]etrieve|[dD]escribe|[lL]ist|[hH]as|[dD]elete|[rR]emove)(?![a-z])[\w$]*$/
const quoted = row => [...row.matchAll(/(?<q>["'`])(?<text>(?:\\.|(?!\k<q>)[^\\])+)\k<q>/dg)].map(({ groups, indices }) => [indices.groups.text[0], groups.text])
// A few names say that their value is no secret, whatever else the line speaks of: requestId, trace_id, transcript_path, version, commit, and the public half of a key, as in "… Tokens.Jwt, PublicKeyToken=…".
// Any other name may stand for the secret itself: {"message":"password changed","new":"…"}
const single = new Set(['commit', 'revision', 'version', 'build']), joint = new Set([...single, 'id', 'ids', 'uuid', 'guid', 'sha', 'path', 'file'])
const hasOwnName = before => {
  const name = /([\w.$-]{2,60})["']?\s*[:=]\s*["'`]?$/.exec(before)?.[1] ?? '', parts = name.split(/[_.$-]+|(?<=[a-z\d])(?=[A-Z])/).filter(Boolean)
  return /public[_-]?key(?:[_-]?token)?$/i.test(name) || (!keyword.test(name) && (parts.length > 1 ? joint : single).has(parts.at(-1)?.toLowerCase()))
}
// "pass" alone tells too little here: "PASS src/order.test.js", "The tests pass. …"
function nearName(row, offset, add, { whole }) {
  if (![...row.matchAll(/[\w.$@-]{2,200}|[^\s\x00-\x7f]{2,40}/g)].some(({ 0: name }) => !/^pass\.*$/i.test(name) && !onward.test(name) && name.split('.').some(secrecy))) return
  const isFree = at => !hasOwnName(row.slice(Math.max(0, at - 80), at))
  if (whole) made(row, offset, add, isFree)
  // A password may hold the signs that part words.
  else for (const [start, part] of quoted(row)) if (!isFree(start)) continue; else if (/^[^\s=:/]{8,64}$/.test(part) && looksMade(part)) add(offset + start, part); else made(part, offset + start, add, index => isFree(start + index))
}
// passwords: with a list of values, on this line or on the lines below it
// Every item of a list counts by itself. One that names something else, as in "- name: …", is no value, and neither is a bare word in a program.
function underName(rows, i, starts, add, { isBare }) {
  const found = /^\s*(?:-\s+)?(?:(?:const|let|var|final|static|private|public)\s+)*["']?(?<name>[\w.$-]{3,100})s["']?\s*(?::|=|:=|=>)\s*(?<open>[[({])?\s*(?<rest>.*)$/di.exec(rows[i]), level = found ? secrecy(found.groups.name) : 0
  if (level < 2 || (found.groups.rest && !found.groups.open && !/^["'`]/.test(found.groups.rest))) return
  const each = (part, offset) => { for (const { groups, indices } of part.matchAll(/(?:^|(?<=[,[({]))\s*(?:-\s+)?(?:(?<q>["'`])(?<quoted>(?:(?!\k<q>)[^\\]|\\.)*)\k<q>|(?<bare>[^\s"'`,[\](){}:]+))\s*(?=$|[,\])}#])/dg)) { const value = groups.quoted ?? groups.bare, at = (indices.groups.quoted ?? indices.groups.bare)[0]; if ((isBare || groups.q) && isSecret(level, value, 'code')) add(offset + at, value) } }
  if (found.groups.rest) { const at = starts[i] + found.indices.groups.rest[0]; each(found.groups.rest, at); return made(found.groups.rest, at, add) }
  for (let k = i + 1; k < rows.length && k <= i + 200 && /^\s*(?:-\s+|["'`])/.test(rows[k]); k++) { each(rows[k], starts[k]); made(rows[k], starts[k], add) }
}

// The value alone on the next line, also between "```"
function belowPointer(rows, i, starts, add) {
  const [name, most] = pointing.map(([one, most]) => [one.exec(rows[i])?.groups.name, most]).find(([name]) => name) ?? []
  if (!name) return
  let k = i + 1
  while (k < rows.length && k <= i + 4 && !/[^\s`~>]/.test(rows[k].replace(/^\s*(?:```|~~~).*$/, ''))) k++
  const { groups, indices } = /^[\s>]*(?:[-*・][ \t\u3000]+)?["'`「*]{0,3}(?<value>[!-~]{4,200}?)["'`」*]{0,3}\s*$/d.exec(rows[k] ?? '') ?? {}
  if (groups && k <= i + 4 && isSecret(Math.min(most, weigh(name, groups.value)), groups.value, 'code')) add(starts[k] + indices.groups.value[0], groups.value)
}
// "In the second pass: `bind2` …" speaks of a round.
const isRound = (text, at, name) => /^pass$/i.test(name) && /\b(?:first|second|third|fourth|last|final|next|each|every|one|two|single|another|initial|extra) $/i.test(text.slice(Math.max(0, at - 10), at))
function inSentence(row, offset, add, { code = false, page = false } = {}) {
  for (const { groups, indices } of row.matchAll(sentence)) {
    // On a page the next tag ends the value.
    const [from, to] = indices.groups.value, value = (page ? groups.value.split('<')[0] : groups.value).replace(/(?:\*\/|-->|[;,.])+$/, ''), end = groups.open || !/^[*_]/.test(row.slice(to)) ? endOf(row, from, to, groups.open) : to
    // "id/password: name/…" is told apart elsewhere, and "*name" is a reference of YAML.
    if (isRound(row, indices.groups.name[0], groups.name) || (row[indices.groups.name[0] - 1] === '/' && value.includes('/')) || (code && (row[from - 1] === '*' || /^["']/.test(value)))) continue
    // In a line of code that somebody has switched off, a call or a member of something is no value.
    if (code && (/[()]/.test(value) || /^[a-z_$][\w$]*(?:\.[\w$]+)+$/i.test(value) || (!looksMade(value) && (/\s/.test(groups.sign) && /=/.test(groups.sign))))) continue
    if (isSecret(groups.name === 'pass' ? 1 : weigh(groups.name, value), value, 'code') && (groups.end !== undefined || looksMade(value))) add(offset + from, code ? value : row.slice(from, end))
  }
}
// | DB_PASSWORD | … |  In a wider table its heading tells which column holds the value. Elsewhere in such a row only a generated word counts.
function inCells(rows, i, offset, add) {
  const isRow = k => /^\s*\|/.test(rows[k] ?? '')
  if (!isRow(i)) return
  let top = i
  while (isRow(top - 1)) top--
  const parts = k => cellsOf(rows[k], '|').slice(1).map(([at, cell]) => ({ at, cell, text: cell.trim().replace(/^[*_`]+|[*_`]+$/g, '') })), headed = isRow(top + 1) && ruled.test(rows[top + 1])
  if (headed && i <= top + 1) return
  // A column may tell the type of a field, or what it is for.
  const cells = parts(i), isTold = headed ? parts(top).map(({ text }) => /^(?:(?:データ)?型|種類|形式|書式|説明|備考|用途|規則|必須|(?:data ?)?type|format|description|notes?|remarks?|required|rules?|length|桁数?)$/i.test(text)) : [], valued = headed ? parts(top).findIndex(({ text }) => /^(?:値|設定値|設定内容|内容|初期値|既定値|現在値|values?|default|current)$/i.test(text)) : -1, narrow = cells.filter(({ text }) => text).length <= 2
  cells.forEach(({ text: name }, n) => {
    const level = secrecy(name)
    if (level) cells.forEach(({ at, cell, text }, k) => {
      if (k > n && !isTold[k] && !/\s/.test(text) && (k === (valued > n ? valued : narrow ? n + 1 : -1) ? isSecret(level, text, 'code') : looksMade(text))) add(offset + at + cell.indexOf(text), text)
    })
  })
}
// A column whose heading names a secret: CSV, the output of a query, a table of a document. `table`: the whole file is one, and its first line is the heading.
const ruled = /^[\s|:+-]*-[\s|:+-]*$/, trimmed = cell => cell.trim().replace(/^["'`*]+|["'`*]+$/g, '')
// The place of each cell. In CSV a comma may stand inside quotation marks.
const cellsOf = (row, mark) => mark === ',' || mark === ';' ? [...row.matchAll(mark === ',' ? /(?<=^|,)(?:"(?:[^"]|"")*"|[^,])*/g : /(?<=^|;)(?:"(?:[^"]|"")*"|[^;])*/g)].map(({ 0: cell, index }) => [index, cell]) : row.split(mark).reduce(([cells, at], cell) => [[...cells, [at, cell]], at + cell.length + 1], [[], 0])[0]
// A result that is printed in columns, with a line of dashes below the names. A wide character counts as one or as two, whichever makes the columns fit.
const dashes = /^\s*-{2,}(?:\s+-{2,})+\s*$/, isWide = c => /[\u1100-\u115f\u2e80-\ua4cf\uac00-\ud7a3\uf900-\ufaff\ufe30-\ufe6f\uff00-\uff60\uffe0-\uffe6]/.test(c)
function printed(row, columns) {
  const placeOf = column => { let width = 0, i = 0; while (i < row.length && width < column) width += isWide(row[i++]) ? 2 : 1; return i }, fits = places => places.filter(at => at && at < row.length && /\s/.test(row[at - 1]) && /\S/.test(row[at])).length
  const narrow = columns, wide = columns.map(placeOf), places = fits(wide) > fits(narrow) ? wide : narrow
  return places.map((from, k) => [...row.matchAll(/\S+/g)].filter(({ 0: word, index }) => index < (places[k + 1] ?? Infinity) && index + word.length > from).map(({ 0: word, index }) => [index, word]))
}
// Of one column alone, its name and every value are one word. Otherwise it is a title with a line below it, and a text follows.
const isPrinted = (row, next) => dashes.test(next) || (/^\s*\S+\s*$/.test(row) && /^\s*-{4,}\s*$/.test(next))
// `rows` begin with the first line below the dashes.
function inPrinted([names, line], rows, starts, add) {
  const columns = [...line.matchAll(/-{2,}/g)].map(({ index }) => index), levels = printed(names, columns).map(words => secrecy(words.map(([, word]) => word).join(' ')))
  if (levels.some(Boolean)) for (let row = 0; row < rows.length && rows[row].trim() && (columns.length > 1 || !/\S\s+\S/.test(rows[row])); row++) printed(rows[row], columns).forEach((words, k) => { for (const [at, word] of words) if (isSecret(levels[k], word)) add(starts[row] + at, word) })
}
function inColumns(rows, starts, head, add, { table, listed }) {
  const open = (row, next, i) => {
    if (i >= 0 && listed(i) && isPrinted(row, next)) inPrinted([row, next], rows.slice(i + 2), starts.slice(i + 2), add)
    for (const mark of [...(ruled.test(next) && row.includes('|') ? ['|'] : []), ...(i < 0 || listed(i) ? ['\t', ',', ';'] : [])]) {
      const names = cellsOf(row, mark).map(([, cell]) => trimmed(cell))
      // "password," alone on its line is an entry of a list.
      if (names.filter(Boolean).length > (mark === '|' ? 0 : 1) && names.every(name => name.length <= 60 && !looksMade(name) && !/[:=()[\]{}<>'"/;]|(?:\S+\s+){4}|[_.]$/.test(name))) return { mark, secret: names.map(secrecy) }
    }
    return null
  }
  // `head`: the first lines of a long file of which only a part is read here. The names of the columns may stand below a title.
  const above = head?.split('\n') ?? [], isTold = (row, i) => keyword.test(row) && (!table || cellsOf(row, [',', '\t', ';'].find(mark => row.includes(mark)) ?? ',').length > 1)
  let heading = null, begun = false
  above.forEach((row, i) => { if (heading || !isTold(row, i)) return; if (isPrinted(row, above[i + 1] ?? '')) inPrinted([row, above[i + 1]], rows, starts, add); heading = open(row, above[i + 1] ?? '', -1); begun = true })
  if (table && above.length) begun = true
  rows.forEach((row, i) => {
    if (heading) {
      const cells = cellsOf(row, heading.mark)
      if (cells.length === heading.secret.length) return cells.forEach(([at, cell], k) => { const text = trimmed(cell); if (isSecret(heading.secret[k], text, heading.mark === '|' ? 'code' : undefined)) add(starts[i] + at + cell.indexOf(text), text) })
      // A comma without quotation marks moves the cells behind it. So look from both ends, and at whatever looks generated.
      if (table && heading.secret.some(Boolean)) cells.forEach(([at, cell], k) => { const text = trimmed(cell), level = cells.length < heading.secret.length ? 0 : Math.max(heading.secret[k] ?? 0, heading.secret[heading.secret.length - cells.length + k] ?? 0); if (isSecret(level || 1, text)) add(starts[i] + at + cell.indexOf(text), text) })
      if (table || ruled.test(row)) return
    }
    heading = keyword.test(row) && !(table && begun) ? open(row, rows[i + 1] ?? '', i) : null
    // A title above the names has one cell.
    begun ||= Boolean(row.trim()) && cellsOf(row, [',', '\t', ';'].find(mark => row.includes(mark)) ?? ',').length > 1
  })
}

// In a sentence, a value without quotation marks counts only when it looks generated. Names such as parseJwt2 are code.
const bare = rule(LABEL + R`(?<value>(?=[^\s"',;&()]*[A-Za-z])(?=[^\s"',;&()]*\d)[^\s"',;&()]{8,})`, 'gi')
export const speaksSecret = (text, known = []) => findSpans(text, { known, notes: true }).length > 0 || [...text.matchAll(bare)].some(({ groups }) => secrecy(groups.name) && isSecret(1, groups.value))
