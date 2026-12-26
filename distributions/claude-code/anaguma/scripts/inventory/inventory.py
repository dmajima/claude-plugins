"""在庫（B15 `inventory scan --run <R>`）。

対象は読むだけ（書き込まない・対象のスクリプトを実行しない）。読み取りは core.safe_io（リンク非追従・実体パスの封じ込め）だけで、
一覧は os.listdir と lstat。リンク・junction・reparse point は先を読まず（os.readlink の文字列だけで内外を分ける）、
do_not_read（references/evidence/do-not-read.json。ダンプ・ログ・バックアップ・本番データの複製）・名前でバイナリと分かるファイル・
特殊なファイル（FIFO・デバイス・Windows の予約名）は開かない。

上限（超えたら新しい仕事の発行をやめ、在庫を「未完了」として LIMIT_EXCEEDED で止める）:
ファイル 20,000（数えるのはフォルダ以外の全件。N 件目までは数え、N+1 件目で止める）・seed 走査で読むバイト 256 MiB・
1 ファイル 2 MiB（超えるファイルは読まずに「読み取りの打ち切り」として注意に出す。lockfile は B18 が別に読むので注意に
出さない）。本モジュールで決めた上限: 時間 DEADLINE_S 秒・候補 MAX_CANDIDATES 件（どちらも超えたら同じく LIMIT_EXCEEDED）。

診断を始める前の確かめ（diagnosis_gate。B15 と B16・B17 が呼ぶ。scope の記録を読むだけ）: 対話は ① の資産区分の記録、非対話は
承認記録つきの範囲（scope.json の confirmed）、顧客の資産は静的でも承諾の記録（初めての顧客の B15 は入力要求を通ったこと）。
無ければ対象を読まずに止める（ASSET_CLASS_UNKNOWN・SCOPE_UNCONFIRMED・CONSENT_*）。手順の順をモデルに任せない（fail-closed）。
先に、事前の記録（B06 の tree-before.json）がネットワークや装置の場所を指すリンクか git の値を記録していれば止める
（TARGET_LINK_NETWORK）。その実行の記録が無い・読めない・形が違うときと、記録の status が
ok でないとき（B06 が検査不能で終えた）も同じく止める。

生成物と依存のフォルダ（.git・node_modules・venv・__pycache__・.claude/.local など SKIP_DIRS と、本プラグインの報告書と承諾の
置き場所〔どの深さの .agent/.local/plugins/<名前> も〕と、package.json の隣の
dist・build、*.csproj の隣の bin・obj）は降りずに skipped に理由つきで残す（範囲の規則による除外。黙って省かない）。

作業フォルダの tmp/inventory.json（schema bb.inventory/1）:
- run_id・created_at・target {realpath, key}・limits・complete（上限で止まらなかったか）・limit（超えた上限か null）
- counts: files（数えた件数）・read（読んだ）・scanned（seed を当てた）・bytes_read・not_read・candidates・attention
- files: [{path, kind, language, seed, category, bytes, status, encoding, eol, lines, candidates, notes}]
  kind は KINDS、status は STATUSES。notes はそのファイルの注意の kind の並び
- lockfiles: [{path, format}]（intel/lockfile.py は path だけを読む。format は requirements・package-lock・pnpm-lock・deferred）
- config_files: [{path, category}]（category は CONFIG_CATEGORIES）・claude_ide: [{path}]（対象の中の Claude Code・IDE の設定）
- suppressions: {files: [{path, tool}], inline: [{path, tool, count, lines}]}（対象内の抑止ファイルとインラインの抑止記法）
- attention: [{path, kind, detail, count, lines}]（報告書の「読めなかった・注意」の節の材料。kind は ATTENTION_KINDS）
- links: [{path, kind, dest}]（dest は inside・outside・unknown）・skipped: [{path, reason}]・specials: [{path, kind}]。
  文字列がネットワークや装置の場所を指すリンク（core.netspell）は links にも注意にも所在を残さず、
  counts.links_network と、path が null の注意 1 件（kind は link_network・count は数）だけを出す
- languages: [言語]（技術スタック。seed の言語と seed の外の言語・テンプレート。ファイルの多い順）・language_counts: {seed の言語: 件数}・
  out_of_release_scope: {seed_language: {言語: 件数}, lockfile_format: 件数}
- reasons・reason_counts・seed（版・規則の数・除いた規則・規則の誤り）・candidates_file・candidates_sha256
作業フォルダの tmp/own-places.json（core/names.py の OWN_PLACES_FILE）: run_id・places: [対象からの相対]（飛ばした本プラグインの置き場所）
作業フォルダの tmp/candidates.json（schema bb.candidates/1）: run_id・created_at・items: [{id, path, line, column, length,
rule_id, kind, language, viewpoint_ids, areas, symbol}]（一致した値は持たない）
"""
import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import re
import stat

from core import BBError, jsonio, names, netspell, output, paths, reasons, safe_io, schema, window
from core import deps as deps_mod
from inventory import seed as seed_mod
from scope import scope_guard

SCHEMA = "bb.inventory/1"
CANDIDATES_SCHEMA = "bb.candidates/1"
INVENTORY_FILE = "inventory.json"
CANDIDATES_FILE = "candidates.json"

# 上限（診断全体の上限。0.1.0 は利用者が変えられない定数。試験は limits の注入で小さくする）
MAX_FILES = 20000
MAX_BYTES = 256 * 1024 * 1024
FILE_MAX_BYTES = 2 * 1024 * 1024
# 本モジュールで決めた上限。時間は B15 の Bash の既定の待ち（2 分）を超え得るので長めにとる
DEADLINE_S = 240
MAX_CANDIDATES = 5000
DEFAULT_LIMITS = {
    "files": MAX_FILES, "bytes": MAX_BYTES, "file_bytes": FILE_MAX_BYTES, "deadline_s": DEADLINE_S,
    "candidates": MAX_CANDIDATES, "line_chars": seed_mod.LINE_MAX_CHARS, "hits_per_rule": seed_mod.MAX_HITS_PER_RULE_FILE,
}
LIMIT_LABELS = {
    "files": "在庫で数えるファイルの数", "bytes": "seed 走査で読むバイト数", "deadline_s": "在庫の作成の時間",
    "candidates": "seed の候補の数",
}
NOTE_LINES = 10          # 注意の 1 件に残す行番号の数
SUPPRESSION_LINES = 20   # インラインの抑止記法の 1 件に残す行番号の数
DO_NOT_READ_MAX_BYTES = 1024 * 1024

KINDS = ("code", "template", "config", "lockfile", "doc", "data", "binary", "other")
STATUSES = ("scanned", "not_read", "truncated", "encoding_failed", "binary_content", "unreadable", "lockfile_large",
            "limit")
LIMIT_UNITS = {"files": "件", "bytes": "バイト", "deadline_s": "秒", "candidates": "件"}
# 診断全体の上限（LIMIT_EXCEEDED）で止めた実行は session end へ進み、報告書を作らない。影響の文の最後にそれを書く
# （B15 と、inventory/work.py の B16・B17。次の手段の絞り方は reason-codes.json の LIMIT_EXCEEDED の next）
NO_REPORT = "この実行の報告書は作られません"
ATTENTION_KINDS = ("bidi", "zero_width", "tag_chars", "encoding", "truncated", "line_truncated", "candidates_capped",
                   "link", "link_network", "do_not_read", "special", "unreadable", "unreadable_dir")
ATTENTION_LABELS = {
    "bidi": "双方向制御文字", "zero_width": "ゼロ幅文字", "tag_chars": "タグ文字", "encoding": "文字コード",
    "truncated": "読み取りの打ち切り", "line_truncated": "長い行の打ち切り", "candidates_capped": "候補の打ち切り",
    "link": "リンク（先を読まない）",
    "link_network": "ネットワークや装置の場所を指すリンク（先を読まず、所在を記録しない）",
    "do_not_read": "読まないファイル（実データの置き場の候補）", "special": "特殊なファイル",
    "unreadable": "読めないファイル", "unreadable_dir": "一覧できないフォルダ",
}
TEXT_KINDS = ("code", "template", "config", "lockfile", "doc", "data")
SUPPRESSION_KINDS = ("code", "template", "config")

