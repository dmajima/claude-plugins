// Where the values of secrets stand in a text. secrets.mjs judges names and values, this module knows the ways in which the two are written together.
import { commentsIn, familyOf, kindName } from './comments.mjs'
import { aspect, formats, isEnded, isNoted, isSecret, isWhere, isWords, keyword, looksMade, placed, plainly, secrecy, shapes, typed } from './secrets.mjs'
import { inCopies, inInserts, inPages, inTables } from './tables.mjs'

const R = String.raw, rule = (source, flags = 'dgi') => new RegExp(source, flags)
const NAME = R`(?<![\w.$@-])(?:\$env:)?(?<name>[\w.$@-]{1,200})`, SPOKEN = R`(?<name>(?:パスワード|パスフレーズ|パスコード|暗証番号|シークレット(?:キー)?|秘密鍵|(?:事前)?共有鍵|合言葉|ＰＷ|トークン|(?:API|アクセス|秘密|共有|署名|マスター|認証|ライセンス|暗号化?)[ \u3000]?キー)(?:[ \u3000]?\d{1,2}(?![\w.-])|[_＿](?:旧|新|初期|本番|検証|開発)|[ \u3000](?:初期|本番|検証|開発)(?=\s*[:：]))?)(?:[（(][^（）()\r\n]{1,20}[）)])?`
// A few blanks within one line. Without a limit, two of these in a row would try every way to share a long run of them.
const GAP = R`[^\S\r\n]{0,4}`
// A mail breaks its lines anywhere, also behind 「パスワードは」.
const WRAP = GAP + R`(?:\r?\n${GAP})?`
// "API key" and "Access Key" are names of two words.
const TWO = R`(?:(?:api|access|secret|private|client|account|signing|encryption|shared|pre-?shared|master)[ ](?!(?:is|was|are|were|has|had|for|of|on|in|to|and|or|by|with|as|at|from|now|will|must|should|can|may)\b))?`
const QUOTED = R`(?:[@$]{1,2}|[rubfln]{1,2})?(?<q>["'\x60])(?<value>(?:\\.|(?!\k<q>)[^\\\r\n])+)(?=\k<q>)`

