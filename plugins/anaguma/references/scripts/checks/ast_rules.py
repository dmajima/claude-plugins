"""references/scripts/ の Python の AST の検査。

検査は 9 つ（試験は 1 本 = 1 検査）。対象のファイルは distribution.code_entries が選ぶ（除外の理由は distribution.py の
「検査の対象」の節の 1 か所。誤検知ベンチの検体はすべての検査から除き、tests は先頭の UTF-8・読み込み先・open の encoding の検査だけに含める）:
- check_network    ネットワークの API の import は probe_net・intel_net・refresh_net だけ。TLS の検証を外さない。
                   probe_net に GET・HEAD 以外のメソッドの文字列が無く、core/netpolicy の METHODS は GET・HEAD だけ（tests は対象外）
- check_environ    環境変数を読むのは core/envpolicy.py だけ。読んでよい名前の定数が決まった集合のまま（tests は対象外）
- check_writes     ファイルを変える呼び出しは core/safe_io.py の中だけ（tests は対象外）
- check_forbidden  eval・exec・compile・pickle・marshal・yaml・ctypes・importlib・os.system・os.exec* などを使わない（tests は対象外）
- check_subprocess subprocess は git_ro・client_version だけ。引数の配列・shell=False・env・timeout の形（tests は対象外）
- check_head       すべての .py の先頭で import sys の後に標準出力・標準エラーを UTF-8 に再構成する（tests を含む）
- check_imports    読み込み先は使ってよい標準ライブラリ（STDLIB_ALLOWED。版によらない一覧）と scripts の実体パスだけ。相対 import・
                   sys.path の変更・依存の向き・入口の外の main（tests を含む）。Windows の低水準の部品（_winapi・msvcrt）を import して
                   よいのは core/safe_io.py だけ（tests は対象外）
- check_encoding   open は encoding を明示（バイナリは b のモード）。subprocess は encoding="utf-8"・errors="replace"（subprocess は tests を除く。
                   tree/git_ro.py だけは、バイト列で受けて明示の UTF-8 で解く形も認める。理由は BYTES_SUBPROCESS_ALLOWED の注記）
- check_cli        CLI の引数の解析器を使わず、時計・乱数・transport・状態ディレクトリを渡す引数の文字列を持たない（tests は対象外）

AST は同じファイルの中身なら 1 回だけ作る。構文の誤りは check_head が報告し、ほかの検査はそのファイルを飛ばす。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import ast
import re

from checks import distribution

SCRIPTS = distribution.SCRIPTS
LOCAL_PACKAGES = ("core", "scope", "probe", "runlog", "intel", "ledger", "inventory", "tree", "preflight", "report",
                  "refresh", "hooks", "checks", "entry")
NETWORK_ALLOWED = ("probe/probe_net.py", "intel/intel_net.py", "refresh/refresh_net.py")
ENVIRON_ALLOWED = ("core/envpolicy.py",)
WRITE_ALLOWED = ("core/safe_io.py",)
# Windows の低水準の部品（ファイルのハンドルと fd を直に作る。書き込みの検査〔check_writes〕はこれらの呼び出しを見ない）と、それを import
# してよい本体のファイル（追記の開き方〔_winapi.CreateFile と msvcrt.open_osfhandle〕だけ）。試験はフォルダのリンク〔_winapi.CreateJunction〕に
# 使うので対象の外
WINDOWS_LOWLEVEL_MODULES = ("_winapi", "msvcrt")
WINDOWS_LOWLEVEL_ALLOWED = ("core/safe_io.py",)
SUBPROCESS_ALLOWED = ("tree/git_ro.py", "preflight/client_version.py")
# 子プロセスの出力をバイト列で受け（テキストのモードの引数を渡さない）、明示の UTF-8 で解く形も認めるファイル。
# テキストのモードは単独の CR と CRLF を LF に変えるので、git config --null --list の鍵（小節）の中の CR で鍵と値の切れ目がずれ、
# 設定の確かめが git の読み方と食い違う（include の鍵とネットワークの値を見逃す）。そのファイルの .decode の呼び出しは、すべて
# 最初の引数（か encoding）が "utf-8" であること
BYTES_SUBPROCESS_ALLOWED = ("tree/git_ro.py",)
TEXT_MODE_KEYWORDS = ("encoding", "errors", "text", "universal_newlines")
ENTRY_FILES = ("entry/cli.py", "hooks/guard.py", "tests/run_all.py")
MAIN_ALLOWED = ("entry/cli.py", "hooks/guard.py")
PLUGIN_ROOT_READER = "hooks/guard.py"

# ネットワークの API（一覧はここ 1 か所）
NETWORK_MODULES = ("socket", "_socket", "ssl", "_ssl", "http", "urllib.request", "urllib.response", "urllib.robotparser",
                   "ftplib", "smtplib", "poplib", "imaplib", "nntplib", "telnetlib", "asyncio", "socketserver", "xmlrpc",
                   "wsgiref", "webbrowser", "requests", "urllib3", "httpx", "aiohttp")
TLS_OFF_ATTRS = ("_create_unverified_context", "CERT_NONE", "_create_default_https_context")
PROBE_FILE = "probe/probe_net.py"
NETPOLICY_FILE = "core/netpolicy.py"
OTHER_METHODS = ("POST", "PUT", "DELETE", "PATCH", "CONNECT", "TRACE", "OPTIONS", "PROPFIND", "PROPPATCH", "MKCOL",
                 "COPY", "MOVE", "LOCK", "UNLOCK", "PURGE")

ENVIRON_ATTRS = ("environ", "environb", "getenv", "getenvb", "putenv", "unsetenv")
# 読んでよい名前（PWD は保存先の決定で呼び出し元の bash の論理パスを読むため、CLAUDE_CODE_REMOTE は B01 がクラウドの
# セッションを SURFACE_UNSUPPORTED で止めるために、CLAUDE_CONFIG_DIR は B01 が残った封印を数えるときに会話の記録の場所を足すために足した）
READ_ALLOWED = ("HOME", "USERPROFILE", "PATH", "SYSTEMROOT", "WINDIR", "CLAUDE_CODE_SESSION_ATTENDED", "CLAUDE_CODE_ENTRYPOINT",
                "PWD", "CLAUDE_CODE_REMOTE", "CLAUDE_CONFIG_DIR")
HOOK_ONLY_ALLOWED = ("CLAUDE_PLUGIN_ROOT",)
ENVPOLICY_FILE = "core/envpolicy.py"

OS_WRITE_CALLS = ("replace", "rename", "renames", "remove", "unlink", "rmdir", "removedirs", "mkdir", "makedirs", "utime",
                  "chmod", "lchmod", "fchmod", "chown", "lchown", "fchown", "truncate", "ftruncate", "symlink", "link",
                  "mkfifo", "mknod", "write", "writev", "pwrite", "open", "fdopen", "sendfile", "copy_file_range")
PATH_WRITE_METHODS = ("write_text", "write_bytes", "touch", "mkdir", "unlink", "rmdir", "rename", "symlink_to",
                      "hardlink_to", "link_to", "chmod", "lchmod")
WRITE_MODULES = ("shutil", "tempfile", "sqlite3", "dbm", "zipfile", "tarfile", "gzip", "bz2", "lzma", "mmap", "fileinput")
SHUTIL_READ_ONLY = ("which", "get_terminal_size", "disk_usage")

FORBIDDEN_BUILTINS = ("eval", "exec", "compile", "__import__", "breakpoint")
FORBIDDEN_MODULES = ("pickle", "cPickle", "_pickle", "marshal", "shelve", "yaml", "ctypes", "_ctypes", "cffi", "importlib",
                     "imp", "pkgutil", "runpy", "code", "codeop", "pty", "pdb", "multiprocessing", "concurrent", "dill",
                     "jsonpickle")
FORBIDDEN_OS = re.compile(r"(system|popen[0-9]?|startfile|fork|forkpty|posix_spawnp?|exec[lv]p?e?|spawn[lv]p?e?)")

SUBPROCESS_CALLS = ("Popen", "run", "call", "check_call", "check_output")
SUBPROCESS_SHELL_CALLS = ("getoutput", "getstatusoutput")

CLI_PARSERS = ("argparse", "optparse", "getopt")
CLI_INJECTION = re.compile(r"--(now|time|clock|today|date|tz|timezone|seed|random|rng|token-hex|transport|resolver|dns|"
                           r"http-fetch|fetch|proxy|home|home-base|state|state-dir|data-dir|work-dir|deps|monotonic|"
                           r"sleep|python|env-file)(=.*)?")

# 依存の向き: 読んでよいローカルのパッケージ
DEPENDENCY_LIMITS = {"core": ("core",), "hooks": ("core", "hooks"), "checks": ("core", "checks")}

# この配布物が使ってよい標準ライブラリ（動いている Python の版によらない明示の一覧）。sys.stdlib_module_names は使わない
# （3.10 からで 3.9 に無く、版ごとに中身が変わる。和を取ると 3.14 で通る import が 3.9 では指摘され、3.9 に無いモジュールも
# 3.14 では通ってしまう）。足すときは 3.9 にもあることを確かめる（3.9 に無いもの〔3.12 からの _sha2〕は、ImportError を受けて
# 代わりを使う形のときだけ）。_winapi と msvcrt は Windows だけにあり、Windows のときだけ import する（本体は core/safe_io.py の
# 追記の開き方〔_winapi.CreateFile と msvcrt.open_osfhandle〕だけで、ほかの本体のファイルは WINDOWS_LOWLEVEL_ALLOWED の規則で指摘する。
# 試験はフォルダのリンク〔_winapi.CreateJunction〕）。ネットワーク・書き込み・
# 禁止のモジュールも入れる（それぞれの検査が別の規則で指摘するので、ここで重ねて指摘しない）
STDLIB_ALLOWED = frozenset((
    "__future__", "_sha2", "_sha256", "_winapi", "abc", "argparse", "ast", "atexit", "base64", "binascii", "bisect",
    "builtins", "bz2", "calendar", "codecs", "collections", "contextlib", "copy", "csv", "dataclasses", "datetime",
    "decimal", "difflib", "email", "enum", "errno", "fnmatch", "fractions", "functools", "gc", "getopt", "glob", "gzip",
    "hashlib", "heapq", "hmac", "html", "http", "io", "ipaddress", "itertools", "json", "keyword", "locale", "logging",
    "lzma", "math", "mimetypes", "msvcrt", "ntpath", "numbers", "operator", "optparse", "os", "pathlib", "platform", "posixpath",
    "pprint", "queue", "random", "re", "secrets", "select", "selectors", "shlex", "shutil", "signal", "socket",
    "socketserver", "ssl", "stat", "string", "struct", "subprocess", "sys", "tempfile", "textwrap", "threading", "time",
    "timeit", "tokenize", "traceback", "types", "typing", "unicodedata", "unittest", "urllib", "uuid", "warnings",
    "weakref", "xml", "zlib",
    "asyncio", "ftplib", "smtplib", "poplib", "imaplib", "nntplib", "telnetlib", "xmlrpc", "wsgiref", "webbrowser",
    "pickle", "marshal", "shelve", "ctypes", "importlib", "imp", "pkgutil", "runpy", "code", "codeop", "pty", "pdb",
    "multiprocessing", "concurrent", "sqlite3", "dbm", "zipfile", "tarfile", "mmap", "fileinput",
))


def stdlib_names():
    """この配布物が使ってよい標準ライブラリのモジュール名（STDLIB_ALLOWED。動いている Python の版によらない）"""
    return STDLIB_ALLOWED


# ---- ソースの読み込み ----

class Source(object):
    __slots__ = ("rel", "script_rel", "text", "tree", "error")

    def __init__(self, rel, text):
        self.rel = rel
        self.script_rel = rel[len(SCRIPTS):]
        self.text = text
        self.tree = None
        self.error = None
        try:
            self.tree = _parse(rel, text)
        except SyntaxError as exc:
            self.error = exc

    @property
    def is_test(self):
        return distribution.is_test(self.rel)


_TREES = {}


def _parse(rel, text):
    key = (rel, text)
    tree = _TREES.get(key)
    if tree is None:
        tree = ast.parse(text, filename=rel)
        _TREES[key] = tree
    return tree


def sources(root=None, tests=True):
    """検査の対象の .py（distribution.code_entries。tests を含めるか選ぶ。検体は常に除く）"""
    return [Source(item.rel, item.text) for item in distribution.code_entries(root, runtime=not tests)]


def _v(source, node, rule, detail):
    return distribution.violation(source.rel, getattr(node, "lineno", 0), rule, detail)


def _dotted(node):
    """Name と Attribute の連なりを "a.b.c" にする（それ以外は None）"""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return None


def _imports(tree):
    """(node, モジュール名, [名前]) の一覧。from の相対は level を名前の前に付けない（level は node に残る）"""
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.append((node, alias.name, None))
        elif isinstance(node, ast.ImportFrom):
            found.append((node, node.module or "", [alias.name for alias in node.names]))
    return found


def _matches(module, names):
    return any(module == name or module.startswith(name + ".") for name in names)


def _str_const(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _keywords(call):
    return dict((keyword.arg, keyword.value) for keyword in call.keywords if keyword.arg is not None)


# ---- 1. ネットワーク ----

def _network_modules(module, names):
    found = []
    if module == "urllib":
        if names is None:
            found.append("urllib")
        else:
            found.extend("urllib." + name for name in names if _matches("urllib." + name, NETWORK_MODULES))
    elif _matches(module, NETWORK_MODULES):
        found.append(module)
    return found


def check_network(root=None):
    root = distribution.pin(root)
    problems = []
    for source in sources(root, tests=False):
        if source.tree is None:
            continue
        allowed = source.script_rel in NETWORK_ALLOWED
        for node, module, names in _imports(source.tree):
            if getattr(node, "level", 0):
                continue
            for name in _network_modules(module, names):
                if not allowed:
                    problems.append(_v(source, node, "ast.network", "ネットワークの API（%s）を import している。使ってよいのは probe_net・intel_net・refresh_net だけ" % name))
        for node in ast.walk(source.tree):
            if isinstance(node, ast.Attribute) and node.attr in TLS_OFF_ATTRS:
                problems.append(_v(source, node, "ast.tls", "TLS の検証を外す記述（%s）" % node.attr))
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Attribute) and target.attr == "check_hostname" and \
                            isinstance(node.value, ast.Constant) and node.value.value is False:
                        problems.append(_v(source, node, "ast.tls", "check_hostname を False にしている"))
            elif isinstance(node, ast.keyword) and node.arg in ("verify", "check_hostname") and \
                    isinstance(node.value, ast.Constant) and node.value.value is False:
                problems.append(_v(source, node.value, "ast.tls", "%s=False で検証を外している" % node.arg))
            if source.script_rel == PROBE_FILE and _str_const(node) in OTHER_METHODS:
                problems.append(_v(source, node, "ast.method", "probe_net に GET・HEAD 以外のメソッドの文字列（%s）がある" % node.value))
        if source.script_rel == NETPOLICY_FILE:
            problems.extend(_netpolicy_methods(source))
    return problems


def _netpolicy_methods(source):
    for node in source.tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "METHODS" for t in node.targets):
            values = []
            if isinstance(node.value, (ast.Tuple, ast.List, ast.Set)):
                values = [_str_const(element) for element in node.value.elts]
            if sorted(values) != ["GET", "HEAD"]:
                return [_v(source, node, "ast.method", "core/netpolicy の METHODS は GET・HEAD だけにする")]
            return []
    return [distribution.violation(source.rel, 0, "ast.method", "core/netpolicy に METHODS の定数が無い")]


# ---- 2. 環境変数 ----

def _tuple_constant(tree, name):
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            if isinstance(node.value, (ast.Tuple, ast.List)):
                return node, [_str_const(element) for element in node.value.elts]
            return node, None
    return None, None


def check_environ(root=None):
    root = distribution.pin(root)
    problems = []
    for source in sources(root, tests=False):
        if source.tree is None:
            continue
        allowed = source.script_rel in ENVIRON_ALLOWED
        for node in ast.walk(source.tree):
            if isinstance(node, ast.Attribute) and node.attr in ENVIRON_ATTRS and not allowed:
                problems.append(_v(source, node, "ast.environ", "環境変数（%s）を読むのは core/envpolicy.py だけ" % node.attr))
            elif isinstance(node, ast.ImportFrom) and node.module in ("os", "posix", "nt") and not allowed:
                for alias in node.names:
                    if alias.name in ENVIRON_ATTRS:
                        problems.append(_v(source, node, "ast.environ", "環境変数（%s）を読むのは core/envpolicy.py だけ" % alias.name))
            elif isinstance(node, ast.Attribute) and node.attr == "get_plugin_root" and source.script_rel != PLUGIN_ROOT_READER:
                problems.append(_v(source, node, "ast.environ", "CLAUDE_PLUGIN_ROOT はフックの ENTRY の照合（hooks/guard.py）だけで読む"))
        if source.script_rel == ENVPOLICY_FILE:
            for name, expected in (("READ_ALLOWED", READ_ALLOWED), ("HOOK_ONLY_ALLOWED", HOOK_ONLY_ALLOWED)):
                node, values = _tuple_constant(source.tree, name)
                if node is None:
                    problems.append(distribution.violation(source.rel, 0, "ast.environ_names", "%s の定数が無い" % name))
                elif values is None or sorted(values) != sorted(expected):
                    problems.append(_v(source, node, "ast.environ_names", "%s は %s だけにする" % (name, "・".join(expected))))
    return problems


# ---- 3. 書き込み ----

def _open_mode(call):
    """open の mode（文字列）。省略は "r"。決められなければ None"""
    keywords = _keywords(call)
    if len(call.args) >= 2:
        return _str_const(call.args[1])
    if "mode" in keywords:
        return _str_const(keywords["mode"])
    return "r"


def _is_open(call):
    name = _dotted(call.func)
    return name in ("open", "io.open", "codecs.open")


def _local_aliases(tree):
    """scripts のパッケージのモジュールに結び付いた名前（registry.touch・safe_io.write_bytes のような自前の API を除くため）"""
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and not node.level and (node.module or "").split(".")[0] in LOCAL_PACKAGES:
            names.update(alias.asname or alias.name for alias in node.names)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in LOCAL_PACKAGES:
                    names.add(alias.asname or alias.name.split(".")[0])
    return names


def check_writes(root=None):
    root = distribution.pin(root)
    problems = []
    for source in sources(root, tests=False):
        if source.tree is None or source.script_rel in WRITE_ALLOWED:
            continue
        local = _local_aliases(source.tree)
        for node, module, names in _imports(source.tree):
            top = module.split(".")[0]
            if top in WRITE_MODULES and not getattr(node, "level", 0):
                if top == "shutil" and names is not None and all(name in SHUTIL_READ_ONLY for name in names):
                    continue
                problems.append(_v(source, node, "ast.write", "ファイルを変えられるモジュール（%s）を使う。書き込みは core/safe_io.py だけ" % module))
        for node in ast.walk(source.tree):
            if not isinstance(node, ast.Call):
                continue
            name = _dotted(node.func)
            if _is_open(node):
                mode = _open_mode(node)
                if mode is None:
                    problems.append(_v(source, node, "ast.write", "open の mode を決められない（書き込みは core/safe_io.py だけ）"))
                elif any(flag in mode for flag in "wax+"):
                    problems.append(_v(source, node, "ast.write", "書き込みの open（mode %s）。書き込みは core/safe_io.py だけ" % mode))
            elif name is not None and name.startswith("os.") and name[3:] in OS_WRITE_CALLS:
                problems.append(_v(source, node, "ast.write", "ファイルを変える呼び出し（%s）。書き込みは core/safe_io.py だけ" % name))
            elif name is not None and name.startswith("shutil.") and name[7:] not in SHUTIL_READ_ONLY:
                problems.append(_v(source, node, "ast.write", "ファイルを変える呼び出し（%s）" % name))
            elif isinstance(node.func, ast.Attribute) and node.func.attr in PATH_WRITE_METHODS and \
                    not (name or "").startswith("os.") and _dotted(node.func.value) not in local:
                problems.append(_v(source, node, "ast.write", "パスのオブジェクトの書き込み（%s）。書き込みは core/safe_io.py だけ" % node.func.attr))
            elif name in ("logging.FileHandler", "logging.handlers.RotatingFileHandler", "logging.handlers.TimedRotatingFileHandler"):
                problems.append(_v(source, node, "ast.write", "ファイルへのログ（%s）" % name))
            elif name == "logging.basicConfig" and "filename" in _keywords(node):
                problems.append(_v(source, node, "ast.write", "ファイルへのログ（logging.basicConfig の filename）"))
    return problems


# ---- 4. 使わない呼び出し ----

def check_forbidden(root=None):
    root = distribution.pin(root)
    problems = []
    for source in sources(root, tests=False):
        if source.tree is None:
            continue
        for node, module, _names in _imports(source.tree):
            if getattr(node, "level", 0):
                continue
            if module.split(".")[0] in FORBIDDEN_MODULES:
                problems.append(_v(source, node, "ast.forbidden", "使わないモジュール（%s）を import している" % module))
        for node in ast.walk(source.tree):
            if isinstance(node, ast.Call):
                name = _dotted(node.func) or ""
                if name.startswith("os.") and FORBIDDEN_OS.fullmatch(name[3:]):
                    problems.append(_v(source, node, "ast.forbidden", "シェルやプロセスを起こす呼び出し（%s）" % name))
            elif isinstance(node, ast.Name) and node.id in FORBIDDEN_BUILTINS and isinstance(node.ctx, ast.Load):
                # 呼び出しと、別名に入れて後で呼ぶ形の両方を見る（re.compile のような属性は名前ではないので当たらない）
                problems.append(_v(source, node, "ast.forbidden", "使わない組み込み（%s）" % node.id))
            elif isinstance(node, ast.keyword) and node.arg == "shell" and not \
                    (isinstance(node.value, ast.Constant) and node.value.value is False):
                problems.append(_v(source, node.value, "ast.forbidden", "shell=False 以外の shell の指定"))
    return _dedupe(problems)


def _dedupe(problems):
    seen = set()
    result = []
    for item in problems:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


# ---- 5. subprocess ----

def _is_string_command(node):
    if isinstance(node, (ast.JoinedStr,)) or _str_const(node) is not None:
        return True
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mod)):
        return _is_string_command(node.left) or _is_string_command(node.right)
    return False


def check_subprocess(root=None):
    root = distribution.pin(root)
    problems = []
    for source in sources(root, tests=False):
        if source.tree is None:
            continue
        allowed = source.script_rel in SUBPROCESS_ALLOWED
        uses = False
        timed = False
        popen = []
        for node, module, names in _imports(source.tree):
            if getattr(node, "level", 0):
                continue
            if module.split(".")[0] == "subprocess":
                uses = True
                if not allowed:
                    problems.append(_v(source, node, "ast.subprocess", "subprocess を import するのは tree/git_ro.py と preflight/client_version.py だけ"))
                if names is not None:
                    problems.append(_v(source, node, "ast.subprocess", "subprocess の名前を直接 import しない（subprocess.Popen の形で呼ぶ）"))
        for node in ast.walk(source.tree):
            if not isinstance(node, ast.Call):
                continue
            name = _dotted(node.func) or ""
            keywords = _keywords(node)
            if isinstance(node.func, ast.Attribute) and node.func.attr in ("wait", "communicate") and "timeout" in keywords:
                timed = True
            if not name.startswith("subprocess."):
                continue
            func = name[len("subprocess."):]
            if func in SUBPROCESS_SHELL_CALLS:
                problems.append(_v(source, node, "ast.subprocess", "シェルを通す呼び出し（%s）" % name))
                continue
            if func not in SUBPROCESS_CALLS:
                continue
            if node.args and _is_string_command(node.args[0]):
                problems.append(_v(source, node, "ast.subprocess", "命令を文字列で渡している（引数の配列にする）"))
            if not node.args and "args" not in keywords:
                problems.append(_v(source, node, "ast.subprocess", "命令の引数の配列が無い"))
            shell = keywords.get("shell")
            if not (isinstance(shell, ast.Constant) and shell.value is False):
                problems.append(_v(source, node, "ast.subprocess", "shell=False を明示する"))
            if "env" not in keywords:
                problems.append(_v(source, node, "ast.subprocess", "env（envpolicy の最小の環境）を渡す"))
            if func == "Popen":
                popen.append(node)
            elif "timeout" not in keywords:
                problems.append(_v(source, node, "ast.subprocess", "timeout を渡す"))
        if uses and popen and not timed:
            for node in popen:
                problems.append(_v(source, node, "ast.subprocess", "Popen の待ち（wait か communicate）に timeout が無い"))
    return problems


# ---- 6. 先頭の UTF-8 の再構成 ----

def _is_reconfigure(statement, stream):
    if not isinstance(statement, ast.Expr) or not isinstance(statement.value, ast.Call):
        return False
    call = statement.value
    if _dotted(call.func) != "sys.%s.reconfigure" % stream or call.args:
        return False
    keywords = _keywords(call)
    return len(call.keywords) == 1 and _str_const(keywords.get("encoding")) == "utf-8"


def _is_guarded_reconfigure(statement, stream):
    if not isinstance(statement, ast.If) or statement.orelse or len(statement.body) != 1:
        return False
    test = statement.test
    if not (isinstance(test, ast.Call) and isinstance(test.func, ast.Name) and test.func.id == "hasattr" and len(test.args) == 2):
        return False
    if _dotted(test.args[0]) != "sys." + stream or _str_const(test.args[1]) != "reconfigure":
        return False
    return _is_reconfigure(statement.body[0], stream)


def head_problem(tree):
    """先頭の形の違反の内容（合っていれば None）"""
    body = list(tree.body)
    if body and isinstance(body[0], ast.Expr) and _str_const(body[0].value) is not None:
        body = body[1:]
    while body and isinstance(body[0], ast.ImportFrom) and body[0].module == "__future__":
        body = body[1:]
    if not body or not (isinstance(body[0], ast.Import) and len(body[0].names) == 1 and
                        body[0].names[0].name == "sys" and body[0].names[0].asname is None):
        return "最初の文（文書の文字列の後）が import sys でない"
    for index, stream in ((1, "stdout"), (2, "stderr")):
        statement = body[index] if len(body) > index else None
        if statement is None or not (_is_reconfigure(statement, stream) or _is_guarded_reconfigure(statement, stream)):
            return "import sys の直後に sys.%s.reconfigure(encoding=\"utf-8\") が無い（stdout・stderr の順）" % stream
    return None


def check_head(root=None):
    root = distribution.pin(root)
    problems = []
    for source in sources(root, tests=True):
        if source.tree is None:
            line = getattr(source.error, "lineno", 0) or 0
            problems.append(distribution.violation(source.rel, line, "ast.syntax", "構文の誤り（AST を作れない）"))
            continue
        detail = head_problem(source.tree)
        if detail is not None:
            problems.append(distribution.violation(source.rel, 1, "ast.head", detail))
    return problems


# ---- 7. 読み込み先 ----

def _test_local_names(root):
    """tests/ の直下のモジュール名と、__init__.py を持つフォルダの名前（試験の部品）"""
    names = set()
    prefix = SCRIPTS + "tests/"
    for item in distribution.snapshot(root):
        rest = item.rel[len(prefix):] if item.rel.startswith(prefix) else None
        if rest is None:
            continue
        parts = rest.split("/")
        if len(parts) == 1 and parts[0].endswith(".py"):
            names.add(parts[0][: -len(".py")])
        elif len(parts) == 2 and parts[1] == "__init__.py":
            names.add(parts[0])
    return names


def _is_sys_path(node):
    return _dotted(node) == "sys.path"


def _sys_path_changes(tree):
    """sys.path を変える文 [(node, 形, 入れる要素)]。形は prepend（sys.path[:0] = [...]）・filter（sys.path[:] = ...）・
    add（insert・append。試験の部品のフォルダを足す形）・other"""
    found = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Assign, ast.AugAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if _is_sys_path(target):
                    found.append((node, "other", []))
                elif isinstance(target, ast.Subscript) and _is_sys_path(target.value):
                    slice_node = target.slice
                    if isinstance(node, ast.Assign) and isinstance(slice_node, ast.Slice) and slice_node.lower is None \
                            and slice_node.step is None:
                        upper = slice_node.upper
                        elements = list(node.value.elts) if isinstance(node.value, (ast.List, ast.Tuple)) else []
                        if isinstance(upper, ast.Constant) and upper.value == 0:
                            found.append((node, "prepend", elements))
                            continue
                        if upper is None:
                            found.append((node, "filter", []))
                            continue
                    found.append((node, "other", []))
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and _is_sys_path(node.func.value):
            if node.func.attr == "append" and len(node.args) == 1:
                found.append((node, "add", list(node.args)))
            elif node.func.attr == "insert" and len(node.args) == 2:
                found.append((node, "add", [node.args[1]]))
            elif node.func.attr in ("insert", "append", "extend", "remove", "pop", "clear", "__setitem__"):
                found.append((node, "other", []))
    return found


def _unsafe_path_element(node):
    """読み込み先に入れてはならない要素（"" ・ "." ・ os.getcwd()）"""
    value = _str_const(node)
    if value is not None and value in ("", "."):
        return True
    return isinstance(node, ast.Call) and _dotted(node.func) in ("os.getcwd", "os.getcwdb")


def _main_guard(tree):
    for node in tree.body:
        if isinstance(node, ast.If) and isinstance(node.test, ast.Compare) and \
                any(_str_const(comparator) == "__main__" for comparator in node.test.comparators):
            return node
    return None


def _first_local_import(tree):
    for node in tree.body:
        if isinstance(node, ast.Import) and any(alias.name.split(".")[0] in LOCAL_PACKAGES for alias in node.names):
            return node
        if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] in LOCAL_PACKAGES:
            return node
    return None


def _package_of(script_rel):
    return script_rel.split("/")[0]


def check_imports(root=None):
    root = distribution.pin(root)
    problems = []
    stdlib = stdlib_names()
    test_names = _test_local_names(root)
    graph = {}
    for source in sources(root, tests=True):
        if source.tree is None:
            continue
        local = set(LOCAL_PACKAGES) | (test_names if source.is_test else set())
        package = _package_of(source.script_rel)
        for node, module, _names in _imports(source.tree):
            if getattr(node, "level", 0):
                problems.append(_v(source, node, "ast.import", "相対の import は使わない（scripts の実体パスからの絶対の import にする）"))
                continue
            top = module.split(".")[0]
            if top not in stdlib and top not in local:
                problems.append(_v(source, node, "ast.import", "使ってよい標準ライブラリ（STDLIB_ALLOWED）でも scripts のパッケージでもない"
                                                               "モジュール（%s）。標準ライブラリなら 3.9 にもあることを確かめて一覧に足す" % module))
                continue
            if not source.is_test and top in WINDOWS_LOWLEVEL_MODULES and source.script_rel not in WINDOWS_LOWLEVEL_ALLOWED:
                problems.append(_v(source, node, "ast.import", "Windows の低水準の部品（%s）を import してよいのは core/safe_io.py だけ"
                                                               "（ファイルのハンドルを直に作る呼び出しは、書き込みの検査が見ない）" % top))
                continue
            if not source.is_test and top in LOCAL_PACKAGES and top != package:
                graph.setdefault(package, {}).setdefault(top, node.lineno)
                limits = DEPENDENCY_LIMITS.get(package)
                if limits is not None and top not in limits:
                    problems.append(_v(source, node, "ast.dependency", "%s は %s を import しない（依存の向き）" % (package, top)))
                if source.script_rel == "hooks/guard.py" and top != "core":
                    problems.append(_v(source, node, "ast.dependency", "hooks/guard.py は core だけを使う"))
        changes = _sys_path_changes(source.tree)
        is_entry = source.script_rel in ENTRY_FILES
        for node, form, elements in changes:
            if not source.is_test and not is_entry:
                problems.append(_v(source, node, "ast.sys_path", "sys.path を変えてよいのは入口（cli.py・guard.py・run_all.py）と試験だけ"))
            elif form == "other" or (form == "add" and not source.is_test):
                problems.append(_v(source, node, "ast.sys_path", "sys.path は sys.path[:0] = [...]（と sys.path[:] の絞り込み、試験では部品のフォルダの追加）の形でだけ変える"))
            elif any(_unsafe_path_element(element) for element in elements):
                problems.append(_v(source, node, "ast.sys_path", "cwd を読み込み先に入れている"))
        if is_entry:
            first = _first_local_import(source.tree)
            prepends = [node for node, form, _elements in changes if form == "prepend" and node in source.tree.body]
            if not prepends:
                problems.append(distribution.violation(source.rel, 0, "ast.sys_path", "入口で sys.path[:0] = [<scripts の実体パス>] が無い"))
            elif first is not None and prepends[0].lineno > first.lineno:
                problems.append(_v(source, first, "ast.sys_path", "読み込み先を固定する前に scripts のパッケージを import している"))
        guard = _main_guard(source.tree)
        if guard is not None and not source.is_test and source.script_rel not in MAIN_ALLOWED:
            problems.append(_v(source, guard, "ast.main", "単独で起動する入口（__main__）は entry/cli.py・hooks/guard.py・tests/run_all.py だけ"))
    problems.extend(_cycles(graph))
    return problems


def _cycles(graph):
    """パッケージの間の循環。循環ごとに 1 件"""
    problems = []
    reported = set()
    for start in sorted(graph):
        stack = [(start, [start])]
        while stack:
            current, path = stack.pop()
            for nxt in sorted(graph.get(current, {})):
                if nxt == start:
                    cycle = path + [start]
                    key = frozenset(cycle)
                    if key not in reported:
                        reported.add(key)
                        problems.append(distribution.violation(SCRIPTS + start, 0, "ast.cycle", "パッケージの循環: %s" % " → ".join(cycle)))
                elif nxt not in path and len(path) < len(graph) + 1:
                    stack.append((nxt, path + [nxt]))
    return problems


# ---- 8. encoding ----

def _bytes_mode(call):
    """子プロセスの出力をバイト列で受ける呼び出しか（テキストのモードの引数〔TEXT_MODE_KEYWORDS〕を渡さない。位置の引数は命令の
    配列だけで、**kwargs も渡さない）"""
    if len(call.args) > 1 or any(keyword.arg is None for keyword in call.keywords):
        return False
    return not any(keyword.arg in TEXT_MODE_KEYWORDS for keyword in call.keywords)


def _utf8_decodes(tree):
    """ファイルの .decode の呼び出しが 1 つ以上あり、すべて明示の UTF-8（最初の引数か encoding が "utf-8"）か"""
    found = False
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "decode":
            encoding = node.args[0] if node.args else _keywords(node).get("encoding")
            if _str_const(encoding) != "utf-8":
                return False
            found = True
    return found


def check_encoding(root=None):
    root = distribution.pin(root)
    problems = []
    for source in sources(root, tests=True):
        if source.tree is None:
            continue
        for node in ast.walk(source.tree):
            if not isinstance(node, ast.Call):
                continue
            keywords = _keywords(node)
            if _is_open(node):
                mode = _open_mode(node)
                encoding = keywords.get("encoding")
                if mode is None:
                    problems.append(_v(source, node, "ast.encoding", "open の mode を文字列で書く（encoding の要否を決められない）"))
                elif "b" in mode:
                    if encoding is not None:
                        problems.append(_v(source, node, "ast.encoding", "バイナリの open に encoding を渡している"))
                elif encoding is None or (isinstance(encoding, ast.Constant) and encoding.value is None):
                    problems.append(_v(source, node, "ast.encoding", "open に encoding を明示する（テキストのモード %s）" % mode))
                continue
            name = _dotted(node.func) or ""
            if source.is_test or not name.startswith("subprocess.") or name[len("subprocess."):] not in SUBPROCESS_CALLS:
                continue
            if _str_const(keywords.get("encoding")) == "utf-8" and _str_const(keywords.get("errors")) == "replace":
                continue
            if source.script_rel in BYTES_SUBPROCESS_ALLOWED and _bytes_mode(node) and _utf8_decodes(source.tree):
                continue
            problems.append(_v(source, node, "ast.encoding", "subprocess に encoding=\"utf-8\"・errors=\"replace\" を渡す"
                                                             "（tree/git_ro.py だけは、バイト列で受けて明示の UTF-8 で解く形も認める）"))
    return problems


# ---- 9. CLI の注入口 ----

def check_cli(root=None):
    root = distribution.pin(root)
    problems = []
    for source in sources(root, tests=False):
        if source.tree is None:
            continue
        for node, module, _names in _imports(source.tree):
            if module.split(".")[0] in CLI_PARSERS and not getattr(node, "level", 0):
                problems.append(_v(source, node, "ast.cli", "引数の解析器（%s）を使わない。引数は dispatch の許可形だけで受ける" % module))
        for node in ast.walk(source.tree):
            value = _str_const(node)
            if value is not None and CLI_INJECTION.fullmatch(value):
                problems.append(_v(source, node, "ast.cli", "時計・乱数・transport・状態ディレクトリを渡す引数の文字列（%s）。注入口は core/deps.py の Deps だけ" % value))
    return problems