# ---- 隠し文字（ソースに文字そのものもエスケープも書かず、符号位置の範囲から実行時に組み立てる）
_BIDI_RANGES = ((0x061C, 0x061C), (0x200E, 0x200F), (0x202A, 0x202E), (0x2066, 0x2069))
_ZERO_WIDTH_RANGES = ((0x034F, 0x034F), (0x115F, 0x1160), (0x17B4, 0x17B5), (0x180E, 0x180E), (0x200B, 0x200D),
                      (0x2060, 0x2064), (0x3164, 0x3164), (0xFEFF, 0xFEFF), (0xFFA0, 0xFFA0))
_TAG_RANGES = ((0xE0000, 0xE007F),)


def _char_class(ranges):
    """[...] の中身（re の文字の範囲）。"""
    parts = []
    for low, high in ranges:
        parts.append(re.escape(chr(low)) if low == high else re.escape(chr(low)) + "-" + re.escape(chr(high)))
    return "".join(parts)


_BIDI = _char_class(_BIDI_RANGES)
_ZERO_WIDTH = _char_class(_ZERO_WIDTH_RANGES)
_TAG = _char_class(_TAG_RANGES)
_HIDDEN = re.compile("[" + _BIDI + _ZERO_WIDTH + _TAG + "]")
_BIDI_SET = re.compile("[" + _BIDI + "]")
_TAG_SET = re.compile("[" + _TAG + "]")

# ---- 降りないフォルダ（名前は小文字で比べる）
SKIP_DIRS = {
    ".git": "vcs", ".hg": "vcs", ".svn": "vcs",
    "node_modules": "dependencies", "bower_components": "dependencies", "jspm_packages": "dependencies",
    ".terraform": "dependencies",
    "__pycache__": "cache", ".mypy_cache": "cache", ".pytest_cache": "cache", ".ruff_cache": "cache", ".tox": "cache",
    ".nox": "cache", ".gradle": "cache", ".angular": "cache", ".parcel-cache": "cache", ".turbo": "cache", ".vs": "cache",
    ".next": "build_output", ".nuxt": "build_output", ".svelte-kit": "build_output", "htmlcov": "build_output",
}
# 直下の .local を読まないフォルダ（エージェントの作業のローカルデータ。本プラグインの状態〔names.DATA_ROOT_RELATIVE〕の置き場所の頭と同じ）。
# 成果物（報告書と承諾）の置き場所は、names.OUTPUT_ROOT_RELATIVE の形のフォルダだけを、どの深さでも読まない（入れ子のリポジトリの
# 前の報告書と承諾書の写しを読まないため。.agent の下のほかの場所は診断する）
LOCAL_DATA_PARENTS = (names.DATA_ROOT_RELATIVE[0],)
_NODE_BUILD_DIRS = ("dist", "build", "out", "coverage")
_PYTHON_BUILD_DIRS = ("dist", "build")
_DOTNET_PROJECT = (".csproj", ".vbproj", ".fsproj")

# ---- 名前と拡張子による種類（小文字で比べる）
TEMPLATE_EXTENSIONS = {
    ".cshtml": "cshtml", ".razor": "razor", ".vbhtml": "vbhtml", ".html": "html", ".htm": "html", ".jinja": "jinja",
    ".jinja2": "jinja", ".j2": "jinja", ".ejs": "ejs", ".hbs": "handlebars", ".handlebars": "handlebars",
    ".mustache": "mustache", ".njk": "nunjucks", ".twig": "twig", ".liquid": "liquid", ".erb": "erb",
}
OTHER_CODE_EXTENSIONS = {
    ".php": "php", ".java": "java", ".kt": "kotlin", ".kts": "kotlin", ".go": "go", ".rb": "ruby", ".rs": "rust",
    ".c": "c", ".h": "c", ".cpp": "cpp", ".cc": "cpp", ".cxx": "cpp", ".hpp": "cpp", ".hh": "cpp", ".m": "objc",
    ".mm": "objc", ".swift": "swift", ".scala": "scala", ".vb": "vb", ".fs": "fsharp", ".fsx": "fsharp", ".pl": "perl",
    ".pm": "perl", ".lua": "lua", ".r": "r", ".dart": "dart", ".ex": "elixir", ".exs": "elixir", ".erl": "erlang",
    ".clj": "clojure", ".groovy": "groovy", ".ps1": "powershell", ".psm1": "powershell", ".sh": "shell",
    ".bash": "shell", ".zsh": "shell", ".bat": "batch", ".cmd": "batch", ".svelte": "svelte", ".astro": "astro",
    ".coffee": "coffeescript", ".sol": "solidity",
}
DOC_EXTENSIONS = (".md", ".markdown", ".txt", ".rst", ".adoc")
DATA_EXTENSIONS = (".json", ".jsonc", ".json5", ".yaml", ".yml", ".toml", ".xml", ".csv", ".tsv", ".graphql", ".proto")
BINARY_EXTENSIONS = (
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".webp", ".tif", ".tiff", ".psd", ".heic", ".svgz",
    ".woff", ".woff2", ".ttf", ".otf", ".eot",
    ".zip", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar", ".jar", ".war", ".ear", ".nupkg", ".whl", ".egg",
    ".apk", ".ipa", ".deb", ".rpm", ".msi", ".cab", ".dmg", ".iso",
    ".exe", ".dll", ".so", ".dylib", ".a", ".lib", ".o", ".obj", ".pdb", ".class", ".pyc", ".pyo", ".pyd", ".wasm",
    ".node", ".mp3", ".mp4", ".wav", ".ogg", ".flac", ".avi", ".mov", ".mkv", ".webm",
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".odt", ".ods",
    ".p12", ".pfx", ".jks", ".keystore", ".der", ".lockb",
)
# 設定ファイルの種類（先に当たったもの。glob は seed.glob_match の意味。claude_ide は対象の中の Claude Code・IDE の設定）
CONFIG_RULES = (
    ("claude_ide", (".claude/*", ".claude/*/*", ".claude/*/*/*", ".mcp.json", ".claude-plugin/*", ".claude-plugin/*/*",
                    "claude.md", "claude.local.md", "agents.md", "gemini.md", ".cursorrules", ".windsurfrules",
                    ".clinerules", ".cursor/*", ".cursor/*/*", ".github/copilot-instructions.md", ".vscode/*",
                    ".idea/*", ".idea/*/*")),
    ("ci", (".github/workflows/*.yml", ".github/workflows/*.yaml", "action.yml", "action.yaml", ".gitlab-ci.yml",
            "azure-pipelines*.yml", "azure-pipelines*.yaml", ".circleci/config.yml", "jenkinsfile",
            "bitbucket-pipelines.yml", ".travis.yml", "appveyor.yml", ".drone.yml", "buildspec.yml", "cloudbuild.yaml",
            "cloudbuild.yml", ".github/dependabot.yml", ".github/dependabot.yaml")),
    ("container", ("dockerfile", "dockerfile.*", "*.dockerfile", "containerfile", "docker-compose*.yml",
                   "docker-compose*.yaml", "compose*.yml", "compose*.yaml", ".dockerignore")),
    ("iac", ("*.tf", "*.tfvars", "*.bicep", "*.hcl", "serverless.yml", "serverless.yaml", "template.yaml", "template.yml",
             "*.cfn.yaml", "*.cfn.yml", "*.cfn.json", "pulumi.yaml", "pulumi.*.yaml", "chart.yaml", "values.yaml",
             "values-*.yaml", "kustomization.yaml", "cdk.json")),
    ("web_server", ("nginx.conf", "*.nginx", "httpd.conf", "apache2.conf", ".htaccess", "web.config", "caddyfile",
                    "php.ini", "*.conf")),
    ("app_config", ("appsettings*.json", "*.config", ".env", ".env.*", "*.env", "application*.yml", "application*.yaml",
                    "application*.properties", "*.ini", "*.cnf", "*.properties")),
    ("package_manager", (".npmrc", ".yarnrc", ".yarnrc.yml", "pnpm-workspace.yaml", ".pnpmfile.cjs", "pip.conf",
                         "pip.ini", ".pypirc", "nuget.config", "package.json", "pyproject.toml", "setup.cfg", "pipfile",
                         "*.csproj", "*.vbproj", "*.fsproj", "packages.config", "directory.packages.props",
                         "directory.build.props", "global.json", "bunfig.toml")),
    ("db", ("*.sql",)),
    ("key_material", ("*.pem", "*.key", "*.p12", "*.pfx", "*.jks", "*.keystore", "*.ppk", "id_rsa", "id_rsa.*",
                      "id_dsa", "id_ecdsa", "id_ed25519", "*.asc", "*.gpg")),
)
CONFIG_CATEGORIES = tuple(category for category, _ in CONFIG_RULES)
_CONFIG_MATCHERS = tuple((category, seed_mod.GlobSet(globs)) for category, globs in CONFIG_RULES)
# 対象内の抑止ファイル（ツールの除外・無視の設定。本プラグインの提案のフォルダ〔names.PROPOSAL_DIR〕の acceptance.json は
# 受容・誤検知の提案ファイル）
SUPPRESSION_FILES = (
    (".semgrepignore", "semgrep"), (".bandit", "bandit"), (".gitleaksignore", "gitleaks"), (".gitleaks.toml", "gitleaks"),
    (".trivyignore", "trivy"), (".trivyignore.yaml", "trivy"), (".snyk", "snyk"), (".eslintignore", "eslint"),
    (".secretlintignore", "secretlint"), (".checkov.yml", "checkov"), (".checkov.yaml", "checkov"),
    ("globalsuppressions.cs", "dotnet_analyzers"), ("*.ruleset", "dotnet_analyzers"), (".nsprc", "npm_audit"),
    ("audit-ci.json", "npm_audit"), ("audit-ci.jsonc", "npm_audit"), (".grype.yaml", "grype"),
    ("sonar-project.properties", "sonar"), (names.PROPOSAL_DIR + "/acceptance.json", names.PLUGIN_NAME),
)
_SUPPRESSION_MATCHERS = tuple((seed_mod.GlobSet([glob]), tool) for glob, tool in SUPPRESSION_FILES)
# インラインの抑止記法（行ごとの re.search）
INLINE_SUPPRESSIONS = (
    ("noqa", re.compile(r"#\s*noqa\b", re.IGNORECASE)),
    ("nosec", re.compile(r"(?:#|//)[ \t]*#?nosec\b", re.IGNORECASE)),
    ("nosemgrep", re.compile(r"\bnosemgrep\b")),
    ("nosonar", re.compile(r"\bNOSONAR\b")),
    ("eslint-disable", re.compile(r"\beslint-disable(?:-next-line|-line)?\b")),
    ("ts-ignore", re.compile(r"@ts-(?:ignore|nocheck|expect-error)\b")),
    ("pylint-disable", re.compile(r"#\s*pylint:\s*disable\b")),
    ("pragma-warning-disable", re.compile(r"#\s*pragma\s+warning\s+disable\b")),
    ("suppress-message", re.compile(r"\[\s*(?:assembly\s*:\s*)?SuppressMessage\s*\(")),
    ("gitleaks-allow", re.compile(r"\bgitleaks:allow\b")),
    ("allowlist-secret", re.compile(r"\bpragma:\s*allowlist\s+secret\b")),
    ("checkov-skip", re.compile(r"\bcheckov:skip\s*=")),
    ("tfsec-ignore", re.compile(r"\btfsec:ignore:")),
    ("trivy-ignore", re.compile(r"\btrivy:ignore:")),
    ("kics-ignore", re.compile(r"\bkics-scan\s+ignore")),
)
# どれかに一致する行だけを細かく見るための 1 本の式（どれかに一致 ⇔ 合わせた式に一致）
_INLINE_ANY = re.compile("|".join(("(?i:%s)" if pattern.flags & re.IGNORECASE else "(?:%s)") % pattern.pattern
                                  for _tool, pattern in INLINE_SUPPRESSIONS))