// ---- Side by side in any text: password = "…", "password": "…", const password: string = "…", setPassword("…"), storePassword '…'
const beside = [
  rule(NAME + R`(?:["'\])]*\s*(?::\s*[&*]?[A-Za-z][\w.<>[\]|?]{0,40}\s*|\{[^{}\n]{0,80}\}\s*)?(?:=>|:=|[?+|]{0,2}=|!?={2,3}|:|\|\||\?\?|\bor\b)\s*(?:\\\r?\n\s*)?|\s+(?:as\s+)?string\s*=\s*)` + QUOTED), rule(R`(?<![\w.$@-])(?!pass\b)(?<name>[\w.$@-]{0,199}[\w$@-])(?:\s*\(\s*|[ \t]+)` + QUOTED),
  // Handed to a function beside its name, and compared: define('DB_PASSWORD', '…'), headers.set("X-Api-Key", "…"), password.equals("…")
  rule(R`(?:\b|_)(?:define|(?:get|set|put)?_?env(?:iron(?:ment)?(?:\.get|variable)?)?|get\w*|set\w*|add\w*|put|fetch|append|header)\s*\(\s*["'](?<name>[\w.-]{1,200})["']\s*,\s*` + QUOTED), rule(R`(?<![\w.$@-])(?<name>[\w.$@-]{1,200}?)\.(?:equals\w*|compareTo\w*)\s*\(\s*` + QUOTED),
  // What to take when nothing is given: getenv("DB_PASSWORD") ?: "…", .unwrap_or("…"), .orElse("…"), default="…", | default('…'), fetch("DB_PASSWORD") { "…" }
  rule(NAME + R`(?:<[\w-]+>)?["'\])}]*\s*(?:\?:|\/\/|\.(?:unwrap_or(?:_else)?|or_else|orElse(?:Get)?|getOrElse|getOrDefault|default|fallback)\s*\((?:\s*\|_?\||\s*\(\)\s*->)?|(?:,\s*[\w.]+\s*=\s*[^,()"']{1,60})?,\s*default(?:_value)?\s*=|\|\s*default(?:\s*\(|\s)|\{(?=\s*["'][^"'{}]*["']\s*\}))\s*` + QUOTED),
  // password = isDev ? '…' : '', and the pair of Kotlin: mapOf("password" to "…")
  rule(NAME + R`\s*[:=]\s*[^\n"'\x60;]{0,80}\?\s*` + QUOTED), rule(R`(?<=Of\([^\n]{0,400})["'](?<name>[\w.-]{1,200})["']\s+to\s+` + QUOTED),
  // The rows of a table of settings: ('smtp.password', '…'), SET value = '…' WHERE key = 'smtp.password', and in Terraform the name some lines above the value
  /^[ \t]*(?:INSERT\b[^\n]{0,300}?\bVALUES\b[ \t]*)?\([ \t]*(?:(?:\d+|NULL|N?'(?!(?:(?:ja|en|de|fr|es|ko|zh|ru|pt|nl|[a-z]{2}[-_][a-z]{2})|labels?|messages?|captions?|text|i18n|l10n|lang\w*|locale)')[^'\r\n]{0,60}')[ \t]*,[ \t]*){0,4}?N?'(?<name>[\w-]{1,60}[._-](?:password|passwd|pwd|pass|passphrase|secret|token|(?:api|access|private)[_.-]?key))'[ \t]*,[ \t]*N?'(?!(?:passwor[dt]|kennwort|mot de passe|contrase(?:n|ñ)a|senha|parola|has(?:l|ł)o|wachtwoord|l(?:o|ö)senord|(?:insert|creat|updat|delet|modifi|chang|rotat|view)ed?)')(?<value>(?:[^'\\\r\n]|''|\\.){1,200})(?=')/dgim,
  /(?<![\w-])name\s*=\s*"(?<name>[\w./-]{1,200})"[ \t]*\r?\n(?:[ \t]*(?!name\b|value\b)\w+[ \t]*=[^\n]{0,200}\n){0,4}?[ \t]*value\s*=\s*"(?<value>[^"\r\n]+)(?=")/dg,
  // sessionSecret: z.string().min(16).default('…')
  rule(NAME + R`\s*:\s*[A-Za-z_$][\w$]{0,30}\.[\w$]{1,30}\([^\n]{0,160}?\.default\(\s*` + QUOTED),
  // What a plan of Terraform changes: password = "…" -> "…"
  rule(NAME + R`["']?\s*[:=]\s*(?:"[^"\r\n]{0,400}"|'[^'\r\n]{0,400}')\s*(?:[-=]>|→)\s*` + QUOTED),
  // One step further in: "password": ["…"], "credentials": { "value": "…" }
  rule(NAME + R`["']?\s*[:=]\s*(?:[[(]|\{\s*["']?(?:value|text|data|plain|raw)["']?\s*:)\s*` + QUOTED),
  // Handed to a function that hashes or encodes it: 'password' => Hash::make('…'), password = MD5('…'), .password(encoder.encode("…"))
  rule(NAME + R`["'\]]*\s*(?:=>|[?|]{0,2}[:=]|\()\s*(?:(?:await|new|yield)\s+)?(?<callee>[\w$\\.:>-]{1,80}(?:\(\)[\w$\\.:>-]{1,60})?)\s*\(\s*(?:[\w$.>-]{1,60}\s*,\s*)?` + QUOTED),
  // password.set("…"), and what a test types into a field: fill('#password', '…'), $('#password').val('…'), getElementById('password').value = '…'
  rule(NAME + R`\.(?:set|val|value|setValue)\s*\(\s*` + QUOTED), rule(R`(?:\b|_)(?:fill|type|input|send_?keys)\w{0,20}\s*\(\s*["'](?:[#.]|\w*\[name=["']?)?(?<name>[\w\x80-\uffff-]{1,200})["'\]]*\s*,\s*` + QUOTED), rule(R`["'](?:[#.]|\w*\[name=["']?)?(?<name>[\w\x80-\uffff-]{1,200})["'\]]*\s*\){1,3}\s*\.(?:val|value|type|fill|send_?keys|set(?:value|text|input)?)\s*(?:=|\()\s*` + QUOTED),
  // user.type(screen.getByLabelText('Password'), '…'), fireEvent.change(…, { target: { value: '…' } }), fill_in 'password', with: '…'
  rule(R`(?:\b|_)(?:fill|type|input|change)\w{0,20}\s*\(\s*[\w.$]{1,80}\(\s*["'](?<name>[\w\x80-\uffff -]{1,60})["'][^()\n]{0,60}\)\s*,\s*(?:\{\s*target:\s*\{\s*value:\s*)?` + QUOTED), rule(R`\bfill_in\s*\(?\s*["':](?<name>[\w\x80-\uffff -]{1,60})["']?\s*,\s*with:\s*` + QUOTED),
  // Compared the other way round: "…".equals(password), '…' === $password
  /(?<q>["'])(?<value>(?:\\.|(?!\k<q>)[^\\\r\n]){1,200})\k<q>\s*(?:\.equals(?:IgnoreCase)?\s*\(\s*|[!=]={1,2}\s*)(?:this\.|\$?\w{1,40}(?:\.|->)){0,3}\$?(?<name>[\w$]{1,80})/dg,
  // The arguments of a container: ["--password", "…"]
  rule(R`["']--?(?<name>[a-z][\w-]{0,60})["']\s*,\s*(?!["']-)` + QUOTED),
  // JSON inside a string or a log, a number, and the default of a variable
  rule(NAME + R`\\+["']\s*[:=]\s*\\+["'](?<value>(?:(?!\\+["'])[^\r\n]){1,2000})(?=\\+["'])`), rule(NAME + R`\\+["']\s*[:=]\s*(?<value>[^\s"'\\,}&]+)`), rule(NAME + R`["']\s*:\s*(?<value>\d{4,20})(?=\s*[,}\]\r\n])`), rule(R`\$\{(?<name>[\w.]{1,200}):?[-=?+:]?(?<value>[^{}"'\s]+)(?=\})`),
  // Neighbours in XML and on a page
  /&lt;(?<name>[\w:.-]{1,100})(?:\s[^&]*)?&gt;(?<value>[^&\s]+)(?=&lt;\/)/dg, /<(?:t[hd]|dt|label|strong|b)\b[^<>]*>\s*(?<name>[^<>]{2,60}?)\s*[:：]?\s*<\/\w+>\s*<(?:t[dh]|dd|code|span)\b[^<>]*>\s*(?:<code>)?(?<value>[^\s<>\x80-\uffff]{4,200})(?=\s*<\/)/dgi,
  // <name>db.password</name> <value>…</value>, <param-name>…</param-name> <param-value>…</param-value>, with another element between them at most
  /<(?:[\w:.-]{0,60}[-_:.])?(?:name|key)>\s*(?<name>[^<>]{1,200}?)\s*<\/[\w:.-]{1,80}>\s*(?:<!--[^<>]{0,300}-->\s*)?(?:<(?<other>[\w:.-]{1,60})>[^<>]{0,300}<\/\k<other>>\s*){0,2}<(?:[\w:.-]{0,60}[-_:.])?(?:value|string|text)\b[^<>]{0,200}>\s*(?:<!\[CDATA\[)?(?<value>[^<]{1,2000}?)(?=\s*(?:\]\]>|<))/dgi,
  // The answer of Redis: 3) "password" and on the next line 4) "…"
  /^\s*\d+\)\s*"(?<name>[\w.-]{1,200})"[ \t]*\r?\n\s*\d+\)\s*"(?<value>[^"\r\n]+)(?=")/dgim,
  // Lists of names and values, and the variable of a template
  rule(R`(?<![\w-])(?:name|key|\w{1,40}Key)["']?\s*[:=]\s*["']?(?<name>[\w.-]{1,200})["']?[ \t]*,?\s*["']?(?:value|\w{1,40}Value)["']?\s*[:=][ \t]*` + QUOTED), rule(R`(?<![\w-])(?:value|\w{1,40}Value)["']?\s*[:=][ \t]*` + QUOTED + R`["'],?\s*["']?(?:name|key|\w{1,40}Key)["']?\s*[:=]\s*["']?(?<name>[\w.-]{1,200})`),
  /\bvariable\s+"(?<name>[^"]{1,200})"\s*\{[^{}]*?\bdefault\s*=\s*"(?<value>[^"]+)(?=")/dg
]
// ---- Without quotation marks. In code this would be a call or a variable, so it counts only in settings, scripts and logs.
// Only the name is consumed, because a value may hold the next name: Environment=DB_PASSWORD=…
const assigned = rule(NAME + R`=(?=(?<value>(?!\$\()[^\s"'\x60,;&|<>()]+))`), header = rule(NAME + R`:[ \t]*(?=(?<value>[^\s"'\x60,;]+)\s*(?:$|[,;|]|\\[nrt]))`), option = /(?<![\w-])--?(?<name>[a-z][\w-]{0,60})(?:=|[ \t]+(?:[\\^`]\r?\n[ \t]*)?)["']?(?<value>[^\s"'`-][^\s"'`]*)/dgi
// "パスワード": "…", **パスワード**: …, 【パスワード】…
const named = rule(SPOKEN + R`["'\x60*_」』】\])）]{0,4}\s*(?:[:：=＝]|(?<=】))\s*[*_]{0,3}\s*["'\x60「『“‘]?(?<value>[!-~]{4,200}?)(?=["'\x60」』”’\s]|[^!-~]|<\/\w|$)`)
const lines = [
  rule(R`^[ \t]*(?:[-+][ \t]*)?(?:(?:export|set|setx|env|arg|local|readonly|declare)[ \t]+)?["']?(?<name>[\w.$@-]{1,200})["']?[ \t]*[:?+]?(?:=>|[:=：＝](?!>))[ \t]*(?<value>[^\s"'#;](?:(?![ \t]+(?:[#;]|[^\x00-\x7f])|["'][,;]?[ \t]*$)[^\r\n])*)`, 'dgim')
]
const plain = [
  /^[ \t]*-[ \t]+["']?--?(?<name>[a-z][\w-]{0,60})["']?[ \t]*\r?\n[ \t]*-[ \t]+["']?(?<value>[^\s"'-][^\s"']*)/dgim,
  /^[ \t]*(?:SetEnv|setenv|env|export|setx?|fastcgi_param|uwsgi_param|proxy_set_header|add_header|RequestHeader[ \t]+set)[ \t]+["']?(?<name>[\w.-]{1,200})["']?[ \t]+["']?(?<value>[^\s"';=][^\s"';]*)/dgim,
  // The default of a parameter: "DBMasterPassword:", and some lines below it "Default: …"
  /(?<=^(?<indent>[ \t]*)["']?)(?<name>[\w.-]{1,200})["']?[ \t]*:[ \t]*\{?[ \t]*\r?\n(?:\k<indent>[ \t]+(?=\S)(?!["']?default["']?[ \t]*:)[^\r\n]*\r?\n){1,10}?\k<indent>[ \t]+["']?default["']?[ \t]*:[ \t]*["']?(?<value>[^\s"'#{[][^\r\n"',]*)/dgim,
  // A block of text, a value on the next line, and a list in braces
  /^(?<indent>[ \t]*)(?:-[ \t]+)?["']?(?<name>[\w.-]{1,200})["']?[ \t]*:[ \t]*[|>][+-]?[ \t]*\r?\n(?<value>(?:\k<indent>[ \t]+[^\r\n]*(?:\r?\n|$))+)/dgim, /^(?<indent>[ \t]*)(?:-[ \t]+)?["']?(?<name>[\w.-]{1,200})["']?[ \t]*:[ \t]*\r?\n(?:[ \t]*(?:#[^\r\n]*)?\r?\n){0,20}\k<indent>[ \t]+(?:(?:value|text|data|plain|raw|default)[ \t]*:[ \t]*["']?)?(?<value>(?!-[ \t]|["']?[\w.$-]+["']?[ \t]*:|[#{[|>&*!"'])\S[^\r\n"']*)/dgim,
  /(?:(?<![$#%{])\{|,)\s*["']?(?<name>[\w.-]{1,200})["']?\s*:[ \t]*(?<value>[^\s"',{}[\]]+)(?=\s*[,}])/dgi, /(?<![\w.-])(?<name>[\w.-]{1,200})["']?\s*:\s*\{\s*["']?(?:value|text|data|plain|raw)["']?\s*:[ \t]*(?<value>[^\s"',{}[\]]+)/dgi,
  /(?<![\w-])name["']?\s*:\s*["']?(?<name>[\w.-]{1,200})["']?[ \t]*,?\s*["']?value["']?\s*:[ \t]*(?<value>[^\s#"'](?:(?![ \t]+#)[^\r\n])*)/dgi, /(?<![\w-])value["']?\s*:[ \t]*(?<value>[^\s#"'](?:(?![ \t]+#)[^\r\n])*?)(?:[ \t]+#[^\r\n]*|[ \t]*)\r?\n\s*["']?name["']?\s*:\s*["']?(?<name>[\w.-]{1,200})/dgi
]
// The name and the value of a setting on two lines, as MySQL shows a row: "setting_key: smtp.password", "setting_value: …"
const keyed = /(?<![\w-])\w{1,30}_(?:name|key)[ \t]*:[ \t]*(?<name>[\w.-]{1,200})[ \t]*\r?\n[ \t]*\w{1,30}_value[ \t]*:[ \t]*(?<value>[^\s#"'][^\r\n]*?)(?=[ \t]*$)/dgim
// Two parts of a page, one beside the other or below it. They may be captions as well, so only a generated word is the value.
const stacked = [/<(?<kind>div|p|li|span)\b[^<>]{0,300}>\s*(?<name>[^<>]{2,60}?)\s*[:：]?\s*<\/\k<kind>>\s*<\k<kind>\b[^<>]{0,300}>\s*(?:<code>)?(?<value>[^\s<>\x80-\uffff]{6,200})(?=\s*<\/)/dgi]
// "password …" alone on its line, as in the settings of many servers, and "password: …" with one word up to the end of the line
// Where nginx and Apache pass a request on
const onward = /^(?:proxypass\w*|(?:proxy|fastcgi|uwsgi|scgi|grpc|memcached)_pass)$/i
const spaced = [/^[ \t]*(?!(?:proxy|fastcgi|uwsgi|scgi|grpc|memcached)_pass\b)(?<name>[\w.-]{1,200})[ \t]+(?<value>[^\s"'=:;#{][^\s;]*)[ \t]*;?[ \t]*(?:#[^\r\n]*)?$/dgim, /^(?:[^#;"'\r\n]*[ \t])?(?<name>[\w.-]{0,60}passw(?:or)?d)[ \t]+(?<value>[^\s"'=:;#{][^\s;]*)/dgim], ending = rule(R`(?<![\w.$@/-])(?<name>[\w.$@-]{1,200})[ \t]*(?:=>|[:=](?![-=+?>]))[ \t]*(?=(?<value>(?:(?![;,&][\w .-]{1,40}[=:])[^\s"'\x60<>」』）】。、]){1,1000})[ \t]*(?:$|[;,&」』）】。、]))`, 'dgim')
// The same behind the marks of a quoted mail and of a numbered list
const POINT = R`(?:(?:[>＞|・■●◆○〇◎※*-]|[（(]?\d{1,2}[.．)）]|[①-⑳])[ \t\u3000]*)`, memo = [rule(R`^[ \t\u3000]*${POINT}{0,3}` + SPOKEN + R`[ \t\u3000]+(?<value>[!-~]{4,200})[ \t\u3000]*$`, 'dgim'), /^[ \t]*(?<name>[\w.-]{1,200})[ ]*\t[ \t]*(?<value>[^\s"'=:;#{*][^\s;]*)[ \t]*$/dgim]
// "Password (staging): …" But "password (bool): …" describes a parameter, and "set_password(text):" begins a function.
const LABEL = R`(?<![\w.$@-])(?<name>${TWO}[\w.$@-]{1,200})["'\]*_\x60]{0,3}(?:\s\((?!(?:str|string|bool|boolean|int|integer|number|float|dict|list|object|bytes|any|array|tuple|callable|type|optional|required)\b)[\w ,./-]{1,40}\)|\s?[（(][^（）()\r\n]{0,20}[^\x00-\x7f][^（）()\r\n]{0,20}[）)])?\s*(?:=>|[:=：＝](?!>))[*_]{0,3}\s*(?:string\(\d+\)\s*)?`
// The same between tags, unless a sentence begins there: "<code>set password</code>: Change your password"
const stated = rule(LABEL + R`["'\x60「『“‘]?(?<value>[^\s"',;&\x60<>]{1,400})(?![^\s"',;&\x60<>]|[ \t]+[a-z]{2,}\b)`)
const reported = rule(LABEL + R`["'\x60「『“‘]?(?<value>[^\s"',;&\x60]+)`), encoded = rule(R`(?<![\w.$-])(?<name>[\w.-]{1,200})%3D(?<value>[^\s%&"']+)`)
// ---- In sentences. "The password is wrong" and 「パスワードは必須です」 tell nothing. Where a sentence can only mean the value, any word is one. Elsewhere it must look generated.
// "cannot pass it to …"
const VERBLESS = R`(?<![\w.$@-])(?!pass\b)(?<name>${TWO}[\w.$@-]{0,199}[\w$@-])`
const LINK = R`(?:\s+(?:hash|value|is:?|was:?|to|now|set|changed|reset|has|been|be|as))`, WHOSE = R`(?:\s+(?:hash|value|is:?|was:?|to|now|set|changed|reset|has|been|be|as|(?:for|of|on)\s+(?:(?:the|this|user|account|login)\s+)?[^\s"'\x60=:,;]{1,60}))`
// Of a name in English "pass" is one as well, once a Japanese sentence speaks of it: 「PW は … です」
const EITHER = [SPOKEN + GAP, VERBLESS.replace(R`(?!pass\b)`, '') + GAP].map(name => name + R`(?:の(?:現在の?|設定|初期)?(?:値|文字列)${GAP})?`), OPEN = R`["'\x60「『【（(＜“‘]?`, CLOSE = R`["'\x60」』】）)＞”’]?`
// 「パスワードは次のとおりです。」 and "The password is as follows:" point at the value: behind them, or alone on the next line.
const POINTS = [...EITHER.map(name => name + R`(?:[（(][^（）()]{1,40}[）)])?(?:(?:は|が)?[、,]?\s*(?:次|以下|下記|こちら|これ)(?:の(?:とおり|通り|もの|値|文字列))?(?:です|でした|である|だ|になります|となります|を(?:お?使|ご?利用|ご使用|入力|設定|指定)[^。:：\s]{0,14})?|を(?:お?知らせ|ご?連絡|お?送り|ご?送付|ご?共有|ご?通知)[^。:：\s]{0,14}|は?\s*↓)`), VERBLESS + R`(?:\s?\([\w -]{1,40}\))?(?:\s+(?:for|of)\s+[\w .-]{1,40}?)?\s+(?:is|was)\s+(?:now\s+)?(?:as\s+follows|below|the\s+following|this|here)`]
const pointed = POINTS.map(words => rule(words + R`\s*(?:[:：。.]|->|→|⇒)\s*["'\x60「]?(?<value>[!-~]{4,200}?)(?=["'\x60」]?[.。]?\s*$)`, 'dgim'))
// "Enter your password here:" and "Password:" may also stand above a button, and a title above a text. So behind them only a generated word is the value.
const pointing = [...POINTS.map(words => [words + R`\s*[:：。.]?\s*$`, 3]), [R`(?<name>[\w./-]{0,80}(?:password|secret|token|api[_-]?key))["'\x60]?\s*(?:の(?:値|中身|内容)|を(?:表示|確認|開))[^\n]{0,40}$`, 1], [SPOKEN + R`\s*[:：]\s*$`, 1], [VERBLESS + R`(?:\s+(?:as\s+follows|below|here))?\s*[:：.]\s*$`, 1], ...EITHER.map(name => [R`^[\s#>*・■●◆○〇◎※【\[-]*(?:[^\s:：=、。,;（）()|]{1,20}[ \u3000]?){0,2}?` + name + R`[\s*_】\]]*$`, 1])].map(([words, most]) => [new RegExp(words, 'i'), most])
const ENDS = R`(?:です|でした|である|だった|だ(?:。|$|と|よ|ね|が|けど|から)|な(?:ので|んで))`, LOOSE = R`(?:(?:と|に)な(?:り|っ|る)|(?:に|へ|を)(?:設定|変更|更新|統一)|で(?:統一|お願い)|に(?:し(?:ま|て|た)|する|変[わえ])|のまま|と(?:伝え|連絡|しま|する|した|聞)|を(?:使|ご?利用)|。|、|，|$)`, NOTE = R`(?:[（(][^（）()\r\n]{0,20}[）)])?`
// Before the looser endings a file, a member of something and a name such as user_password stand for other reasons.
const phrase = (source, flags = 'dgim') => Object.assign(rule(source, flags), { isLoose: true }), near = source => Object.assign(phrase(source), { isNear: true }), aside = source => Object.assign(phrase(source), { isAside: true }), isPlace = value => /^(?:[A-Z]{2,6}|[A-Za-z]+(?:_[A-Za-z]+)+|[A-Z][A-Z\d]*(?:_[A-Z\d]+)+|[\w./-]+\.(?:ya?ml|json|env|ini|conf|cfg|properties|txt|md|xml|toml|[cm]?[jt]sx?|py|cs|java|go|rb|php|sh|pem|key)|v?\d+(?:\.\d+)+|[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)+|.*[[\]()].*)$/.test(value)
// 「旧パスワード（passwordOld）」, 「パスワード（txtPassword1）を入力」, 「パスワード（SCR-006）の画面」: the name of a field, the number of a screen or of a ticket
const isField = value => /^(?:txt|lbl|btn|chk|ddl|hdn|pnl|frm|fld|inp|tb|cmb)[A-Z_]\w*$|^(?:password|passwd|pwd|pass|pw)_?[12]$/.test(value) || /^(?:[A-Z]{2,6}-(?!20\d\d$)\d{2,6}|[A-Z]\d{3,5}(?:-\d{1,2})?|(?:(?:PR|MR)?#|No\.?\s?)\d+)$/.test(value) || (/^[a-z][A-Za-z_]*\d?$/.test(value) && (parts => parts.length > 1 && parts.some(part => /^(?:pass(?:word|wd|phrase|code)?|pwd|pw|secret|token|key)$/i.test(part)))(value.replace(/\d$/, '').split(/_+|(?<=[a-z])(?=[A-Z])/)))
// Beside a user there may stand a ticket, a machine, a commit, a job and a product as well: SHOP-2207, WIN-7QK2M9, 3f9c2ab, e2e-shard-2, iPhone16Pro
const isThing = value => /^(?:[A-Z]{2,12}(?:-[A-Z\d]{2,12}){1,3}|[A-Z][A-Z\d]{1,11}(?:-\d{1,8}){1,3}|[A-Z]{2,5}\d{6,10}|[A-Z]-\d{6,8}-\d{1,4}|(?:PR|MR|GH|No\.?)?#\d+|\d{4}-\d\d-\d\d\S*|ext\.?\d+)$/.test(value) || (/^(?:[0-9a-f]{7}|[0-9a-f]{40})$/.test(value) && /\d[a-f]+\d|[a-f]\d+[a-f]/.test(value)) || /^(?:iphone|ipad|pixel|galaxy|windows|android|ios|macos|chrome|firefox|safari|python|oracle|postgres(?:ql)?|mysql|ubuntu|centos|rhel|debian)(?!\w*(?:19|20)\d\d$)(?!\d{3}$)[\w.-]*$/i.test(value)
  || (/^[a-z\d._-]+$/.test(value) && /(?:^|[-_.])(?:e2e|unit|integration|lint|build|tests?|checks?|deploy|jobs?\d*|shard|stage|step|node\d*|daily|weekly|monthly|nightly|batch|cron|worker|v\d[\w.]*|rc\.?\d*|beta|alpha|linux|windows|macos|ubuntu|x64|x86|arm64|amd64)(?=[-_.]|$)/.test(value))
// "…;Password=" + password + ";…": here the quotation mark ends a text, and what follows belongs to the program.
const isJoined = (text, from, value) => {
  const mark = text[from - 1] ?? ''; if (!/["']/.test(mark)) return false
  // password || ' host=db1': the next piece of the same text
  if (/^[\s;,&]/.test(text[from]) && /(?:\|\||[+&.])\s*$/.test(text.slice(Math.max(0, from - 12), from - 1))) return true
  if (!/^(?:[+&.]|\|\|)/.test(value)) return false
  if (/^\S{1,2}\s.*(?:\s(?:[+&.]|\|\|)|[([,])$/.test(value)) return true
  const before = text.slice(Math.max(0, from - 400), from - 1)
  return before.slice(before.lastIndexOf('\n') + 1).split(mark).length % 2 === 0
}
// What people say about passwords, and no password: 「■パスワード policy」, 「ID … PW reset」
const topic = /^(?:polic(?:y|ies)|reset|incorrect|invalid|mismatch(?:ed)?|wrong|required|missing|failed|failure|changed|updated|attempts?|manager|management|rules?|hash\w*|fields?|change|settings?|expir\w*|formats?|length|strength|storage|encryption|flow|forms?|pages?|screens?|rotation|generator|validation|authentication|update|config\w*|team|list|table|column|errors?|check|forgot\w*|remember|confirm\w*|security|profile|console|portal|dashboard|options?|menu|button)$/i
// 「パスワード欄に … と入力」, 「ID、パスワードともに …」, 「パスワードを … から … に変更」
const FIELD = R`(?:の?(?:入力)?欄|(?:は|も)?(?:とも|共)に?)?`, FROM = R`${CLOSE}${NOTE}${GAP}(?:から|より)${GAP}${OPEN}`, INTO = R`(?=${CLOSE}${NOTE}${GAP}(?:に|へ|と))`
const NAMED = R`(?:\*\*|__)?(?<name>[^\s\x00-\x7f]{0,8}(?:ＰＷ|PWD?)|[^\s\x00-\x7f]{0,8}パスワード|[A-Z][\w-]{0,11}(?:ＰＷ|パスワード))(?:[（(][^（）()\r\n]{1,20}[）)])?(?:\*\*|__)?`, ALONE = R`[!-~]{4,200}?)(?=${CLOSE}[ \t\u3000]*$)`
// Two words with a tab between them may be the names of two columns.
memo.push(phrase(R`^[ \t\u3000]*${POINT}{0,3}` + NAMED + R`(?:[ \u3000]+|[ \t\u3000]+(?=[!-~]*\d))${OPEN}(?<value>(?!<|&lt;)` + ALONE, 'dgm'))
const certain = [...pointed.slice(0, -1),
  // "Your temporary password is: …", 「パスワードですが、本日「…」に変更しました」, 「■PW　…」
  rule(VERBLESS + R`(?:\s?\([\w -]{1,40}\))?\s+(?:is|was)(?:\s+now)?\s?:\s{1,4}["'\x60“]?(?<value>[!-~]{4,200}?)(?=["'\x60”]?[.,]?\s*$)`, 'dgim'),
  phrase(SPOKEN + R`(?:です|は|が|を|について|につき)[^。\r\n「『“]{0,25}[^。\r\n「『“の欄][「『“](?<value>[!-~]{4,200}?)(?=[」』”]${GAP}(?:に|へ|と)${GAP}(?:変更|更新|リセット|再設定|な(?:り|っ)|し(?:ま|て|た)))`, 'dgim'),
  phrase(R`^[ \t\u3000>]*[■●◆○〇◎※★☆▼▲□◇・][ \t\u3000]*(?<name>[^\s\x00-\x7f]{0,8}(?:パスワード|ＰＷ|PWD?|PASS(?:WORD)?|[Pp]assword))(?:[（(][^（）()\r\n]{1,20}[）)])?[ \t\u3000]+(?<value>(?!<|&lt;)[!-~]{4,200})[ \t\u3000]*$`, 'dgm'),
  // 「- パスワード …」 In a document a word there may be the name of a field, and "#123" is a ticket.
  phrase(R`^[ \t\u3000]*${POINT}{1,3}` + NAMED + R`[ \t\u3000]+${OPEN}(?<value>(?=[!-~]*\d)(?!<|&lt;|#\d+(?!\S))` + ALONE, 'dgm'), ...EITHER.flatMap(name => [rule(name + R`(?:は|が)[、,]?${WRAP}${OPEN}(?<value>[!-~]{4,200}?)(?=${CLOSE}${NOTE}${WRAP}${ENDS})`, 'dgim'), phrase(name + R`(?:は|が)[、,]?${WRAP}${OPEN}(?<value>[!-~]{4,200}?)(?=${CLOSE}${NOTE}${GAP}${LOOSE})`), phrase(name + R`を${WRAP}${OPEN}(?<value>[!-~]{4,200}?)(?=${CLOSE}${NOTE}${WRAP}(?:(?:に|へ)${GAP}(?:変|更新|再?設定|リセット|戻|差し替え|置き換え|しま|した|して|する)|と${GAP}(?:変更|更新|再?設定|しま|した|する)))`), phrase(name + R`(?:に|には|として)${GAP}${OPEN}(?<value>[!-~]{4,200}?)(?=${CLOSE}${GAP}を?(?:設定|使|入力|指定|登録|ご?利用|入れ|セット|記入))`), phrase(name + R`(?:は|が|を)?${GAP}[「『](?<value>[!-~]{4,200}?)(?=[」』](?!\s*(?:の(?:よう|形|列|欄|項目)|など|といった|という|列|欄|項目|テーブル|カラム|キー|フィールド|画面|ボタン|メニュー)))`)]), ...EITHER.flatMap(name => [phrase(name + FIELD + R`に${GAP}${OPEN}(?<value>[!-~]{4,200}?)(?=${CLOSE}${GAP}(?:と|を)?${GAP}(?:入力|記入|入れ))`), rule(name + R`(?:は|も)?(?:とも|共)に?${GAP}${OPEN}(?<value>[!-~]{4,200}?)(?=${CLOSE}${NOTE}${GAP}(?:です|でした|$|[。、]))`, 'dgim'), phrase(name + R`(?:を|が|は)${GAP}${OPEN}[!-~]{4,200}?${FROM}(?<value>[!-~]{4,200}?)${INTO}`), phrase(name + R`(?:を|が|は)${GAP}${OPEN}(?<value>[!-~]{4,200}?)(?=${FROM}[!-~]{4,200}?${INTO})`)]), rule(SPOKEN + R`${GAP}(?<value>[!-~]{4,200}?)(?=${GAP}(?:で(?:ログイン|サインイン|入|接続)|を入力))`), rule(SPOKEN + R`${GAP}["'](?<value>(?![)\],.;])[!-~]{4,200}?)(?=["'])`), rule(SPOKEN + R`${GAP}\x60(?<value>[^\s\x60._()\x80-\uffff]{4,200})(?=\x60)`)]
// 「パスワードは … で、2019 年から変わっていない」
const going = EITHER.map(name => rule(name + R`(?:は|が)[、,]?${WRAP}${OPEN}(?<value>(?=[!-~]*\d)(?=[!-~]*[A-Za-z])[!-~]{6,200}?)(?=${CLOSE}${NOTE}${GAP}で[、,])`))
const likely = [...EITHER.map(name => rule(name + R`(?:は|が|を)[、,]?${WRAP}${OPEN}(?<value>[!-~]{6,200}?)(?=["'\x60]?(?:\s|$|[^!-~]))`)), rule(SPOKEN + R`(?:は|が|を|には|として|について(?:は|も)?|[ \t\u3000]{1,2}[-–—][ \t\u3000]|${GAP}(?:[-=]>|→|⇒|[（(](?:[^（）()\x00-\x7f]{1,12}(?:は|[:：]))?))?[）)＞】』」]{0,2}(?:[、/／]|,(?![^\s,]{0,200},))?${GAP}${OPEN}(?![|<;,:=])(?<value>[^\s"'\x60\x80-\uffff]{6,200})`), rule(VERBLESS + R`(?:'s|[^\S\r\n]{1,4}[-–—]|${GAP}(?:は|が|を|には|として|について(?:は|も)?|->|→|⇒))[、,]?${GAP}${OPEN}(?<value>[^\s"'\x60,;()<>]{6,200})`)]
// The same in English. Below a name at the end of a line the first row of a table may stand: id|name|password
// "Your temporary password is …", where a digit in the word tells it from "required", and "New password for the staging login: …" up to the end of the line
const inEnglish = [pointed.at(-1), rule(R`\b(?<name>pass(?:word|phrase|code))[ \t]+(?:(?:was|is|got|has[ ]been|will[ ]be)[ \t]+)?(?:changed|reset|updated|set|rotated)[ \t]+to[ \t]+["'\x60]?(?!(?:sha|md5|bcrypt|scrypt|argon|aes|base64|utf|pbkdf)\S*(?:\s|$))(?<value>(?=[!-~]*\d)(?=[!-~]*[A-Za-z])[^\s"'\x60,;()<>]{6,200}?)(?=["'\x60]?[.,;)]{0,2}(?:\s|$))`, 'dgi'), rule(VERBLESS + LINK + R`{1,6}\s+(?=${QUOTED})`), rule(R`\b(?<name>pass(?:word|phrase|code))[ \t]+(?:(?:for|of)[ \t]+[\w .'-]{1,40}?[ \t]+)?(?:is|was)[ \t]+(?:(?:now|still)[ \t]+)?["'\x60]?(?!(?:sha|md5|bcrypt|scrypt|argon|aes|base64|utf|pbkdf|at\b))(?<value>(?=[!-~]*\d)(?=[!-~]*[A-Za-z])[^\s"'\x60,;()<>]{6,200}?)(?=["'\x60]?[.,;)]{0,2}(?:\s|$))`, 'dgi'), rule(R`\b(?<name>pass(?:word|phrase|code)|api key)[ \t](?:for|of)[ \t][\w .'-]{1,40}?[ \t]?[:：][ \t]*["'\x60]?(?<value>(?=[!-~]*[\d!#$%&*@^_])[^\s"'\x60,;()<>]{6,200})(?=["'\x60]?[.,;)]?[ \t]*(?:$|[（(]))`, 'dgim')]
// In a list of commits "chore: rotate the password" stands above the number of the next one.
const perhaps = [rule(VERBLESS + WHOSE + R`{0,6}\s+(?!(?<=\n)[^\s|]{0,200}\|)(?=["'\x60]?(?![\w.-]{1,60}=[^=\s])(?<value>[^\s"'\x60,;()<>]{6,200})(?![\w(]))`)]
// "password changed from … to …"
const SWITCHED = R`(?<name>\b\w{0,40}(?:PASSWORD|password|passphrase|SECRET|secret|TOKEN|token)\b)[^\n]{0,160}?\b(?:chang|rotat|updat|reset|switch)\w*\s+(?:it|them)\s+from\s+["'\x60]`, turned = R`\s+(?:(?:was|has|been|is)\s+){0,2}(?:changed|reset|updated|rotated|set)\s+from\s+["'\x60]?`, switched = [phrase(SWITCHED + R`(?<value>[^\s"'\x60]{4,200})(?=["'\x60])`), phrase(SWITCHED + R`[^\s"'\x60]{4,200}["'\x60]\s+to\s+["'\x60](?<value>[^\s"'\x60]{4,200})(?=["'\x60])`)], changed = [rule(VERBLESS + turned + R`(?<value>[^\s"'\x60,;()<>]{4,200})(?=["'\x60]?\s+to\s)`), rule(VERBLESS + turned + R`[^\s"'\x60,;()<>]{4,200}["'\x60]?\s+to\s+["'\x60]?(?<value>[^\s"'\x60,;()<>]{4,200}?)(?=["'\x60]?[.,;)]{0,2}(?:\s|$))`)]
// 「パスワード変更: … → …」, 「パスワード: … → …」
const arrow = R`${CLOSE}${NOTE}${GAP}(?:→|⇒|[-=]>)${GAP}${OPEN}`, changes = sign => [rule(SPOKEN + R`(?:の?(?:変更|更新|リセット))?${GAP}${sign}${GAP}${OPEN}(?<value>[!-~]{4,200}?)(?=${arrow}[!-~])`), rule(SPOKEN + R`(?:の?(?:変更|更新|リセット))?${GAP}${sign}${GAP}${OPEN}[!-~]{4,200}?${arrow}(?<value>[!-~]{4,200}?)(?=${CLOSE}${NOTE}${GAP}(?:$|[^!-~]))`, 'dgim')], replaced = changes('は?')
const LATIN = R`(?<![\w.$@-])(?<name>[^\s\x00-\x7f]{0,6}(?:PW|PASS(?:WD|WORD)?|[Pp]assword))`, exchanged = [...changes('[:：]'), ...changes('[:：]').map(one => rule(one.source.replace(SPOKEN, () => LATIN).replaceAll('(?:→|⇒|[-=]>)', '(?:→|⇒)'), one.flags))]
// 「パスワード：…（旧: …）」
const former = [SPOKEN, LATIN].map(name => rule(name + R`${GAP}[:：]${GAP}${OPEN}[!-~]{4,200}?${CLOSE}${GAP}[（(](?:旧|以前|前回?|変更[前後]|元|新|old|previous|former|was|new)${GAP}[:：は]?${GAP}${OPEN}(?<value>[!-~]{4,200}?)(?=${CLOSE}[）)])`))
// 「PW：… ／ …」, 「パスワード：… または …」
const another = [SPOKEN, LATIN.replace(R`[^\s\x00-\x7f]{0,6}`, R`[^\s\x00-\x7f／・＆、，：]{0,6}`)].map(name => phrase(R`(?<![/／・と&＆、,])` + name + R`${GAP}[:：]${GAP}${OPEN}[!-~]{4,200}?${CLOSE}${NOTE}(?:${GAP}[／、]${GAP}|[ \t\u3000]{1,4}\/[ \t\u3000]{1,4}|[ \t]?\u3000[ \t\u3000]{0,3}|[ \t]{2,4}|${GAP}(?:または|もしくは|又は|あるいは)${GAP})${OPEN}(?<value>[!-~]{4,200}?)(?=${CLOSE}${NOTE}${GAP}(?:$|[^!-~\s:：=]))`))
// 「パスワード → …」, 「DB_PASSWORD（値: …）」, 「パスワード（…）でログイン」, 「パスワード[…]」
const given = [phrase(R`^[\s・■●◆○◇□※*>-]*[^\s\x00-\x7f]{0,8}?` + SPOKEN + R`${GAP}(?:→|⇒|[-=]>)${GAP}${OPEN}(?<value>[!-~]{4,200}?)(?=${CLOSE}(?!\()${NOTE}\s*$)`), ...EITHER.map(name => rule(name + R`[（(]${GAP}(?:(?:初期|設定)?値|value)${GAP}[:：=は]?${GAP}${OPEN}(?<value>[!-~]{4,200}?)(?=${CLOSE}[）)])`)), near(SPOKEN + R`[（(](?<value>[!-~]{4,200}?)(?=[）)]${GAP}を入力)`), Object.assign(near(SPOKEN + R`[（(](?<value>[!-~]{4,200}?)(?=[）)]${GAP}(?:で|を(?:使|ご?利用)))`), { isUsed: true }), near(SPOKEN + R`[\[［](?<value>[!-~]{4,200}?)(?=[\]］])`),
  // 「旧パスワード（…）は無効にする」, and without such a word only a value with a digit: 「パスワード（…）が残っている」
  near(R`(?:旧|古い|以前の|前の|元の|新しい|新|現在の|今の)` + SPOKEN + R`[（(](?<value>[!-~]{4,200}?)(?=[）)])`), near(SPOKEN + R`[（(](?<value>(?=[!-~]*\d)(?=[!-~]*[A-Za-z])[!-~]{6,200}?)(?=[）)](?:は|が|の(?!列|欄|項目)|に|も|を|と))`)]
// "Use … as the password", and in quotation marks any word
const quotedAs = /\b(?:use|using|enter|type)\s+(["'`])(?<value>[!-~]{4,200}?)\1\s+as\s+(?:(?:the|your|its|a|new|initial|temporary|default)\s+){0,3}(?:password|passphrase|passcode)\b/dgi
// 「ログイン情報: app / …」 "Login: app / …"  Two words behind such a name, and the second one looks generated.
const signedIn = [/(?:ログイン|サインイン|アカウント|認証|接続)(?:情報)?\s*[:：は（(]\s*["'`「]?[\w.@+-]{1,60}["'`」]?\s*[/／・:]\s*["'`「]?(?<value>[!-~]{6,200}?)(?=["'`」]?(?:\s|$|[^!-~]))/dgi, /(?<![\w/.:-])[\w.@+-]{1,60}["'`」]?\s*[/／]\s*["'`「]?(?<value>[^\s/"'`,;()<>\x80-\uffff]{6,200})["'`」]?\s*(?:で|を使って|に?て)\s*(?:ログイン|サインイン)/dgi, /\b(?:log(?:ged)?\s?in|login|sign(?:ed)?\s?in|account|cred(?:ential)?s?)(?:\s*:|\s+(?:with|as|using))\s*[\w.@+-]{1,60}\s*[/:]\s*(?<value>[^\s/"'`,;()<>]{6,200})/dgi, /\buse\s+[\w.@+-]{1,60}\s*\/\s*(?<value>[^\s/"'`,;()<>]{6,200})\s+to\s+(?:log|sign)/dgi]
const handed = /\b(?:use|using|enter|type)\s+["'`]?(?<value>[^\s"'`,;()<>]{6,200})["'`]?\s+as\s+(?:(?:the|your|its|a|new|initial|temporary|default)\s+){0,3}(?:password|passphrase|passcode|secret|token)\b/dgi
// Log in as `admin` / `…`  Behind the name of a user any word is the password. Two other names may be two classes, so there it has to look generated.
const ENTER = R`(?:\b(?:log(?:ged)?\s?[io]n|sign(?:ed)?\s?in|logon)\b|ログイン|サインイン)(?:[\s:：は]|as|with|using|user|id|情報|名|には|用)*`
// Somebody else, or one of several servers, jobs and versions: "admin / web01". "admin123" and "Sakura01" are passwords.
const ALONG = R`(?:[a-z\d]{2,8}-){1,2}(?:web|www|db|app|ap|api|srv|svr|sv|server|host|node|vm|pc|nas|fs|gw|lb|fw|sw|rt|ns|mail|ftp|proxy|cache|batch|bat|job|worker)[-_]?(?:\d{1,3}|0\d{3})`
const OTHER = R`(?:(?:admin(?:istrator)?|root|user|demo|test|guest|sample|operator|editor|viewer|reader|writer|manager|member|staff)(?:[-_]?\d{1,2}|_[a-z]\w{0,20}|s)?|(?:web|www|db|app|ap|api|srv|svr|sv|server|host|node|vm|pc|nas|fs|gw|lb|fw|sw|rt|ns|dns|mx|mail|ftp|sftp|proxy|cache|redis|mysql|batch|bat|job|worker|master|slave|primary|replica|shard|group|grp|team|usr|adm|dev|stg|staging|prod|prd|qa|uat|ci|bot|svc|service|site|shop|store|client|tenant|account|kiosk|case|step|phase|page|item|num|ver|version|rev|build|release|sprint|line|room|floor|tel|ext|port|slot|disk|eth|vlan|zone|area|rack|unit|part|chapter|sheet|table|col|row|key|tab|fig|windows|win|ios|es)[-_]?(?:\d{1,3}|0\d{3})|[\w.+-]+@[\w-]+\.[\w.-]+)`
const login = [[rule(ENTER + R`(["'\x60])(?:\w{0,20}(?:admin|user|demo|test|guest|sample)\w{0,20}|root|[\w.+-]+@[\w.-]+)\1\s*[/／、,]\s*\1(?!(?:${OTHER}|\w*(?:pw|pass|password|name|id|mail))\1)(?<value>[!-~]{3,200}?)(?=\1)`), 3], [rule(ENTER + R`(["'\x60])[\w.@+-]{1,100}\1\s*(?:[/／、,と]|and)\s*\1(?<value>[!-~]{3,200}?)(?=\1)`), 1]]
// Whoever such a word names, the next word is the password, unless it names somebody as well: "app01 / …"
const SOMEBODY = R`(?:admin\w*|root|user\w*|demo\w*|test\w*|guest\w*|sample\w*|[a-z]{2,12}[-_]?\d{1,4}|[\w.+-]+@[\w.-]+)`, SECRETLY = R`["'\x60」]?${GAP}[/／]${GAP}["'\x60「]?(?!(?:${OTHER}|\w*(?:pw|pass|password|name|id|mail))(?![\w.-]))(?<value>[^\s/"'\x60,;()<>\x80-\uffff]{4,200})`
login.push([rule(R`(?:(?:ログイン|サインイン|アカウント)情報${GAP}(?:[:：は]|[（(])|(?:(?:認証|接続)情報|(?:basic|digest|ベーシック)[ ]?認証)${GAP}[:：は])${GAP}["'\x60「]?(?!https?:)[\w.@+-]{1,60}(?!["'\x60」]?${GAP}[/／]${GAP}\d{1,5}(?!\d))${SECRETLY}(?=["'\x60」]?(?:\s|$|[^!-~]))`), 3], [rule(R`(?!接続[^/／\r\n]{0,80}[/／]\s*\d{1,5}(?!\d))(?:(?:ログイン|サインイン|アカウント|認証|接続)(?:情報)?|\blogin|\baccount)${GAP}[:：は（(]${GAP}["'\x60「]?${SOMEBODY}${SECRETLY}(?=["'\x60」]?(?:\s|$|[^!-~]))`), 3], [rule(R`(?<![\w/.:-])${SOMEBODY}${SECRETLY}["'\x60」]?\s*(?:で|を使って|に?て)\s*(?:ログイン|サインイン)`), 3])
login.push([rule(R`\b(?:credentials?|user(?:name)?\s?(?:\/|and|&)\s?pass(?:word)?)\b[^\n\x60'":]{0,30}(?::|\bis\b|\bare\b)\s*(["'\x60])[^"'\x60\n]{1,60}\1\s*(?:\/|,|and|:)\s*(["'\x60])(?<value>[^"'\x60\s]{3,200}?)(?=\2)`), 3])
// admin / …, 「管理者：… ／ …」: behind an account any word with a digit in it is the password. Two short names with numbers may be two servers.
const ACCOUNT = R`(?<![\w/.:@$-])(?:\w{0,20}(?:admin|operator|reader|writer|viewer|editor|user|batch|guest|demo|tester)\w{0,6}|administrator|root|tomcat|elastic|postgres|oracle|manager|test\w{0,6}|\w{1,20}_(?:app|ro|rw|adm|usr|svc)|[\w.+-]{1,60}@[\w-]{1,60}(?:\.[\w-]{1,30}){1,4})`
const SLASH = R`(?:[ \t]{1,3}[/／][ \t]{1,3}|／)`, whoever = [[R`(?:["'\x60」]${SLASH}["'\x60「]|${SLASH})`, R`(?=["'\x60」]?(?:\s|$|[^!-~]|[)<.,]))`], [SLASH, R`(?=["'])`]].map(([between, end]) => aside(ACCOUNT + between + R`(?!(?:${OTHER}|${ALONG}|v?\d[\d.:-]*\w{0,3}|[\w.+-]{3,}@[a-z][a-z.-]*|[\w-]+(?:\.[a-z][\w-]*)+)(?=["'\x60」]?(?:\s|$|[^!-~]|[)<.,|])))(?<value>(?=[!-~]*[A-Za-z])(?=[!-~]*[\d!#$%&^*~?@])[^\s/"'\x60,;()<>|=\x80-\uffff]{6,60})` + end))
login.push([rule(R`\b(?:login|account|credentials?)\s+(?:is|are)\s+[\w.@+-]{1,60}\s*\/\s*(?<value>[^\s/"'\x60,;()<>]{6,200})`), 1])
const WHO = R`(?:(?<![\w-])(?:id|user(?:name)?|login|account|e?-?mail)|ユーザー?(?:名|ID)?|ログイン(?:名|ID)?|アカウント|メール(?:アドレス)?)`, WORD = R`(?:pwd?|pass(?:w(?:or)?d)?|P\/W|パス(?:ワード)?|ＰＷ|(?:client_?|app_?)?secret|シークレット|暗証番号)`,
// 「SSID／パスワード：…／…」: whatever the first of the two names of a line is, unless it names a secret itself: 「旧パスワード／新パスワード」
  ANY = R`(?<=(?:^|\n)[\s■●◆○◇□・*>|-]{0,12})(?![^\s:：=／/・、,|]{0,20}(?:パス(?:ワード)?|ＰＷ|PW|pass\w*|pwd|secret|token|キー|鍵|トークン|暗証番号|合言葉)[ ]?[/／])[^\s:：=＝／/・、,，|「」『』【】()（）<>"'\x60\\.-][^\s:：=＝／/・、,，|「」『』【】()（）<>"'\x60\\.]{0,19}${GAP}[/／]`, ONE = R`(?:(?![/,:="'\x60()<>])[!-~]){1,100}`
const TITLE = R`[^\s:：=\x00-\x7f]{0,6}(?<name>[\w-]{0,20}?${WORD})(?![\w-])(?:[（(][^（）()\r\n]{1,20}[）)])?${GAP}`, SIGN = R`(?:[:：=＝はが→]|[-=]>|\bis\b|\bare\b)`
const BOTH = R`(?:${WHO}${GAP}(?:[/／・と&＆]|and)${GAP}${TITLE}${SIGN}?${WRAP}|${WHO}${GAP}[、,，]${GAP}${TITLE.replace('?<name>', '?:')}${SIGN}${GAP})["'\x60「『(（]?` + ONE, SECOND = R`(?<value>(?!<|&lt;)(?:(?![;,&][\w .-]{1,40}[=:])[!-~]){3,200}?)(?=["'\x60」』]?[,;.)]{0,3}(?:\s|$|[^!-~])|[;,&][\w .-]{1,40}[=:])`, LAST = R`(?<value>(?!<|&lt;|(?:host|port|user(?:name)?|role|db|database|server|status|ip|url|type|env|code|result|reason|from|to|at|time|date)[=:])[!-~]{3,200}?)(?=["'\x60」』]?[.)）]{0,2}(?:\s*$|[ ]?[^!-~\s]))`
// 「ID: app／PW: …」 and 「ID／PW: app／…」. A comma may stand in any sentence, so there the line has to end or to go on in Japanese.
const couple = [rule(WHO + R`\s?[:：=＝]\s?["'\x60「『]?${ONE}["'\x60」』]?(?:[ \t\u3000]?[/／、,，・][ \t\u3000]?|[ \t\u3000]{1,4})(?<name>${WORD})\s?[:：=＝]\s?["'\x60「『]?` + SECOND), rule(BOTH + R`["'\x60」』]?${GAP}[/／・]${GAP}["'\x60「『]?` + SECOND), rule(BOTH + R`["'\x60」』]?${GAP}[、,，と]${GAP}["'\x60「『]?` + LAST, 'dgim'), rule(ANY + GAP + TITLE + R`(?:[:：=＝→]|[-=]>)${GAP}["'\x60「『]?${ONE}["'\x60」』]?${GAP}[/／]${GAP}["'\x60「『]?` + SECOND),
  // 「ID app01 PW …」, and 「パス：…」 where nothing of a path stands in the value
  phrase(R`(?<![\w-])(?:ID|USER|ユーザー?(?:名|ID)?|ログイン(?:名|ID)?|アカウント)[ \t\u3000]{1,4}${ONE}[ \t\u3000]{1,4}(?<name>PWD?|PASS|パス(?:ワード)?|ＰＷ)[ \t\u3000]{1,4}(?<value>(?!<|&lt;)[!-~]{4,200}?)(?=[ \t\u3000]|$|[^!-~])`, 'dgm'),
  rule(R`(?<![^\s■●◆○・*（(【「、。])(?<name>パス)${GAP}[:：]${GAP}["'\x60「『]?(?<value>(?=[!-~]*\d)(?=[!-~]*[A-Za-z])(?![!-~]*[\/\\.])[!-~]{6,200}?)(?=["'\x60」』]?(?:\s|$|[^!-~]))`, 'dgm'),
  // One below the other: 「ID app」 and 「PW …」. In small letters "user name" and "password policy" are the items of a list.
  rule(R`^[\s・■●◆○◇□※*-]*(?:ID|USER(?:NAME)?|LOGIN|ユーザー?(?:名|ID)?|ログイン(?:名|ID)?|アカウント|メール(?:アドレス)?)[ \t\u3000]+${ONE}[ \t\u3000]*\r?\n[ \t\u3000・■●◆○◇□※*-]*(?<name>PWD?|PASS|パス(?:ワード)?|ＰＷ)[ \t\u3000]+(?<value>(?!<|&lt;)[!-~]{4,200})[ \t\u3000]*$`, 'dgm')], coupled = rule(BOTH + R`["'\x60」』]?[ \t\u3000]{1,4}["'\x60「『]?` + LAST, 'dgim')
const whose = new RegExp(R`^[\s■●◆▼▲□○◇◎・*＊#>.)）(（\[【〔\d-]*${WHO}[\s\]】〕*:：]*$`, 'i'), couplesOf = new RegExp(R`(?:${WHO}${GAP}(?:[/／・と&＆、,，]|and)|${ANY})${GAP}(?:[^\s:：=\x00-\x7f]|client_?|app_?){0,6}$`, 'i')
// Marks around the name of a password, and other ways to write it: 「パスワード」は, **PW**：, 【PW】…, ﾊﾟｽﾜｰﾄﾞ：, P/W：, パスワード…
// The rules see it without them. Blanks take their place, so every other sign stays where it was.
const spellings = [[/[Ａ-Ｚａ-ｚ]{2,}|[ｦ-ﾟ]{2,}/g, word => plainly(word).padEnd(word.length)], [/パスワ[－―‐-]ド/g, () => 'パスワード'], [/(?<![\w/])(p)\/(w)(?![\w/])/gi, (word, p, w) => p + w + ' ']]
const marked = /(?<open>\*\*|__|[「『"'`【〔［[<＜≪《])(?<name>[^\s「」『』"'`【】〔〕［］[\]<>＜＞≪≫《》*](?:[^「」『』"'`【】〔〕［］[\]<>＜＞≪≫《》*\r\n]{0,38}[^\s「」『』"'`【】〔〕［］[\]<>＜＞≪≫《》*])?)(?<close>\*\*|__|[」』`】〕］\]>＞≫》]|["'](?![)\],;:=]))(?=(?<next>[ \t\u3000]{0,4}[!-~「『])?)/g
function plainNames(text) {
  if (!keyword.test(text)) return text
  const same = spellings.reduce((text, [sign, by]) => text.replace(sign, by), text)
  return same.replace(marked, (whole, ...all) => {
    const { open, name, close, next } = all.at(-1)
    // "Password:" in quotation marks is the caption of a field.
    if (!secrecy(name) || (/["'`]/.test(open) && /[:：]$/.test(name))) return whole
    // 【PW】 stands like "PW:" before a value.
    const sign = (/[】〕＞≫》]/.test(close) || (/[］\]>]/.test(close) && /[^\x00-\x7f]|^[A-Z]{2,5}$/.test(name))) && next && !/[:=(]$/.test(next) && !/[:：]$/.test(name) ? ':' : ' '
    return ' '.repeat(open.length) + name + sign.padEnd(close.length)
  }).replace(new RegExp(R`(?:${SPOKEN}[ \t\u3000]{0,2}(?:…{1,4}|・{2,6}|[；;]|=>)|(?<![\w.$@-])(?:PW|PASS|password)[ \t\u3000]{0,2}(?:…{1,4}|・{2,6}))(?=[ \t\u3000]{0,4}[!-~「『])`, 'gi'), whole => { const name = whole.replace(/(?:…+|・+|[；;]|=>)$/, ''); return name + ':'.padEnd(whole.length - name.length) })
}
// "- password: `…` (production)" gives a value, "password: must hold a digit" does not.
const sentence = rule(R`(?<![\w.$@-])(?<name>${TWO}[\w.-]{1,200})[*_\x60]{0,3}(?:(?:\s?\([\w ,./-]{1,40}\)|\s?[（(][^（）()\r\n]{0,20}[^\x00-\x7f][^（）()\r\n]{0,20}[）)])[*_\x60]{0,3})?(?<sign>\s*(?:::|[:：=＝])(?:[*_]{1,3}|<\/\w{1,10}>)?\s*)(?:\*{1,2}|_{1,2})?(?<open>[\x60"「『“‘])?(?<value>(?![*&])[!-~]{4,200}?)(?=(?<end>[\x60"」』”’*]|<\/\w{1,10}>|\s*$|\s*[(\[]?[^\x00-\x7f]|\s+[/|(]|\s+(?:id|user(?:name)?|login|mail)\s*[:：=]|\s*(?:\*\/|-->))|\s)`)
// "<b>パスワード</b>は <span>…</span> です": the text without the tags inside of a line, and where each of its signs stood. A "`" stands for the tag of a piece of code.
const inlined = /<\/?(?:strong|b|span|code|em|font|i|u|a|label)\b[^<>]{0,300}>/gi
function untagged(text) {
  const cuts = [[0, 0]], parts = []
  let from = 0, size = 0
  for (const { 0: tag, index } of text.matchAll(inlined)) { const mark = /^<\/?code/i.test(tag) ? '`' : ''; parts.push(text.slice(from, index) + mark); size += index - from + mark.length; from = index + tag.length; cuts.push([size, from - size]) }
  return { text: parts.join('') + text.slice(from), at: place => { let low = 0, high = cuts.length; while (high - low > 1) { const middle = (low + high) >> 1; if (cuts[middle][0] <= place) low = middle; else high = middle } return place + cuts[low][1] } }
}
// The part of a line that talks to people. A wrong guess only means that a line of code is read as a sentence too.
const remark = /(?:^\s*(?:\/\/+|\/\*+|\*+(?=\s)|#+|;+|--+|'|%+|<!--|@\*|rem\s)|[\s;,(){}>](?:\/\/+|\/\*+|#+(?=\s)|--+(?=\s)|<!--))\s*(?<said>\S.*)$/di

// "Authorization: Bearer …" in a command or in a program
const bearer = /\bAuthorization["']?\s*[:=,]\s*["']*(?:Bearer|Token|ApiKey)\s+(?<value>[^\s"'`,\]\\]{6,})/dgi
const headers = [/\bAuthorization["']?\s*[:=]\s*[["']*(?:(?:Token|ApiKey|Digest|Negotiate|NTLM|Bearer|Basic|AWS4-HMAC-SHA256)\s+)?(?!(?:Digest|Negotiate|Bearer|Basic)(?![\w.+/=-]))(?<value>[^\s"',\]]{6,})/dgi, /\b(?:Set-)?Cookie["']?\s*[:=]\s*[["']*(?<value>[^\s"'\]=;]+=[^"'\]\r\n]*)/dgi, /[\s;+](?:connect\.sid|[\w-]{1,40}_session|\.ASPXAUTH)=(?<value>[^\s;&"']+)/dgi]
const personal = [/(?<value>(?<![\w.+-])(?!git@)[\w.+-]{1,64}(?:@|%40)[\w-]{1,63}(?:\.[\w-]{1,63}){0,4}\.[a-z]{2,24})(?![\w-])/dgi, /(?<value>[\w０-９Ａ-Ｚａ-ｚ＿．＋－.+-]{1,64}＠[\w０-９Ａ-Ｚａ-ｚ－-]{1,63}(?:[．.][\w０-９Ａ-Ｚａ-ｚ－-]{1,63}){1,5})/dg]
const phone = /(?<![\w.０-９+-])(?:\+81|\+\d{1,3}|\(?[0０])(?!\d-\d\d-\d{4}(?!\d))[\d０-９()（）‐－−–—―‑ーｰ -]{7,18}[\d０-９](?![\w０-９-])/g, card = /(?<![\d-])(?:[3-6]|2[2-7])(?:\d[ -]?){10,17}\d(?![\d-])/g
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
// 「パスワード（変更日）: …」 tells about the password.
const isToldAbout = between => { const note = /^[\s"'`*_]{0,3}[（(]([^（）()]{1,40})[）)]/.exec(between)?.[1] ?? ''; return aspect.test(note) || /(?:パス|フォルダ|ディレクトリ)$/.test(note) }
// In a document "PGPASSWORD=… psql -h db1" is a command, and the first word alone is the value.
const command = /^\S+(?=\s+(?:&&|\|\|?\s|[\w./-]+\s(?:[^\r\n]{0,200}\s)?--?[a-z]))/i
const weigh = (name, value) => /^\$?(?:OLD)?PWD$/.test(name) && !/^(?:[.~]|[a-z]:)*[\\/]|^[$%]/i.test(value) ? 3 : secrecy(name)
// The signs before the first Japanese one
const native = /^[\x00-\x7f]*/
// Alone this name marks a line of a test run. In a sentence that gives the value it is a name like any other: 「PASS は … です」
const weighSaid = (name, value) => name === 'PASS' ? 3 : weigh(name, value)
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
// What closes the text around a value is not a part of it: "(using password: NO)"
const closed = value => { let kept = value.trimEnd(); for (let last; (last = kept.at(-1)) && (last === '\\' || (')]}'.includes(last) && !kept.includes('([{'[')]}'.indexOf(last)])));) kept = kept.slice(0, -1); return kept }
// A value goes on to the end of its quotation marks, to the next blank or to a tag. What stands behind a comma in it must not stay readable.
const closing = { '"': '"', "'": "'", '`': '`', '「': '」', '『': '』', '“': '”', '‘': '’' }
// 「ID/PW: app / …」: the first word is the name of the user, and the rules for couples find the second.
const firstOf = couple.slice(1, 4).map(one => new RegExp(one, one.flags.replace('g', '')))
function isFirst(text, name, from) {
  // The first name of a line stands behind its beginning, so the look back holds that sign as well.
  const start = Math.max(0, name - 50), near = start + Math.max(0, text.slice(start, name).lastIndexOf('\n')), lead = couplesOf.exec(text.slice(near, name))
  // The couple has to begin before that name. Another one may stand in the next line.
  return Boolean(lead) && firstOf.some(one => { const at = near + lead.index, found = one.exec(text.slice(at, from + 300)); return found !== null && at + found.index <= name && at + found.indices.groups.value[0] > from })
}
// A command stands between backticks as a whole, and its last word may be the value: `mysql -u app -p…`
const untilTick = (text, from, to) => {
  const at = text.slice(from, to).indexOf('`'); if (at < 0) return to
  const before = text.slice(Math.max(0, from - 1000), from)
  return before.slice(before.lastIndexOf('\n') + 1).split('`').length % 2 ? to : from + at
}
const enclosed = (text, from, value) => { const mark = closing[text[from - 1]]; return mark ? value.split(new RegExp(String.raw`(?<!\\)${mark}`))[0] : value.slice(0, untilTick(text, from, from + value.length) - from) }
function endOf(text, from, to, open = text[from - 1]) {
  const mark = closing[open]
  if (mark) {
    let at = to
    while (at < text.length && text[at] !== mark && text[at] !== '\n') at += text[at] === '\\' && !/[」』]/.test(mark) ? 2 : 1
    if (text[at] === mark) return at
  }
  const end = untilTick(text, to, to + /^(?:(?!<\/?[a-z][\w-]{0,20}\s?\/?>)(?:[^\s"'`,;&|<>()[\]{}\\\x80-\uffff]|(?!["'`][^\x00-\x7f])[^\s\w\\\x80-\uffff](?![\s,;)\]}>"'`]|$|\w{1,6};|["']?[\w.-]{1,40}(?: [\w.-]{1,40})?["']?\s*[=:])))*/i.exec(text.slice(to, to + 300))[0].length)
  // The bracket of a note in Japanese stays: 「…(検証)」
  return end > to && /[([{<]/.test(text[end - 1]) ? end - 1 : end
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

// Of the lines above the part that is shown, those that name the columns of a dump or of a page
const leadsOf = head => ({
  insert: [...(head ?? '').matchAll(/\binsert\s+(?:(?:\w+\s+){0,2}?[\w.$"`[\]\x80-\uffff]+\s*)?\([^()]{1,4000}\)\s*(?:output\s[^()]{0,200}?)?values?/gi)].at(-1)?.[0], copy: [...(head ?? '').matchAll(/^COPY\s+[\w."]+\s*\([^()]{1,4000}\)\s+FROM\s+stdin[^\n]*/gim)].at(-1)?.[0],
  page: [...(head ?? '').matchAll(/<tr\b[^>]*>(?:(?!<\/tr>|<tr\b)[\s\S]){0,20000}<\/tr>/gi)].map(([row]) => row).filter(row => /<th\b/i.test(row)).slice(-1).map(row => '<table>' + row)[0]
})
// people: a log, data or a statement. notes: a sentence that an author wrote. head: the first line of a table that is shown in part.
// tied: only the values that belong to a name, without those that merely stand in its line. known: values, or the places of what is known in a text.
// subject: the text begins with the subject of a commit.
export function findSpans(whole, { path = '', people = false, known = [], notes = false, tied = false, head, subject = false } = {}) {
  // The blanks of a page. Every other sign stays where it was.
  // Full-width letters and digits are read like the others.
  // In reStructuredText two backticks stand for one.
  const text = whole.replace(/&(?:nbsp|emsp|ensp|thinsp|#160|#xa0|#12288|#x3000);/gi, sign => ' '.repeat(sign.length)).replace(/(?<!`)``(?!`)([^`\n]{1,300})``(?!`)/g, (_, inner) => ' `' + inner + '` ').replace(/(?<![０-９Ａ-Ｚａ-ｚ])ＰＷ(?![０-９Ａ-Ｚａ-ｚ])|[０-９Ａ-Ｚａ-ｚ]/g, sign => sign === 'ＰＷ' ? sign : String.fromCharCode(sign.charCodeAt(0) - 0xfee0))
  const found = [], kind = notes || people ? 'open' : kindOf(path, text), isTalk = !['code', 'data', 'captions'].includes(kind), loose = people ? 'log' : { code: 'code', prose: 'code', open: 'code', captions: 'captions', data: 'data' }[kind]
  const add = (start, value) => { const kept = closed(value); if (kept) found.push([start, start + kept.length]) }
  // The words behind the scope of a commit: "password: allow symbols"
  const scoped = subject ? /^[\w.-]+(?:\([\w./-]+\))?!?:\s+(?=[A-Za-z]+\s+\S)/.exec(text)?.[0].length : undefined
  // The names of columns stand side by side, and none of them is the value of its neighbour.
  let titles = new Set(), starts = [0]
  const isTitle = at => { if (!titles.size) return false; let low = 0, high = starts.length; while (high - low > 1) { const middle = (low + high) >> 1; if (starts[middle] <= at) low = middle; else high = middle } return titles.has(low) }
  // `offset`: where the part begins in the text, or a function that tells the place of each of its signs. Then something may stand between two signs of a value: Qx7<b>m</b>K2
  const run = (rules, part, offset, { level, soft = loose, whole = false, most = 3, cut, isSaid } = {}) => {
    const placeOf = typeof offset === 'function' ? offset : at => offset + at
    for (const one of rules) {
      const past = { end: 0 }
      for (const { groups, indices } of walk(one, part, past)) {
        if (indices.groups.name && (isTitle(placeOf(indices.groups.name[0])) || (isTalk && isFirst(part, indices.groups.name[0], indices.groups.value[0])))) continue
        // In a Japanese text the value ends where the other letters begin: 「PW：…（仮）」. A word before 「で」 belongs to a sentence: 「Keycloak で管理」
        // `app` / `…`: what stands in quotation marks ends with them.
        const [from] = indices.groups.value, inner = enclosed(part, from, groups.value).replace(/(?<=.{3})<(?:br|\/\w{1,10})\s*\/?(?:>.*)?$/is, ''), first = (typeof cut === 'function' ? cut(groups.name, part.slice(indices.groups.name?.[1], from)) : cut)?.exec(inner)?.[0] ?? inner, lead = native.exec(first)[0], own = lead.length < first.length ? lead.replace(/\s*[([{<]$/, '') : lead, to = from + (own.trim().length > 3 ? own : first).length, value = closed(part.slice(from, to).trim()), named = indices.groups.name, rest = part.slice(to, to + 20), isPart = !isSaid && /^[\u3000-\u9fff\uff00-\uffef]/.test(rest) && !isNoted(rest, true)
        if (!isSecret(level ?? Math.min(most, (isSaid ? weighSaid : weigh)(groups.name, value), isPart || isToldAbout(part.slice(named[1], from)) ? 1 : 3), value, soft) || isRound(part, named?.[0], groups.name) || placeOf(from) === scoped) continue
        // In a list of commits every line begins with a number, the one that speaks of a password as well, and the command stands above it.
        if (named && /^[0-9a-f]{7,40}$/.test(value) && /\n/.test(part.slice(named[1], from)) && /(?:^|\n)[ \t*|\\/_]*[0-9a-f]{7,40}[ \t][^\n]*$|\bgit[ \t][^\n]*$/.test(part.slice(Math.max(0, named[0] - 300), named[0]))) continue
        // A line of settings holds the value itself, however it looks.
        if (value[0] === '|' || (soft && isWhere(value)) || isJoined(part, from, value)) continue
        if (one.isLoose && (isPlace(value) || topic.test(value) || (one.isNear && isField(value) && !(one.isUsed && /\d$/.test(value))) || (one.isAside && isThing(value)))) continue
        // getSecret("shop-db-password") tells where the secret lies.
        if (groups.callee !== undefined && !turning.test(groups.callee)) continue
        // "the Secret `shop-db`" of Kubernetes is the name of a place. "Secret": "…" in a file of settings is the value.
        if (/^secret$/i.test(groups.name) && /^\s+["'`]$/.test(part.slice(named[1], from)) && (/\bin $/i.test(part.slice(Math.max(0, named[0] - 4), named[0])) ? /^[a-z\d][a-z\d.-]*$/.test(value) : groups.name === 'Secret' && /^[a-z\d]+(?:-[a-z\d]+)+$/.test(value)) && isWords(value, 1)) continue
        // gcloud secrets versions access latest --secret=orders-db: which one of them to show
        if (/^-*secret(?:-(?:id|name))?$/i.test(groups.name) && /\b(?:gcloud|aws|az)\b[^\n]{0,120}?\s(?:secrets|secretsmanager|keyvault)\b[^\n]*$/.test(part.slice(Math.max(0, named[0] - 200), named[0]))) continue
        // 'password' => env('DB_PASSWORD', '…'): the call goes on behind the bracket, and what it takes is found by itself.
        if (/^[A-Za-z_$][\w.$:>-]*\($/.test(part.slice(from, to)) && /["'`]/.test(part[to] ?? '')) continue
        if (named && ((getter.test(groups.name) && /^\s*\(\s*["'`]$/.test(part.slice(named[1], from))) || getter.test(groups.callee?.replace(/.*(?:::|->)/, ''))) && isWords(value, 1)) continue
        // Hidden here, but no reason to hide them elsewhere: "credentials: shop-prod-profile" names an account.
        if (tied && level === undefined && weigh(groups.name, value) < 3 && /[-_.:/]/.test(value) && isWords(value, 1)) continue
        const kept = closed(part.slice(from, whole ? endOf(part, from, to, groups.open) : to))
        found.push([placeOf(from), placeOf(from + kept.length - 1) + 1])
        if (to - from > 1000) past.end = to
      }
    }
  }
  const japanese = (part, offset) => { run([...certain, ...going, ...given, ...exchanged, ...former, ...another], part, offset, { whole: true, isSaid: true }); run([...likely, ...replaced], part, offset, { most: 1 }) }
  const words = (part, offset) => { japanese(part, offset); run(inEnglish, part, offset, { whole: true, isSaid: true }); run([...perhaps, ...changed], part, offset, { most: 1 }); run([handed], part, offset, { level: 1 }); run([quotedAs], part, offset, { level: 3 }); pairs(part, offset) }
  const pairs = (part, offset) => { run(couple, part, offset, { level: 3, whole: true }); run([coupled], part, offset, { level: 1 }) }
  run(formats, text, 0, { level: 9 }); run(shapes, text, 0, { level: 1 }); run(typed, text, 0, { level: 3, soft: null, whole: true }); run(placed, text, 0, { level: 3, soft: null })
  // Where the columns have names, those tell what the other values are.
  const leads = leadsOf(head), beyond = (lead, read) => { if (!lead) return read(text, add); const shift = lead.length + 1; return (read(lead + '\n' + text, (start, value) => { if (start >= shift) add(start - shift, value) }) ?? []).map(place => place.map(at => at - shift)) }
  const told = leads.insert || /\binsert\b/i.test(text) ? beyond(leads.insert, inInserts) : []
  if (leads.copy || /^COPY\s/im.test(text)) beyond(leads.copy, inCopies)
  if (/\bset\b[^;]{0,4000}?\bwhere\b/i.test(text)) inUpdates(text, add)
  for (const [one, level] of login) run([one], text, 0, { level })
  if (!['code', 'data', 'captions'].includes(kind)) run(signedIn, text, 0, { level: 1 })
  // In a program the two stand in quotation marks. A page and a template hold words as well.
  if (/\s\/\s|／/.test(text)) run([whoever[['code', 'data', 'shell'].includes(kind) && !/\.(?:x?html?|cshtml|razor|vue|jsp|erb|blade\.php)$/i.test(path) ? 1 : 0]], text, 0, { level: 3, soft: 'log' })

  const rows = text.split('\n')
  for (const row of rows) starts.push(starts.at(-1) + row.length + 1)
  const { fenced, coded, shown } = kind === 'prose' ? fences(rows) : {}
  // Tables stand between "```", in plain texts and in notes as well, but in no program.
  if (!['code', 'captions', 'shell', 'markup', 'data'].includes(kind)) titles = inTables(rows, starts, head, add, { isFile: isTable(path), isRead: (i, row) => kind !== 'prose' || fenced.has(i) || (shown.has(i) && !row.includes(',')), isCoded: i => Boolean(coded?.has(i)) })
  if (/<t[hr]\b/i.test(text)) for (const at of beyond(leads.page, inPages)) for (let i = starts.findIndex((start, k) => (starts[k + 1] ?? Infinity) > at[0]); i < rows.length && starts[i] < at[1]; i++) titles.add(i)
  const isPage = /\.x?html?$/i.test(path), talks = isPage || ['settings', 'markup'].includes(kind), silent = kind === 'code' && keyword.test(text) ? commentsIn(path, rows) : null
  for (const [from, to] of regions(rows, fenced)) {
    const part = rows.slice(from, to).join('\n'), at = starts[from], open = ['settings', 'shell', 'open'].includes(kind) || fenced?.has(from)
    run(beside, part, at); if (/<\/(?:div|p|li|span)>/i.test(part)) run(stacked, part, at, { most: 1 }); run([named], part, at, { whole: true }); inTags(part, at, add, { page: kind === 'code', soft: loose })
    // Text inside quotation marks may be a header, an address, a command or the settings of a connection.
    for (const { groups, indices } of part.matchAll(/(?<q>["'`])(?<value>(?:\\.|(?!\k<q>)[^\\\r\n]){1,2000})\k<q>/dg)) if (keyword.test(groups.value)) { const start = at + indices.groups.value[0]; run([assigned, header], groups.value, start, { soft: 'code', whole: true }); inConnection(groups.value, start, add) }
    if (people || notes) { const bare = untagged(part), placeOf = place => at + bare.at(place); words(bare.text, placeOf); run([stated], bare.text, placeOf, { whole: true, most: notes ? 1 : 3 })
      const same = plainNames(part); if (same !== part) { japanese(same, at); pairs(same, at); run([named, reported], same, at, { whole: true }) } }
    run([keyed], part, at); if (/\sfrom\s/.test(part)) run(switched, part, at, { level: 3, soft: 'code' })
    if (kind === 'settings' || people) run(memo, part, at)
    run([couple.at(-1)], part, at, { level: 3, whole: true })
    if (!people && !notes) run([bearer], part, at, { level: 2 })
    if (people) { run([reported, assigned, option], part, at, { whole: true }); run([encoded], part, at) }
    // In a shell the value ends with the word. A line of settings belongs to it as a whole.
    else if (open && !notes) { if (kind !== 'shell') run(lines, part, at, { soft: null, cut: (name, sign) => sign === '=' && (fenced || /^[A-Z][A-Z\d_]*$/.test(name)) ? command : null }); run(plain, part, at, { soft: null }); run([assigned, option], part, at, { soft: null, whole: true, isSaid: kind === 'shell' }); run([ending], part, at, { soft: 'code', whole: true }); if (/(?:\.(?:conf|cnf|cfg|ini|ovpn)|rc)$/i.test(path)) run(spaced, part, at, { soft: null }) }
    // Between the tags of XML and in its comments a line may be a setting or a sentence. One word at its end is no sentence.
    else if (kind === 'markup') run([ending], part, at)
    // The options of PowerShell need no quotation marks either.
    else if (notes || /\.psm?1$/i.test(path)) run([option], part, at, { whole: true })
    if (open) inConnection(part, at, add, people)
    if (people) run(headers, part, at, { level: 9 })
    for (let i = from; i < to; i++) {
      if (!keyword.test(rows[i]) || titles.has(i)) continue
      const written = kind === 'prose' && !fenced.has(i) && !coded.has(i), said = written || kind === 'open' || kind === 'data' ? null : remark.exec(rows[i]) ?? (silent?.has(i) ? /(?<said>\S.*)$/d.exec(rows[i]) : null)
      const same = written || fenced?.has(i) ? plainNames(rows[i]) : rows[i]
      if (same !== rows[i]) { inSentence(same, starts[i], add); japanese(same, starts[i]); pairs(same, starts[i]); run([named], same, starts[i], { whole: true }) }
      if (written) inSentence(rows[i], starts[i], add)
      else if (kind === 'settings' || isPage) inSentence(rows[i], starts[i], add, { code: true, page: isPage })
      // A line may be broken behind 「パスワードは」.
      if (written || fenced?.has(i)) words(/(?:は|が|を)[、,]?\s*$/.test(rows[i]) ? rows.slice(i, i + 3).join('\n') : rows[i], starts[i])
      // <p>パスワードは <code>…</code> です。</p>  in a document, and in the page that a program makes
      if (/<\/(?:strong|b|span|code|em|font)>/i.test(rows[i])) { const bare = untagged(rows[i]), placeOf = at => starts[i] + bare.at(at); words(bare.text, placeOf); run([named, stated], bare.text, placeOf, { soft: 'code', whole: true }) }
      // On a page, the words between its tags. A picture may be written into a line, so nothing here may look back.
      else if (talks) { const line = untagged(rows[i]); for (const { 0: part, index } of line.text.matchAll(/[^<>]+/g)) { const placeOf = at => starts[i] + line.at(index + at); words(part, placeOf); run([named], part, placeOf, { whole: true }) } }
      if (said) { inSentence(said.groups.said, starts[i] + said.indices.groups.said[0], add, { code: true }); words(said.groups.said, starts[i] + said.indices.groups.said[0]) }
      if (!tied && !told.some(([from, to]) => from <= starts[i] + rows[i].length && to >= starts[i])) nearName(rows[i], starts[i], add, { whole: ['settings', 'shell', 'captions'].includes(kind) || Boolean(fenced?.has(i)) })
      underName(rows, i, starts, add, { isBare: kind !== 'code' })
      inTuple(rows[i], starts[i], add)
      if (kind !== 'code') belowPointer(rows, i, starts, add)
      if (isTalk) inPlaces(rows, i, starts, add)
    }
  }
  if (people) {
    run(personal, whole, 0, { level: 9 })
    for (const match of text.matchAll(card)) if (isCard(match[0].replace(/\D/g, ''))) add(match.index, match[0])
    for (const match of text.matchAll(phone)) if (/^(?:0[1-9]\d{8,9}|81[1-9]\d{8,9}|(?!0|81)\d{10,13})$/.test(match[0].normalize('NFKC').replace(/^(\+\d{1,3}\s?)\(0\)/, '$1').replace(/\D/g, ''))) { const open = /^\((?!.*\))/.test(match[0]) ? 1 : 0; add(match.index + open, match[0].slice(open)) }
  }
  // A manual or a file of settings that somebody handed over is written like any other of its kind. The lines of a log are not.
  if (people && /\.(?!(?:txt|text|log|out|err|csv|tsv|eml|diff|patch|\d+)$)\w+$/i.test(path)) found.push(...findSpans(text, { path, tied, head }))
  for (const range of known.spans ? known.spans(text, path, tied) : placesOf(known, text)) found.push(range)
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

// Lines of a document that show settings, commands or what they printed. A program in another language is treated as code, and below a query its result may be `shown`.
const printing = /^(?:|sh|bash|zsh|shell|console|terminal|bat|cmd|ya?ml|ini|env|dotenv|properties|toml|conf|cfg|config|nginx|apache|systemd|hosts|http|dockerfile|text|txt|plain|plaintext|none|raw|ascii|ansi|csv|tsv|table|logs?|output|stdout|results?)$/
function fences(rows) {
  const fenced = new Set(), coded = new Set(), shown = new Set()
  let open = null
  rows.forEach((row, i) => { const mark = /^\s*(?:```|~~~)\s*(\w*)/.exec(row); if (mark) open = open === null ? mark[1].toLowerCase() : null; else if (open !== null && !/^(?:markdown|mdx?)$/.test(open)) { (printing.test(open) ? fenced : coded).add(i); if (/sql|^(?:oracle|powershell|pwsh|ps1)$/.test(open)) shown.add(i) } })
  return { fenced, coded, shown }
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
    const levelOf = (names, value) => Math.max(...names.map(name => weigh(name, value.trim())))
    if (!names.some(name => keyword.test(name))) continue
    for (const [at, value] of values) if (isSecret(levelOf(names, value), value.trim(), soft)) add(offset + at, value)
    content.lastIndex = indices[0][1]
    const inside = groups.rest.endsWith('/') ? null : content.exec(text)
    if (!inside) continue
    const level = levelOf(names, inside.groups.value), own = levelOf([groups.tag], inside.groups.value)
    if (isSecret(page ? Math.max(own, Math.min(level, 1)) : level, inside.groups.value.trim(), soft)) add(offset + inside.indices.groups.value[0], inside.groups.value)
  }
}

// A generated value in the same line as such a name belongs to it, whatever stands between them: getenv("DB_PASSWORD", "…"), SetEnv, a declaration.
const token = /(?:(?!["'`<>()[\]{}|,;=:]|&\w+=)[!-~]){6,}(?:={1,2}(?![\w"'`$({[]))?/g
function made(part, offset, add, isFree = () => true) {
  // The path of a page, its parameters and the name of a file are none.
  for (const { 0: piece, index } of part.matchAll(token)) { const lead = /^[-+*/\\.@$]*/.exec(piece)[0].length; if (looksMade(piece.slice(lead)) && !/\?|^%2F|^\/[a-z][\w.-]*\//i.test(piece) && !isWhere(piece) && !isTitled(piece.slice(lead), part.slice(index + piece.length, index + piece.length + 20)) && isFree(index)) add(offset + index + lead, piece.slice(lead)) }
}
// The name of a setting may hold digits among its letters: neo4j_password, fs.s3a.secret.key, k8sHost. It stands before its sign. Anywhere else it ends with what it holds, is written in one manner, and only the usual abbreviations hold a digit: "adm1n_pass" is a password.
const isTitled = (piece, rest) => {
  const parts = piece.split(/[_.$-]+|(?<=[a-z\d])(?=[A-Z])/).filter(Boolean); if (parts.length < 2 || !parts.some(part => /^(?:[A-Za-z]{3,}|PW|Pw|pw)$/.test(part))) return false
  if (/^["'`]?(?:\s*(?:[:=]|=>|\]\s*[:=])|\s+value\s*=)/.test(rest)) return parts.every(part => /^(?:[A-Za-z]{1,12}\d{0,4}|[A-Za-z]{1,5}\d{1,2}[A-Za-z]{1,4}\d?)$/.test(part))
  return secrecy(piece) > 1 && parts.every(part => /^(?:[a-z]{1,12}\d{0,3}|[a-z]\d{1,2}[a-z]{1,2}|neo4j|log4j2)$/i.test(part)) && /^(?:[^A-Z]+|[^a-z]+|[A-Za-z][a-z\d]*(?:[A-Z][a-z]+)+)$/.test(piece)
}
// Functions that turn a value into something else
const turning = /hash|crypt|encode|decode|md5|sha\d|digest|make|pbkdf2|argon2|password|secure|(?:aws|to|ptr)\.\w{0,20}string/i
const getter = /(?:^|\.)(?:[gG]et|[fF]etch|[rR]ead|[lL]oad|[fF]ind|[lL]ook_?[uU]p|[rR]esolve|[rR]etrieve|[dD]escribe|[lL]ist|[hH]as|[dD]elete|[rR]emove)(?![a-z])[\w$]*$/
const quoted = row => [...row.matchAll(/(?<q>["'`])(?<text>(?:\\.|(?!\k<q>)[^\\]){1,2000})\k<q>/dg)].map(({ groups, indices }) => [indices.groups.text[0], groups.text])
// A few names say that their value is no secret, whatever else the line speaks of: requestId, trace_id, transcript_path, version, commit, and the public half of a key, as in "… Tokens.Jwt, PublicKeyToken=…".
// Others tell a place or a format. Any other name may stand for the secret itself: {"message":"password changed","new":"…"}
const single = new Set(('sha commit revision version build trace traceparent span pod host hostname server cluster node container service image tag region zone bucket database schema table charset collation encoding locale lang timezone driver dialect logger thread').split(' ')), joint = new Set([...single, 'id', 'ids', 'uuid', 'guid', 'sha', 'path', 'file'])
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
  else for (const [start, part] of quoted(row)) if (!isFree(start)) continue; else if (/^[^\s=:/]{8,64}$/.test(part) && looksMade(part)) { if (!isTitled(part, row.slice(start + part.length, start + part.length + 20))) add(offset + start, part) } else made(part, offset + start, add, index => isFree(start + index))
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

// 「PW：検証 …、本番 …」, 「パスワード：…（検証） …（本番）」, and below the name one line for each: 「検証：…」
const PLACE = R`(?:(?:検証|本番|開発|ステージング|テスト|ローカル|旧|新|変更[前後])(?:環境|用|機|サーバー?)?|(?:stg|staging|prod(?:uction)?|dev(?:elopment)?)(?![A-Za-z\d]))`
const places = [rule(R`(?<![\w./@-])${PLACE}(?:${GAP}[:：は]${GAP}|[ \t\u3000]{1,4}|(?<=[^\x00-\x7f]))${OPEN}(?<value>[!-~]{4,200}?)(?=${CLOSE}(?:\s|$|[^!-~]))`), rule(R`(?<![!-~])${OPEN}(?<value>[!-~]{4,200}?)(?=${CLOSE}${GAP}[（(]${PLACE}[）)])`)], placeAlone = rule(R`^[\s>・*-]*${PLACE}${GAP}[:：]${GAP}${OPEN}(?<value>[!-~]{4,200}?)(?=${CLOSE}${NOTE}\s*$)`, 'di')
const named1 = [SPOKEN, LATIN].map(name => new RegExp(name + R`(?:[（(][^（）()\r\n]{1,20}[）)])?[\s】\]*_]{0,4}(?<sign>[:：]?)`))
function inPlaces(rows, i, starts, add) {
  const lead = named1.map(one => one.exec(rows[i])).find(Boolean); if (!lead) return
  const from = lead.index + lead[0].length, rest = rows[i].slice(from), take = (one, text, offset) => { for (const { groups: { value }, indices } of one.global ? text.matchAll(one) : [one.exec(text)].filter(Boolean)) if ((isNoted(text.slice(indices.groups.value[1]), true) || !/^[\s\u3000]?[ぁ-ん]/.test(text.slice(indices.groups.value[1]))) && isSecret(weighSaid(lead.groups.name, value), value, 'code')) add(offset + indices.groups.value[0], value) }
  if (lead.groups.sign) for (const one of places) take(one, rest, starts[i] + from)
  if (!rest.trim()) for (let k = i + 1; k < i + 9 && placeAlone.test(rows[k]); k++) take(placeAlone, rows[k], starts[k])
  // 「接続パスワードを変更します。」, and below it 「変更前：…」 and 「変更後：…」
  if (/変更|更新|リセット|切り?替え|変わ/.test(rows[i])) { let k = i + 1; while (k < i + 4 && !rows[k]?.trim()) k++; for (; k < i + 9 && /^[\s>・*-]*(?:変更[前後]|旧|新)/.test(rows[k] ?? ''); k++) take(placeAlone, rows[k], starts[k]) }
}
// user, password = "bob", "…"
const tuple = /^(?:(?:const|let|var|my|local)\s{1,4})?[([]?\s{0,4}(?<names>\$?[\w.]{1,60}(?:\s{0,4},\s{0,4}\$?[\w.]{1,60}){1,9})\s{0,4}[)\]]?\s{0,4}(?::=|=)(?!=)\s{0,4}[([]?\s{0,4}(?<values>(?:"[^"\r\n]{0,200}"|'[^'\r\n]{0,200}'|[\w.$-]{1,60})(?:\s{0,4},\s{0,4}(?:"[^"\r\n]{0,200}"|'[^'\r\n]{0,200}'|[\w.$-]{1,60})){1,9})/d
function inTuple(row, offset, add) {
  const blank = row.length - row.trimStart().length, found = tuple.exec(row.slice(blank)); if (!found) return
  const names = found.groups.names.split(/\s*,\s*/), from = blank + found.indices.groups.values[0]
  for (const [n, { 0: value, index }] of [...found.groups.values.matchAll(/"[^"]*"|'[^']*'|[\w.$-]+/g)].entries()) if (/^["']./.test(value) && isSecret(secrecy(names[n]), value.slice(1, -1), 'code')) add(offset + from + index + 1, value.slice(1, -1))
}

// UPDATE settings SET updated_by = '…', value = '…' WHERE name = 'smtp.password': the column that holds the setting, and without such a name the first one that is not kept by the program itself
const updating = /\bSET\s(?<sets>(?:[^;']|'(?:[^'\\]|''|\\.){0,400}'(?!')){1,2000}?)\bWHERE\b(?<where>(?:[^;']|'(?:[^'\\]|''|\\.){0,400}'(?!')){1,600})/dgi
const holding = /^(?:\w+_)?(?:v|val(?:ue)?s?|contents?|params?|text|data|atai|naiyo|settei)(?:_\w+)?$|(?:value|content|param)$/i, keeping = /^(?:upd|ins|cre|reg|mod|del|last|valid)|(?:_|[a-z](?=[A-Z]))(?:by|at|on|date|time|user|status|flag|flg|version|ver|memo|notes?|remarks?|comments?|name|label|category|group|type|kind|sort|order|no|id|cd|code)$|^(?:status|version|memo|notes?|remarks?|comments?|name|label|category|type|kind|context|scope|env\w*)$/i
function inUpdates(text, add) {
  for (const { groups, indices } of text.matchAll(updating)) {
    const names = [...groups.where.matchAll(/=\s*N?'([\w.-]{1,100})'/g)].map(([, name]) => name).filter(name => secrecy(name) > 1); if (!names.length) continue
    const sets = [...groups.sets.matchAll(/([\w.\x80-\uffff]{1,60})["`\]]?\s*=\s*N?'((?:[^'\\]|''|\\.){1,400})'/dg)].map(found => ({ column: found[1].split('.').at(-1), value: found[2], at: found.indices[2][0] }))
    const own = sets.find(({ column }) => holding.test(column)) ?? sets.find(({ column }) => !keeping.test(column) && !secrecy(column))
    if (own && names.some(name => isSecret(secrecy(name), own.value, 'data'))) add(indices.groups.sets[0] + own.at, own.value)
  }
}

// The value alone on the next line, also between "```"
function belowPointer(rows, i, starts, add) {
  const [name, least] = pointing.map(([one, most]) => [one.exec(rows[i])?.groups.name, most]).find(([name]) => name) ?? []
  if (!name) return
  // Below "ID" and its value the next name gives a value as well.
  const above = []; for (let k = i - 1; k > i - 8 && above.length < 2; k--) if (rows[k]?.trim()) above.push(rows[k])
  const most = /^\s*[!-~]{2,60}\s*$/.test(above[0]) && whose.test(above[1]) ? 3 : least
  // A mail draws a line around it.
  const near = Array.from({ length: 8 }, (_, k) => i + 1 + k).filter(k => !/^[\s>]*([-=_*#━─═＝－―＊])\1{2,}\s*$/.test(rows[k])).slice(0, 4), below = near.filter(k => /[^\s`~>]/.test((rows[k] ?? '').replace(/^\s*(?:```|~~~).*$/, ''))), isPair = /(?:\bID|ユーザー?(?:名|ID)?|アカウント|\buser(?:name)?|\blogin)\s*(?:と|・|、|,|\/|／|and)\s*\S*$/i.test(rows[i].slice(0, rows[i].search(keyword)))
  if (!below.length) return
  // 「ID とパスワードは以下です。」 gives two words: in one line, or the second one below the first.
  const both = /^[\s>]*(?:[-*・]\s*)?[\w.@+-]{1,60}\s*[/／]\s*(?<value>[!-~]{4,200})\s*$/d.exec(rows[below[0]])
  if (both) { if (isSecret(Math.min(most, weighSaid(name, both.groups.value)), both.groups.value, 'code')) add(starts[below[0]] + both.indices.groups.value[0], both.groups.value); return }
  const alone = /^[\s>]*(?:[-*][ \t\u3000]+|・[ \t\u3000]*)?["'`「*]{0,3}(?<value>[!-~]{4,200}?)["'`」*]{0,3}\s*$/d
  // A line may have a name of its own, which tells what it holds: "LoginId=…" below [Auth]
  const put = (at, { groups: { value }, indices }, most) => {
    const title = /^[A-Za-z][A-Za-z_.-]{2,60}(?==[^=])/.exec(value)?.[0], start = starts[at] + indices.groups.value[0]
    if (title && isWords(title, 1)) { const own = value.slice(title.length + 1); if (looksMade(own) && !hasOwnName(title + '=') && !/(?:^|[_.-])(?:user(?:name)?|login|account|uid|id|e?-?mail|name|port|url|path)$/i.test(title)) add(start + title.length + 1, own); return true }
    if (!isSecret(Math.min(most, weighSaid(name, value)), value, most > 1 ? 'code' : undefined)) return false
    add(start, value); return true
  }
  let k = below[isPair && below.length > 1 ? 1 : 0], one = alone.exec(rows[k])
  if (one) put(k, one, most)
  // A column of generated words may follow.
  while (one && k < i + 200 && (one = alone.exec(rows[++k] ?? '')) && put(k, one, Math.min(1, most)));
}
// "In the second pass: `bind2` …" speaks of a round, and "pass = case-11, fail = case-12" of the results of tests.
const results = /(?<![\w-])(?:fail(?:ed)?|ng|blocked|skip(?:ped)?)["'`*]*\s*[:=＝：]/i
// "FTP login failed: host=… user=… pass=…" is no test.
const signsIn = /(?<![\w-])(?:user(?:name)?|login|account|host|uid)["']?\s*[:=]/i
const isRound = (text, at, name) => {
  if (!/^pass$/i.test(name)) return false
  if (/\b(?:first|second|third|fourth|last|final|next|each|every|one|two|single|another|initial|extra|earlier|later|previous|same) $/i.test(text.slice(Math.max(0, at - 10), at))) return true
  const before = text.slice(Math.max(0, at - 300), at).split('\n').at(-1), after = text.slice(at, at + 300).split('\n')[0]
  return !signsIn.test(before + after) && (results.test(after) || results.test(before))
}
function inSentence(row, offset, add, { code = false, page = false } = {}) {
  const each = new RegExp(sentence)
  for (let found; (found = each.exec(row));) {
    const { groups, indices } = found
    // "host:db1,password:…": the value of one name may hold the next one.
    if (!keyword.test(groups.name)) { each.lastIndex = indices.groups.sign[1]; continue }
    // On a page the next tag ends the value.
    const [from, to] = indices.groups.value, given = enclosed(row, from, groups.value), next = row.slice(from, to + 45).search(/[;,&][\w .-]{1,40}[=:]/), cut = next < groups.value.length ? next : -1, value = closed((page ? given.split('<')[0] : cut < 0 ? given : given.slice(0, cut)).replace(/(?:\*\/|-->|[;,.])+$/, '')), end = cut >= 0 ? from + cut : !/^[*_]/.test(row.slice(to)) ? endOf(row, from, to, groups.open) : to
    // "id/password: name/…" is told apart elsewhere, and "*name" is a reference of YAML.
    if (isRound(row, indices.groups.name[0], groups.name) || isFirst(row, indices.groups.name[0], from) || (code && (row[from - 1] === '*' || /^["']/.test(value)))) continue
    // In a line of code that somebody has switched off, a call or a member of something is no value.
    if (code && (/[()]/.test(value) || /^[a-z_$][\w$]*(?:\.[\w$]+)+$/i.test(value) || (!looksMade(value) && (/\s/.test(groups.sign) && /=/.test(groups.sign))))) continue
    if (isSecret(groups.name === 'pass' || isToldAbout(row.slice(indices.groups.name[1], from)) ? 1 : weigh(groups.name, value), value, 'code') && (groups.end !== undefined || looksMade(value))) add(offset + from, code ? value : row.slice(from, end))
  }
}
// In a sentence, a value without quotation marks counts only when it looks generated. Names such as parseJwt2 are code.
const bare = rule(LABEL + R`(?<value>(?=[^\s"',;&()]*[A-Za-z])(?=[^\s"',;&()]*\d)[^\s"',;&()]{8,})`, 'gi')
export const speaksSecret = (text, known = []) => findSpans(text, { known, notes: true }).length > 0 || [...text.matchAll(bare)].some(({ groups }) => secrecy(groups.name) && isSecret(1, groups.value))