# 上の式のどれかが一致するなら、本文を小文字にしたものにこのどれかが含まれる（速い前の確かめ。試験で式と照らす）
_INLINE_LITERALS = ("noqa", "nosec", "nosemgrep", "nosonar", "eslint-disable", "@ts-", "pylint", "pragma",
                    "suppressmessage", "gitleaks", "allowlist", "checkov", "tfsec", "trivy", "kics")
# lockfile の種類（intel/lockfile.py の classify と同じ規則。試験で一致を確かめる）
LOCKFILE_REQUIREMENTS = "requirements"
LOCKFILE_NPM = "package-lock"
LOCKFILE_PNPM = "pnpm-lock"
LOCKFILE_DEFERRED = "deferred"
DEFERRED_LOCKFILES = (
    "yarn.lock", "poetry.lock", "uv.lock", "pipfile.lock", "pdm.lock", "packages.lock.json", "composer.lock",
    "gemfile.lock", "cargo.lock", "go.sum", "bun.lock", "bun.lockb", "deno.lock", "pubspec.lock", "mix.lock",
    "podfile.lock", "gradle.lockfile", "package.resolved", "conan.lock", "paket.lock",
)
_REQ_FILE_RE = re.compile(r"(?:[a-z0-9_.-]*[._-])?requirements(?:[._-][a-z0-9_.-]*)?\.txt")
_WINDOWS_DEVICE_NAMES = frozenset(
    ["con", "prn", "aux", "nul", "conin$", "conout$"] + ["com%d" % i for i in range(1, 10)]
    + ["lpt%d" % i for i in range(1, 10)])
_SAFE_IO_DETAIL = {"missing": "vanished", "link": "link", "too_large": "file_over_limit", "not_file": "not_file",
                   "outside": "outside", "io": "io", "denied": "denied", "not_dir": "not_dir"}


class InventoryError(BBError):
    """在庫を作れない（対象を一覧できない・資産が読めない）"""

    def __init__(self, message, exit_code=12):
        BBError.__init__(self, message, exit_code=exit_code)


class _LimitStop(Exception):
    def __init__(self, which, path):
        Exception.__init__(self, which)
        self.which = which
        self.path = path


# ---------------------------------------------------------------- 名前の分類


def lockfile_format(relpath):
    """lockfile の種類（requirements・package-lock・pnpm-lock・deferred）。lockfile でなければ None。"""
    parts = relpath.split("/")
    base = parts[-1].lower()
    if base in ("package-lock.json", "npm-shrinkwrap.json"):
        return LOCKFILE_NPM
    if base == "pnpm-lock.yaml":
        return LOCKFILE_PNPM
    if _REQ_FILE_RE.fullmatch(base) or (len(parts) >= 2 and parts[-2].lower() == "requirements"
                                        and base.endswith(".txt")):
        return LOCKFILE_REQUIREMENTS
    if base in DEFERRED_LOCKFILES:
        return LOCKFILE_DEFERRED
    return None


def config_category(relpath, parts=None):
    parts = seed_mod.path_parts(relpath) if parts is None else parts
    for category, matcher in _CONFIG_MATCHERS:
        if matcher.match_parts(parts):
            return category
    return None


def suppression_tool(relpath, parts=None):
    parts = seed_mod.path_parts(relpath) if parts is None else parts
    for matcher, tool in _SUPPRESSION_MATCHERS:
        if matcher.match_parts(parts):
            return tool
    return None


def _extension(lname):
    dot = lname.rfind(".")
    return lname[dot:] if dot > 0 else ""


def classify(relpath, ruleset, parts=None):
    """(kind, language, seed, category)。language は seed の言語か、seed の外の言語・テンプレートの名前か None。"""
    parts = seed_mod.path_parts(relpath) if parts is None else parts
    lname = parts[-1]
    extension = _extension(lname)
    category = config_category(relpath, parts)
    seed_language = ruleset.language_of(relpath, parts)
    if seed_language is not None:
        return "code", seed_language, True, category
    if extension in BINARY_EXTENSIONS:
        # 名前でバイナリと分かるもの（bun.lockb のようなバイナリの lockfile を含む。lockfile の一覧には別に入る）
        return "binary", None, False, category
    if lockfile_format(relpath) is not None:
        return "lockfile", None, False, category
    if extension in TEMPLATE_EXTENSIONS:
        return "template", TEMPLATE_EXTENSIONS[extension], False, category
    if extension in OTHER_CODE_EXTENSIONS:
        return "code", OTHER_CODE_EXTENSIONS[extension], False, category
    if category is not None:
        return "config", None, False, category
    if extension in DOC_EXTENSIONS:
        return "doc", None, False, category
    if extension in DATA_EXTENSIONS:
        return "data", None, False, category
    return "other", None, False, category


def windows_device_name(name):
    if os.name != "nt":
        return False
    return name.split(".", 1)[0].rstrip(" ").lower() in _WINDOWS_DEVICE_NAMES


def _utf8_name(name):
    try:
        name.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


# ---------------------------------------------------------------- do_not_read


class DoNotRead(object):
    """references/evidence/do-not-read.json の照合（名前だけ。中身を開かない。大文字小文字を区別しない）。"""

    def __init__(self, doc):
        if not isinstance(doc, dict) or doc.get("schema") != "bb.do-not-read/1" or not isinstance(doc.get("categories"), list):
            raise InventoryError("読まないファイルの一覧（do-not-read.json）の形が違います", exit_code=1)
        self.categories = []
        for category in doc["categories"]:
            if (not isinstance(category, dict) or not isinstance(category.get("id"), str)
                    or not isinstance(category.get("suffixes", []), list) or not isinstance(category.get("names", []), list)):
                raise InventoryError("読まないファイルの一覧の分類の形が違います", exit_code=1)
            suffixes = tuple(s.lower() for s in category.get("suffixes", []) if isinstance(s, str) and s)
            try:
                names = [re.compile(n, re.IGNORECASE) for n in category.get("names", []) if isinstance(n, str) and n]
            except re.error:
                raise InventoryError("読まないファイルの一覧の名前の正規表現が違います: " + category["id"], exit_code=1)
            self.categories.append((category["id"], suffixes, names))

    def match(self, name):
        lname = name.lower()
        for category_id, suffixes, names in self.categories:
            if suffixes and lname.endswith(suffixes):
                return category_id
            for pattern in names:
                if pattern.fullmatch(name):
                    return category_id
        return None


def default_do_not_read_path():
    return os.path.join(paths.references_root(), "evidence", "do-not-read.json")


def load_do_not_read(path=None):
    target = path or default_do_not_read_path()
    try:
        doc = safe_io.read_json(target, max_bytes=DO_NOT_READ_MAX_BYTES)
    except (jsonio.JsonError, safe_io.SafeIOError):
        raise InventoryError("読まないファイルの一覧を読めません: " + safe_io.to_slash(target), exit_code=1)
    return DoNotRead(doc)


# ---------------------------------------------------------------- 本文の検査


def decode(data):
    """(本文か None, 文字コードか None, 失敗の細目か None)。BOM（UTF-8・UTF-16・UTF-32）→ UTF-8 → cp932 の順に試す。
    BOM が無く NUL を含むものは nul_bytes（バイナリとみなす）。"""
    encoding = None
    if data.startswith(b"\xff\xfe\x00\x00") or data.startswith(b"\x00\x00\xfe\xff"):
        encoding = "utf-32"
    elif data.startswith(b"\xef\xbb\xbf"):
        encoding = "utf-8-sig"
    elif data.startswith(b"\xff\xfe") or data.startswith(b"\xfe\xff"):
        encoding = "utf-16"
    if encoding is not None:
        try:
            return data.decode(encoding), encoding, None
        except UnicodeDecodeError:
            return None, encoding, "decode_failed"
    if b"\x00" in data:
        return None, None, "nul_bytes"
    for candidate in ("utf-8", "cp932"):
        try:
            return data.decode(candidate), candidate, None
        except UnicodeDecodeError:
            continue
    return None, None, "decode_failed"


def line_ending(text):
    crlf = text.count("\r\n")
    lf = text.count("\n") - crlf
    if crlf == 0 and lf == 0:
        return "none"
    if crlf == 0:
        return "lf"
    if lf == 0:
        return "crlf"
    return "mixed"


def line_count(text):
    if not text:
        return 0
    return text.count("\n") + (0 if text.endswith("\n") else 1)


def hidden_characters(text):
    """{kind: {count, lines}}（kind は bidi・zero_width・tag_chars。lines は最初の NOTE_LINES 行の番号）。"""
    found = {}
    line = 1
    last = 0
    for matched in _HIDDEN.finditer(text):
        pos = matched.start()
        line += text.count("\n", last, pos)
        last = pos
        ch = matched.group(0)
        if _BIDI_SET.match(ch):
            kind = "bidi"
        elif _TAG_SET.match(ch):
            kind = "tag_chars"
        else:
            kind = "zero_width"
        entry = found.setdefault(kind, {"count": 0, "lines": []})
        entry["count"] += 1
        if len(entry["lines"]) < NOTE_LINES and (not entry["lines"] or entry["lines"][-1] != line):
            entry["lines"].append(line)
    return found


def inline_suppressions(text):
    """[(tool, count, lines)]（対象内のインラインの抑止記法の棚卸し）。"""
    found = {}
    lowered = text.lower()
    if not any(literal in lowered for literal in _INLINE_LITERALS):
        return []
    for index, line in enumerate(text.split("\n"), 1):
        if len(line) > seed_mod.LINE_MAX_CHARS:
            line = line[:seed_mod.LINE_MAX_CHARS]
        if _INLINE_ANY.search(line) is None:
            continue
        for tool, pattern in INLINE_SUPPRESSIONS:
            if pattern.search(line):
                entry = found.setdefault(tool, [0, []])
                entry[0] += 1
                if len(entry[1]) < SUPPRESSION_LINES:
                    entry[1].append(index)
    return [(tool, found[tool][0], found[tool][1]) for tool in sorted(found)]


def link_destination(abs_path, target_real):
    """リンクの先が対象の中か外か、ネットワークや装置の場所か（os.readlink の文字列だけで決める。先を開かない・たどらない）。
    ネットワークや装置の場所の綴り（core.netspell）は "network" で、在庫に所在を記録しない。Windows でない OS の
    /net は、文字列をリンクのあるフォルダと結んで . と .. を字句どおりに解いた経路でも判定する。"""
    try:
        dest = os.readlink(abs_path)
    except (OSError, ValueError, NotImplementedError, AttributeError):
        return "unknown"
    if netspell.link_target_network(dest, base=os.path.dirname(abs_path)):
        return "network"
    if dest.startswith("\\\\?\\"):
        dest = dest[4:]
    if not os.path.isabs(dest):
        dest = os.path.join(os.path.dirname(abs_path), dest)
    resolved = os.path.normpath(dest)
    return "inside" if safe_io.is_within(os.path.normcase(resolved), os.path.normcase(target_real)) else "outside"


def _is_link(st):
    """シンボリックリンク・junction・reparse point（Windows の FILE_ATTRIBUTE_REPARSE_POINT）"""
    if stat.S_ISLNK(st.st_mode):
        return True
    return bool((getattr(st, "st_file_attributes", 0) or 0) & safe_io.FILE_ATTRIBUTE_REPARSE_POINT)


def _link_kind(st):
    if stat.S_ISLNK(st.st_mode):
        return "symlink"
    tag = getattr(st, "st_reparse_tag", 0) or 0
    if tag == 0xA0000003:
        return "junction"
    return "reparse_point"


# ---------------------------------------------------------------- 走査


class InventoryScan(object):
    """対象の在庫と seed の候補を作る（対象を書き換えない）。run() は (在庫の文書, 候補の並び) を返す。"""

    def __init__(self, target_real, ruleset, do_not_read, limits=None, monotonic=None):
        self.root = target_real
        self.ruleset = ruleset
        self.dnr = do_not_read
        self.limits = dict(DEFAULT_LIMITS)
        self.limits.update(limits or {})
        self.monotonic = monotonic
        self.start = monotonic() if monotonic is not None else None
        self.ticks = 0
        self.files_counted = 0
        self.bytes_read = 0
        self.read_count = 0
        self.scanned = 0
        self.files = []
        self.lockfiles = []
        self.config_files = []
        self.claude_ide = []
        self.suppression_files = []
        self.suppression_inline = []
        self.attention = []
        self.links = []
        self.network_links = 0
        self.skipped = []
        self.specials = []
        self.candidates = []
        self.limit = None

    # ---- 予算

    def _tick(self, rel):
        self.ticks += 1
        if self.monotonic is not None and self.ticks % 64 == 0:
            if self.monotonic() - self.start > self.limits["deadline_s"]:
                raise _LimitStop("deadline_s", rel)

    def _count(self, rel):
        self.files_counted += 1
        if self.files_counted > self.limits["files"]:
            self.files_counted -= 1
            raise _LimitStop("files", rel)

    def _note(self, path, kind, detail=None, count=None, lines=None, entry=None):
        self.attention.append({"path": path, "kind": kind, "detail": detail, "count": count,
                               "lines": list(lines) if lines else []})
        if entry is not None and kind not in entry["notes"]:
            entry["notes"].append(kind)

    # ---- 歩き方

    def _skip_reason(self, parts, abs_path, lname, siblings):
        reason = SKIP_DIRS.get(lname)
        if reason is not None:
            return reason
        if len(parts) >= 2 and parts[-2].lower() in LOCAL_DATA_PARENTS and lname == ".local":
            return "local_data"
        if names.in_output_root(parts):
            return "local_data"
        if lname.endswith(".egg-info"):
            return "build_output"
        if lname in _NODE_BUILD_DIRS and "package.json" in siblings:
            return "build_output"
        if lname in _PYTHON_BUILD_DIRS and ("setup.py" in siblings or "pyproject.toml" in siblings):
            return "build_output"
        if lname in ("bin", "obj") and any(name.endswith(_DOTNET_PROJECT) for name in siblings):
            return "build_output"
        if lname == "vendor" and ("composer.json" in siblings or "go.mod" in siblings):
            return "dependencies"
        try:
            if safe_io.lstat_or_none(os.path.join(abs_path, "pyvenv.cfg")) is not None:
                return "venv"
        except OSError:
            return None
        return None

    def run(self):
        try:
            self._walk()
        except _LimitStop as stop:
            self.limit = {"which": stop.which, "label": LIMIT_LABELS.get(stop.which, stop.which),
                          "value": self.limits[stop.which], "at": stop.path}
        return self._document(), self.candidates

    def _walk(self):
        pending = [()]
        while pending:
            rel_dir = pending.pop()
            abs_dir = os.path.join(self.root, *rel_dir) if rel_dir else self.root
            try:
                names = sorted(os.listdir(abs_dir))
            except OSError:
                if not rel_dir:
                    raise InventoryError("対象を一覧できません: " + safe_io.to_slash(self.root))
                self._note("/".join(rel_dir), "unreadable_dir", "listdir")
                continue
            siblings = frozenset(name.lower() for name in names)
            subdirs = []
            for name in names:
                parts = rel_dir + (name,)
                rel = "/".join(parts)
                abs_path = os.path.join(abs_dir, name)
                self._tick(rel)
                if not _utf8_name(name):
                    # UTF-8 で表せない名前（POSIX の壊れた名前）は記録に書けないので、読まずに注意に出す。
                    # 表せない部分（surrogateescape のサロゲート）は U+FFFD にする（「?」にすると本物の ? と見分けられない）
                    self._count(rel)
                    shown = "".join("�" if 0xD800 <= ord(ch) <= 0xDFFF else ch for ch in name)
                    self._note("/".join(rel_dir + (shown,)),
                               "unreadable", "name_encoding")
                    continue
                try:
                    st = os.lstat(abs_path)
                except FileNotFoundError:
                    continue
                except OSError:
                    self._count(rel)
                    self._note(rel, "unreadable", "lstat")
                    continue
                lname = name.lower()
                if _is_link(st):
                    self._count(rel)
                    dest = link_destination(abs_path, self.root)
                    if dest == "network":
                        # 所在を記録しない（links・注意・packet に出さない）。数だけを注意に出す
                        self.network_links += 1
                        continue
                    self.links.append({"path": rel, "kind": _link_kind(st), "dest": dest})
                    self._note(rel, "link", dest)
                    continue
                if stat.S_ISDIR(st.st_mode):
                    reason = self._skip_reason(parts, abs_path, lname, siblings)
                    if reason is not None:
                        self.skipped.append({"path": rel, "reason": reason})
                    else:
                        subdirs.append(parts)
                    continue
                if lname == ".git":
                    self.skipped.append({"path": rel, "reason": "vcs"})
                    continue
                self._count(rel)
                if not stat.S_ISREG(st.st_mode) or windows_device_name(name):
                    kind = "windows_device_name" if stat.S_ISREG(st.st_mode) else _special_kind(st)
                    self.specials.append({"path": rel, "kind": kind})
                    self._note(rel, "special", kind)
                    continue
                self._file(rel, abs_path, name, st)
            pending.extend(reversed(subdirs))

    # ---- 1 ファイル

    def _file(self, rel, abs_path, name, st):
        parts = seed_mod.path_parts(rel)
        kind, language, seeded, category = classify(rel, self.ruleset, parts)
        entry = {"path": rel, "kind": kind, "language": language, "seed": seeded, "category": category,
                 "bytes": st.st_size, "status": None, "encoding": None, "eol": None, "lines": None, "candidates": 0,
                 "notes": []}
        self.files.append(entry)
        dnr = self.dnr.match(name)
        if dnr is not None:
            # 読まずに「実データの置き場」の候補として注意に出す（lockfile・設定の一覧にも入れない）
            entry["status"] = "not_read"
            entry["do_not_read"] = dnr
            self._note(rel, "do_not_read", dnr, entry=entry)
            return
        fmt = lockfile_format(rel)
        if fmt is not None:
            self.lockfiles.append({"path": rel, "format": fmt})
        if category is not None:
            self.config_files.append({"path": rel, "category": category})
            if category == "claude_ide":
                self.claude_ide.append({"path": rel})
        tool = suppression_tool(rel, parts)
        if tool is not None:
            self.suppression_files.append({"path": rel, "tool": tool})
        if kind == "binary":
            entry["status"] = "not_read"
            return
        if st.st_size > self.limits["file_bytes"]:
            self._too_large(entry, kind)
            return
        if self.bytes_read + st.st_size > self.limits["bytes"]:
            entry["status"] = "limit"
            raise _LimitStop("bytes", rel)
        try:
            data = safe_io.read_bytes(abs_path, base=self.root, max_bytes=self.limits["file_bytes"])
        except safe_io.SafeIOError as exc:
            detail = _SAFE_IO_DETAIL.get(exc.kind, "io")
            if exc.kind == "too_large":
                self._too_large(entry, kind)
            else:
                entry["status"] = "unreadable"
                self._note(rel, "link" if exc.kind == "link" else "unreadable", detail, entry=entry)
            return
        self.read_count += 1
        self.bytes_read += len(data)
        if self.bytes_read > self.limits["bytes"]:
            entry["status"] = "limit"
            raise _LimitStop("bytes", rel)
        text, encoding, failure = decode(data)
        entry["encoding"] = encoding
        if text is None:
            if failure == "nul_bytes" and kind not in TEXT_KINDS:
                entry["status"] = "binary_content"
            else:
                entry["status"] = "encoding_failed"
                self._note(rel, "encoding", failure, entry=entry)
            return
        entry["eol"] = line_ending(text)
        entry["lines"] = line_count(text)
        for hidden_kind, found in sorted(hidden_characters(text).items()):
            self._note(rel, hidden_kind, None, found["count"], found["lines"], entry=entry)
        if kind in SUPPRESSION_KINDS:
            for inline_tool, count, lines in inline_suppressions(text):
                self.suppression_inline.append({"path": rel, "tool": inline_tool, "count": count, "lines": lines})
        self._seed(entry, rel, text, language if seeded else None)
        entry["status"] = "scanned"
        self.scanned += 1

    def _too_large(self, entry, kind):
        if kind == "lockfile":
            entry["status"] = "lockfile_large"
            return
        entry["status"] = "truncated"
        self._note(entry["path"], "truncated", "file_over_limit", entry=entry)

    def _seed(self, entry, rel, text, language):
        result = self.ruleset.scan_text(rel, text, language, line_max=self.limits["line_chars"],
                                        hit_max=self.limits["hits_per_rule"])
        if result["line_truncated"]:
            self._note(rel, "line_truncated", None, len(result["line_truncated"]),
                       result["line_truncated"][:NOTE_LINES], entry=entry)
        for rule_id, total in sorted(result["capped"].items()):
            self._note(rel, "candidates_capped", rule_id, total, None, entry=entry)
        hits = result["hits"]
        if not hits:
            return
        if len(self.candidates) + len(hits) > self.limits["candidates"]:
            entry["status"] = "limit"
            raise _LimitStop("candidates", rel)
        made = self.ruleset.candidates(rel, text, language, hits, len(self.candidates) + 1)
        self.candidates.extend(made)
        entry["candidates"] = len(made)

    # ---- 文書

    def _document(self):
        languages = {}
        seed_external = {}
        for entry in self.files:
            if entry["kind"] == "code" and entry["seed"]:
                languages[entry["language"]] = languages.get(entry["language"], 0) + 1
            elif entry["kind"] in ("code", "template") and entry["language"]:
                seed_external[entry["language"]] = seed_external.get(entry["language"], 0) + 1
        deferred = sum(1 for item in self.lockfiles if item["format"] == LOCKFILE_DEFERRED)
        encoding_failures = sum(1 for entry in self.files
                                if entry["status"] == "encoding_failed" and entry["kind"] in TEXT_KINDS)
        codes = []
        reason_counts = {}
        if seed_external or deferred:
            codes.append("OUT_OF_RELEASE_SCOPE")
            reason_counts["OUT_OF_RELEASE_SCOPE"] = sum(seed_external.values()) + deferred
        if encoding_failures:
            codes.append("UNSUPPORTED_FORMAT")
            reason_counts["UNSUPPORTED_FORMAT"] = encoding_failures
        attention = list(self.attention)
        if self.network_links:
            # ネットワークや装置の場所を指すリンクは所在を残さず、数だけを 1 件の注意にする
            attention.append({"path": None, "kind": "link_network", "detail": "network", "count": self.network_links,
                              "lines": []})
        by_kind = {}
        for note in attention:
            by_kind[note["kind"]] = by_kind.get(note["kind"], 0) + 1
        not_read = sum(1 for entry in self.files if entry["status"] == "not_read")
        return {
            "schema": SCHEMA,
            "complete": self.limit is None,
            "limit": self.limit,
            "limits": dict(self.limits),
            "counts": {
                "files": self.files_counted,
                "read": self.read_count,
                "scanned": self.scanned,
                "bytes_read": self.bytes_read,
                "not_read": not_read + len(self.specials),
                "candidates": len(self.candidates),
                "attention": len(attention),
                "attention_by_kind": dict(sorted(by_kind.items())),
                "links": len(self.links),
                "links_network": self.network_links,
                "skipped_dirs": len(self.skipped),
                "lockfiles": len(self.lockfiles),
                "config_files": len(self.config_files),
                "claude_ide": len(self.claude_ide),
                "suppression_files": len(self.suppression_files),
                "suppression_inline": sum(item["count"] for item in self.suppression_inline),
            },
            "files": self.files,
            "lockfiles": self.lockfiles,
            "config_files": self.config_files,
            "claude_ide": self.claude_ide,
            "suppressions": {"files": self.suppression_files, "inline": self.suppression_inline},
            "attention": attention,
            "links": self.links,
            "skipped": self.skipped,
            "specials": self.specials,
            # 技術スタック（seed の言語と seed の外の言語・テンプレート。ファイルの多い順、同数は名前の順。計画の本文が読む）
            "languages": [name for name, _count in sorted(list(languages.items()) + list(seed_external.items()),
                                                          key=lambda item: (-item[1], item[0]))],
            "language_counts": dict(sorted(languages.items())),
            "out_of_release_scope": {"seed_language": dict(sorted(seed_external.items())), "lockfile_format": deferred},
            "reasons": codes,
            "reason_counts": reason_counts,
            "seed": self.ruleset.summary(),
        }


def _special_kind(st):
    if stat.S_ISFIFO(st.st_mode):
        return "fifo"
    if stat.S_ISSOCK(st.st_mode):
        return "socket"
    if stat.S_ISCHR(st.st_mode) or stat.S_ISBLK(st.st_mode):
        return "device"
    return "other"


# ---------------------------------------------------------------- 作業フォルダのファイル


def own_places(doc):
    """在庫が飛ばした、本プラグインの成果物（報告書と承諾）の置き場所の相対の並び（対象の直下の物と、入れ子のリポジトリの物。昇順）"""
    found = [item.get("path") for item in doc.get("skipped") or [] if isinstance(item, dict)]
    return sorted(path for path in found if isinstance(path, str) and names.in_output_root(path.split("/")))


def inventory_path(deps, run_id):
    return os.path.join(paths.tmp_dir(deps, run_id), INVENTORY_FILE)


def candidates_path(deps, run_id):
    return os.path.join(paths.tmp_dir(deps, run_id), CANDIDATES_FILE)


def entry_for(deps, run_id, state=None):
    """next の命令の ENTRY（B01 の綴り）。診断区間の印の entry を使い、診断区間が無ければスクリプトの場所から求める（診断区間が無いとき
    フックは許可形を照合しない）。"""
    sid = state.get("session_id") if isinstance(state, dict) else None
    if schema.is_session_id(sid):
        win, status = window.read_window(deps, sid)
        if win is not None and status == window.STATUS_OK and win.get("run_id") == run_id:
            return win["entry"]
    _found, win, _status = window.find_window_by_run(deps, run_id)
    if win is not None:
        return win["entry"]
    return safe_io.to_slash(os.path.join(paths.scripts_root(), "entry", "bb.sh"))


def run_argument(argv, words):
    """`<words> --run <R>` の run_id（dispatch が形を確かめた後。直接の呼び出しでも同じ形だけを受ける）。"""
    words = list(words)
    if (not isinstance(argv, (list, tuple)) or len(argv) != len(words) + 2 or list(argv[:len(words)]) != words
            or argv[len(words)] != "--run" or not schema.is_run_id(argv[len(words) + 1])):
        raise BBError("bb.sh の使い方の誤りです（%s --run <run_id>）" % " ".join(words), exit_code=2)
    return argv[len(words) + 1]


def read_inventory(deps, run_id):
    """(在庫の文書, バイト列の SHA-256)。無い・形が違うときは BBError（黙って「在庫なし」にしない）。"""
    path = inventory_path(deps, run_id)
    try:
        data = safe_io.read_bytes(path, base=paths.home_base(deps), max_bytes=MAX_BYTES, missing_ok=True)
        doc = None if data is None else jsonio.loads(data)
    except (jsonio.JsonError, safe_io.SafeIOError):
        raise BBError("在庫（inventory.json）が読めません", exit_code=12)
    if doc is None:
        raise BBError("在庫がありません（inventory scan の後に呼んでください）", exit_code=1)
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA or doc.get("run_id") != run_id:
        raise BBError("在庫の形が違います", exit_code=12)
    return doc, jsonio.sha256_hex(data)


def read_candidates(deps, run_id, inventory_doc):
    """候補の文書（在庫の candidates_sha256 と一致を確かめる。書き換えられた候補を使わない）。"""
    path = candidates_path(deps, run_id)
    try:
        data = safe_io.read_bytes(path, base=paths.home_base(deps), max_bytes=MAX_BYTES, missing_ok=True)
        doc = None if data is None else jsonio.loads(data)
    except (jsonio.JsonError, safe_io.SafeIOError):
        raise BBError("候補（candidates.json）が読めません", exit_code=12)
    if doc is None:
        raise BBError("候補がありません（inventory scan の後に呼んでください）", exit_code=1)
    if (not isinstance(doc, dict) or doc.get("schema") != CANDIDATES_SCHEMA or doc.get("run_id") != run_id
            or not isinstance(doc.get("items"), list)):
        raise BBError("候補の形が違います", exit_code=12)
    if jsonio.sha256_hex(data) != inventory_doc.get("candidates_sha256"):
        raise BBError("候補が在庫の後に書き換えられています（ハッシュが一致しません）", exit_code=12)
    return doc


# ---------------------------------------------------------------- 診断を始める前の確かめ（B15・B16・B17）

GATE_STAGES = ("inventory", "packets")
# 段の名前 → scope_guard.run_permission の段（B15 は計画の前の inventory、B16・B17 は承認の後の work）
_SCOPE_STAGES = {"inventory": "inventory", "packets": "work"}
_GATE_MESSAGES = {
    "inventory": "診断を始める前の確かめ（資産区分・承認記録つきの範囲・顧客の承諾）を満たさないため、在庫を作りません",
    "packets": "実施の承認（または承認記録つきの範囲）と顧客の承諾を確かめられないため、packet を発行しません",
}
_GATE_IMPACT = {
    "inventory": "対象のファイルを読んでいません（在庫と seed の候補を作っていません）",
    "packets": "エージェントに仕事を渡していません（packet を発行していません）",
}
# 確かめの結果の理由コードが一覧に無いときに代わりに使うコード（通さない側に倒す）
_GATE_FALLBACK = {"inventory": "SCOPE_UNCONFIRMED", "packets": "NOT_APPROVED"}
# 事前の記録（B06）にネットワークや装置の場所を指すリンクか git の値が記録されていれば止める（手順の外で
# B06 の後へ進んだときにも止める側に倒す）。その実行の記録（schema・run_id・phase が合い、link_network の
# 欄がある）が無い・読めない・形が違うときも止める。記録の status が ok でない（B06 が検査不能で終えた。
# git の段で止まり作業ツリーのリンクを確かめていない記録を含む）ときも止める。名前・schema・status・コードは
# tree/tree_guard.py の BEFORE_NAME・SCHEMA・STATUS_OK・STATUS_UNVERIFIABLE・LINK_NETWORK_CODE と同じ（inventory は tree を
# import しない。同じことは試験で確かめる）
TREE_BEFORE_FILE = "tree-before.json"
TREE_SCHEMA = "bb.tree/1"
TREE_STATUS_OK = "ok"
TREE_STATUSES = (TREE_STATUS_OK, "unverifiable")
TREE_RECORD_MAX_BYTES = 64 * 1024 * 1024
LINK_NETWORK_CODE = "TARGET_LINK_NETWORK"
_LINK_MESSAGES = {
    "inventory": "開始前の記録が、ネットワークや装置の場所を指すリンクか git の値を記録しているため、在庫を作りません",
    "packets": "開始前の記録が、ネットワークや装置の場所を指すリンクか git の値を記録しているため、packet を発行しません",
}
_RECORD_MESSAGES = {
    "inventory": "この実行の開始前の記録（tree snapshot）が無いか読めないため、リンクと git の値の確かめが済んだか分からず、在庫を作りません",
    "packets": "この実行の開始前の記録（tree snapshot）が無いか読めないため、リンクと git の値の確かめが済んだか分からず、packet を発行しません",
}
# 記録はあるが B06 が検査不能で終えた（status が ok でない）とき
_UNVERIFIED_MESSAGES = {
    "inventory": "この実行の開始前の記録（tree snapshot）が検査不能で終わっているため、リンクと git の値の確かめが済んだか分からず、在庫を作りません",
    "packets": "この実行の開始前の記録（tree snapshot）が検査不能で終わっているため、リンクと git の値の確かめが済んだか分からず、packet を発行しません",
}
_RECORD_UNVERIFIED = "record_unverifiable"
_LINK_IMPACT = {
    "inventory": "対象のファイルを読んでいません（在庫と seed の候補を作っていません。リンクの先を開いていません）",
    "packets": "エージェントに仕事を渡していません（packet を発行していません。リンクの先を開いていません）",
}


def recorded_network(deps, run_id):
    """その実行の事前の記録（作業フォルダの tree-before.json）の link_network の数。
    (数, None) か (None, 理由)。理由は record_missing（無い）・record_unreadable（読めない）・record_invalid（schema・run_id・
    phase・status が合わない・link_network の欄が無い・数が整数でない）・record_unverifiable（status が ok でなく、数が 0。
    数が 1 以上なら status によらず数を返し、関門は network で止める）"""
    path = os.path.join(paths.work_dir(deps, run_id), TREE_BEFORE_FILE)
    try:
        record = safe_io.read_json(path, base=paths.work_dir(deps, run_id), max_bytes=TREE_RECORD_MAX_BYTES, missing_ok=True)
    except (jsonio.JsonError, safe_io.SafeIOError):
        return None, "record_unreadable"
    if record is None:
        return None, "record_missing"
    if (not isinstance(record, dict) or record.get("schema") != TREE_SCHEMA or record.get("run_id") != run_id
            or record.get("phase") != "before" or not isinstance(record.get("status"), str)
            or record["status"] not in TREE_STATUSES):
        return None, "record_invalid"
    network = record.get("link_network")
    count = network.get("count") if isinstance(network, dict) else None
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        return None, "record_invalid"
    if count == 0 and record["status"] != TREE_STATUS_OK:
        return None, _RECORD_UNVERIFIED
    return count, None


def diagnosis_gate(deps, state, run_id, stage):
    """診断を始めてよいか（fail-closed。手順の順をモデルに任せない）。None（始めてよい）か {code, detail, others, basis}。
    判定の正本は scope の scope_guard.run_permission（承認の記録・承認記録つきの範囲・資産区分・顧客の承諾を読む）:
    - inventory（B15。計画の前。計画は在庫から作るので、計画に結び付いた承認はまだ無い）: 対話は ① の資産区分が決まり、顧客は
      この実行の承諾の入力要求（B09）か記録した承諾が開始の条件を満たすこと。非対話は承認記録つきの範囲（scope.confirmed）
    - packets（B16・B17。② の承認の後）: 加えて、対話はこの実行の承認の記録（approval.json）が登録簿と一致し、今の計画の
      plan_hash（か変種の値）を指していること（600 秒の期限と使い捨ては probe の条件なので問わない）
    結果が通らないのに理由コードが一覧に無いときは、段ごとの代わりのコードで止める。例外はそのまま上げる（対象を読まない）。
    先に、その実行の事前の記録（tree-before.json）が無い・読めない・形が違う・status が ok でないか、link_network の数が
    1 以上なら TARGET_LINK_NETWORK で止める（detail は記録の理由か network）"""
    if stage not in GATE_STAGES:
        raise ValueError("段の名前が違う: " + str(stage))
    count, problem = recorded_network(deps, run_id)
    if problem is not None or count > 0:
        return {"code": LINK_NETWORK_CODE, "detail": problem or "network", "others": [], "basis": "tree_before"}
    result = scope_guard.run_permission(deps, state, run_id, _SCOPE_STAGES[stage])
    if isinstance(result, dict) and result.get("ok") is True:
        return None
    result = result if isinstance(result, dict) else {}
    book = reasons.book()
    code = result.get("code")
    if not isinstance(code, str) or not book.is_known(code):
        code = _GATE_FALLBACK[stage]
    others = [item for item in result.get("others") or [] if isinstance(item, str) and book.is_known(item) and item != code]
    detail = result.get("detail") if isinstance(result.get("detail"), str) else None
    basis = result.get("basis") if isinstance(result.get("basis"), str) else None
    return {"code": code, "detail": detail, "others": others, "basis": basis}


def gate_envelope(deps, state, run_id, stage, cmd):
    """確かめに通らなければ封筒を出して終了コードを返す（通れば None）。NOT_APPROVED は ask record の中止と同じく
    終了コード 0（未実施）、実行単位のコード（SCOPE_UNCONFIRMED・ASSET_CLASS_UNKNOWN・CONSENT_* など）は 10。next は session end。"""
    refused = diagnosis_gate(deps, state, run_id, stage)
    if refused is None:
        return None
    book = reasons.book()
    code = refused["code"]
    listed = book.get(code).get("impact")
    if code == LINK_NETWORK_CODE:
        # 一覧の影響の文（診断を始めていない）は B06 の段の文なので、段ごとの文にする。記録が無い・読めないとき、記録が検査不能で
        # 終わっているときは別の文
        impact = _LINK_IMPACT[stage]
        if refused["detail"] == "network":
            message = _LINK_MESSAGES[stage]
        elif refused["detail"] == _RECORD_UNVERIFIED:
            message = _UNVERIFIED_MESSAGES[stage]
        else:
            message = _RECORD_MESSAGES[stage]
    else:
        impact, message = (None if listed else _GATE_IMPACT[stage]), _GATE_MESSAGES[stage]
    stop = book.stop(code, impact=impact, others=refused["others"])
    exit_code = 0 if code == "NOT_APPROVED" else 10
    data = {"gate": {"stage": stage, "code": code, "detail": refused["detail"], "basis": refused.get("basis")},
            "packet": None, "done": False}
    env = output.envelope(cmd, run_id, exit_code, stop=stop, reasons=[code] + refused["others"],
                          display=[message] + reasons.display_lines(stop), data=data,
                          next_=[output.bash_next(entry_for(deps, run_id, state), "session end --run " + run_id)])
    return output.emit(env)


# ---------------------------------------------------------------- B15


def display_lines(doc):
    """利用者に見せる行（件数は在庫の counts と一致させる）。"""
    counts = doc["counts"]
    lines = ["在庫: ファイル %d 件（読んだ %d 件・seed を当てた %d 件・seed の候補 %d 件）"
             % (counts["files"], counts["read"], counts["scanned"], counts["candidates"])]
    if doc["language_counts"]:
        lines.append("seed の言語のファイル: " + "・".join("%s %d" % item for item in sorted(doc["language_counts"].items())))
    if counts["attention"]:
        detail = "・".join("%s %d" % (ATTENTION_LABELS.get(kind, kind), count)
                           for kind, count in sorted(counts["attention_by_kind"].items()))
        lines.append("読めなかった・注意: %d 件（%s）。『異常なし』ではありません" % (counts["attention"], detail))
    if counts.get("links_network"):
        lines.append("ネットワークや装置の場所を指すリンク: %d 件（リンクの文字列だけで判定し、先を読まず、所在を記録していません）"
                     % counts["links_network"])
    seed_external = doc["out_of_release_scope"]["seed_language"]
    if seed_external:
        lines.append("この版で調べるパターンの無い言語・テンプレートのファイル: %d 件（%s）。『異常なし』ではありません"
                     % (sum(seed_external.values()), "・".join("%s %d" % item for item in sorted(seed_external.items()))))
    if doc["out_of_release_scope"]["lockfile_format"]:
        lines.append("この版では未確認の形式の依存の記録: %d ファイル（『該当なし』ではありません）"
                     % doc["out_of_release_scope"]["lockfile_format"])
    if counts["skipped_dirs"]:
        reasons_seen = sorted(set(item["reason"] for item in doc["skipped"]))
        lines.append("生成物・依存などのフォルダとして読まなかったもの: %d か所（%s）" % (counts["skipped_dirs"], "・".join(reasons_seen)))
    if counts["claude_ide"]:
        lines.append("対象の中の Claude Code・IDE の設定: %d ファイル" % counts["claude_ide"])
    if counts["suppression_files"] or counts["suppression_inline"]:
        lines.append("抑止の設定と記法: ファイル %d・記法 %d か所" % (counts["suppression_files"], counts["suppression_inline"]))
    return lines


def _limit_impact(limit, counts):
    return ("%sが上限（%s %s）を超えました。在庫は %d 件で打ち切り、残りは「未完了」です。新しい仕事の発行をやめて止めました。%s"
            % (limit["label"], "{:,}".format(limit["value"]), LIMIT_UNITS.get(limit["which"], ""), counts["files"], NO_REPORT))


def main(argv, deps=None, limits=None):
    """B15。対象の在庫と seed の候補を作業フォルダの tmp/ に書き、封筒を出す。上限を超えたら終了コード 10（LIMIT_EXCEEDED）。
    診断を始める前の確かめ（diagnosis_gate の inventory の段）に通らなければ、対象を読まずに止める。"""
    deps = deps_mod.ensure(deps)
    run_id = run_argument(argv, ("inventory", "scan"))
    state = window.load_state(deps, run_id)
    target = state.get("target_realpath")
    if not target:
        raise BBError("対象が決まっていません（args validate と preflight run の後に呼んでください）", exit_code=1)
    target_real = safe_io.realpath(target)
    if not safe_io.is_dir_nofollow(target_real):
        raise BBError("対象のフォルダがありません: " + safe_io.to_slash(target_real), exit_code=12)
    refused = gate_envelope(deps, state, run_id, "inventory", "inventory scan")
    if refused is not None:
        return refused
    ruleset = seed_mod.RuleSet()
    dnr = load_do_not_read()
    scan = InventoryScan(target_real, ruleset, dnr, limits=limits, monotonic=deps.monotonic)
    doc, candidates = scan.run()
    now = jsonio.iso_utc(deps.now())
    roots = paths.roots(deps, target_realpath=target_real)
    safe_io.ensure_dir(paths.tmp_dir(deps, run_id), roots)
    cand_doc = {"schema": CANDIDATES_SCHEMA, "run_id": run_id, "created_at": now, "items": candidates}
    cand_data = safe_io.write_json(candidates_path(deps, run_id), cand_doc, roots)
    doc.update({
        "run_id": run_id,
        "created_at": now,
        "target": {"realpath": safe_io.to_slash(target_real), "key": state.get("target_key")},
        "candidates_file": safe_io.to_slash(candidates_path(deps, run_id)),
        "candidates_sha256": jsonio.sha256_hex(cand_data),
    })
    inv_data = safe_io.write_json(inventory_path(deps, run_id), doc, roots)
    places = {"schema": names.OWN_PLACES_SCHEMA, "run_id": run_id, "places": own_places(doc)}
    safe_io.write_json(os.path.join(paths.tmp_dir(deps, run_id), names.OWN_PLACES_FILE), places, roots)
    counts = doc["counts"]
    state = window.load_state(deps, run_id)
    state["budgets"]["inventory"] = {"files": counts["files"], "bytes": counts["bytes_read"],
                                     "candidates": counts["candidates"],
                                     "limit": doc["limit"]["which"] if doc["limit"] else None}
    window.save_state(deps, run_id, state)
    estimate = None
    if doc["complete"]:
        from inventory import work  # 遅れて読む（work は inventory を読む）
        estimate = work.estimate(doc, candidates, state)
    data = {
        "inventory_file": safe_io.to_slash(inventory_path(deps, run_id)),
        "inventory_sha256": jsonio.sha256_hex(inv_data),
        "candidates_file": doc["candidates_file"],
        "complete": doc["complete"],
        "limit": doc["limit"],
        "counts": counts,
        "languages": doc["languages"],
        "language_counts": doc["language_counts"],
        "out_of_release_scope": doc["out_of_release_scope"],
        "reason_counts": doc["reason_counts"],
        "estimate": estimate,
    }
    entry = entry_for(deps, run_id, state)
    display = display_lines(doc)
    if doc["limit"] is not None:
        stop = reasons.book().stop("LIMIT_EXCEEDED", impact=_limit_impact(doc["limit"], counts))
        env = output.envelope("inventory scan", run_id, 10, stop=stop, reasons=doc["reasons"],
                              display=reasons.display_lines(stop) + display, data=data,
                              next_=[output.bash_next(entry, "session end --run " + run_id)])
        return output.emit(env)
    env = output.envelope("inventory scan", run_id, 0, reasons=doc["reasons"], display=display, data=data,
                          next_=[output.bash_next(entry, "intel lockfiles --run " + run_id)])
    return output.emit(env)
