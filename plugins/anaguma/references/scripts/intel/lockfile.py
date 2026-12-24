"""lockfile の 3 形式の解析（B18 `intel lockfiles`）。ネットワークを使わない。

- requirements.txt: `name==version` の行（--hash の有無とも）だけを照会の対象にする。範囲の指定・-e・URL・VCS・path は
  照会せず「未照会」に数える。-r・-c が対象の中のファイルを指すときはそのファイルも読み、対象の外を指すときは「未照会」
- package-lock.json（同じ形の npm-shrinkwrap.json）: lockfileVersion 2・3 の packages の鍵。lockfileVersion 1 ほかは UNSUPPORTED_FORMAT
- pnpm-lock.yaml: packages の鍵（`/name@version` と `name@version`）を行で読む。読めない項目は UNSUPPORTED_FORMAT として数え、
  lockfileVersion が分からないファイルは全体を UNSUPPORTED_FORMAT にする
- 4 形式目以降（yarn.lock・poetry.lock など）は OUT_OF_RELEASE_SCOPE（細目 lockfile_format）の「未確認」とし、黙って飛ばさない

非公開・社内レジストリ・file・git・path・workspace の依存は送る一覧に入れない。取得元の URL は記録にも残さない
（認証情報を含み得る）。ファイルは呼び手が渡す read_file だけで読む（本番は core.safe_io のリンク非追従の読み取り）。
"""
import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import hashlib
import json
import os
import posixpath
import re
import shlex

from core import BBError, jsonio, knowledge, output, paths, safe_io, schema, window
from core import deps as deps_mod
from intel import intel_parse

FORMAT_REQUIREMENTS = "requirements"
FORMAT_NPM = "package-lock"
FORMAT_PNPM = "pnpm-lock"
FORMAT_DEFERRED = "deferred"

# 1 ファイルの上限（本モジュールで決定。超えたら UNSUPPORTED_FORMAT の too_large）
LOCKFILE_MAX_BYTES = 64 * 1024 * 1024
REQUIREMENTS_MAX_DEPTH = 8
LINE_MAX_CHARS = 8192
MAX_LOCATIONS = 5

# 0.1.x で扱う形式（見つけたら OUT_OF_RELEASE_SCOPE の細目 lockfile_format）
DEFERRED_LOCKFILES = {
    "yarn.lock": "yarn", "poetry.lock": "poetry", "uv.lock": "uv", "pipfile.lock": "pipenv", "pdm.lock": "pdm",
    "packages.lock.json": "nuget", "composer.lock": "composer", "gemfile.lock": "bundler", "cargo.lock": "cargo",
    "go.sum": "go", "bun.lock": "bun", "bun.lockb": "bun", "deno.lock": "deno", "pubspec.lock": "pub",
    "mix.lock": "mix", "podfile.lock": "cocoapods", "gradle.lockfile": "gradle", "package.resolved": "swiftpm",
    "conan.lock": "conan", "paket.lock": "paket",
}

# 送らない依存の理由（英小文字の符号）。名前を汚染（ほかの記録でも送らない）する理由も決める
EXCLUDE_REASONS = (
    "range", "editable", "vcs", "url", "path", "workspace", "bundled", "registry_unknown",
    "private_registry", "private_name", "outside_target", "absolute_path", "include_url",
)
_TAINT_REASONS = frozenset(["editable", "vcs", "url", "path", "workspace", "private_registry"])

_NPM_PUBLIC_HOSTS = frozenset(["registry.npmjs.org", "registry.yarnpkg.com"])
_VCS_HOSTS = frozenset(["codeload.github.com", "github.com", "gitlab.com", "bitbucket.org"])
_PUBLIC_PYPI_INDEX_HOSTS = frozenset(["pypi.org", "pypi.python.org", "download.pytorch.org"])

_REQ_FILE_RE = re.compile(r"(?:[a-z0-9_.-]*[._-])?requirements(?:[._-][a-z0-9_.-]*)?\.txt")
_URL_RE = re.compile(r"(?P<scheme>[A-Za-z][A-Za-z0-9+.-]*)://(?P<authority>[^/?#]*)(?P<rest>.*)")
_SCHEME_RE = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://")
_HOST_RE = re.compile(r"[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?")
_VCS_PREFIXES = ("git+", "hg+", "svn+", "bzr+", "git://")
_COMMENT_RE = re.compile(r"(^|\s+)#.*$")
_REQ_OPTION_START = re.compile(r"\s--?[A-Za-z]")
_REQ_HEAD_RE = re.compile(r"(?P<name>[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?)\s*(?P<extras>\[[^\]]*\])?")
_SPEC_CLAUSE_RE = re.compile(r"(?:===|==|!=|~=|<=|>=|<|>)\s*[0-9A-Za-z*][0-9A-Za-z._+!*-]*")
_PIN_RE = re.compile(r"==\s*([0-9A-Za-z][0-9A-Za-z._+!-]*)")
_EGG_RE = re.compile(r"[#&]egg=([A-Za-z0-9][A-Za-z0-9._-]*)")
_SEMVER_RE = re.compile(r"v?[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?")
_PNPM_TOP_RE = re.compile(r"(?P<key>[A-Za-z_][A-Za-z0-9_]*)\s*:(?:\s+(?P<rest>.*?))?\s*")
# YAML の注釈は空白の後の # だけ。鍵の中の #（例 git+https://...#sha）は鍵の一部として読む
_PNPM_PLAIN_KEY_RE = re.compile(r"(?P<key>[^\s'\"#](?:[^#]|(?<=\S)#)*?):(?=\s|$)(?P<rest>.*)")
_PNPM_TARBALL_RE = re.compile(r"tarball:\s*['\"]?(?P<url>[^\s,}'\"]+)")
_SHORT_OPTIONS = {"-r": "r", "-c": "c", "-e": "e", "-i": "i", "-f": "f"}
_LONG_OPTIONS = {
    "--requirement": "r", "--constraint": "c", "--editable": "e", "--index-url": "i",
    "--extra-index-url": "x", "--find-links": "f", "--no-index": "n",
}


class ReadFailure(Exception):
    """read_file が読めなかったこと（not_found・link・too_large・permission・not_file など）。"""

    def __init__(self, detail):
        super().__init__(detail)
        self.detail = detail


class FormatError(Exception):
    """ファイル全体が読めない形（UNSUPPORTED_FORMAT）。"""

    def __init__(self, detail):
        super().__init__(detail)
        self.detail = detail


# ---------------------------------------------------------------- 名前と文字


def classify(relpath):
    """lockfile の種類を名前で決める。戻り値 (種類, 形式の名前)。lockfile でなければ (None, None)。"""
    parts = relpath.split("/")
    base = parts[-1].lower()
    if base in ("package-lock.json", "npm-shrinkwrap.json"):
        return FORMAT_NPM, base
    if base == "pnpm-lock.yaml":
        return FORMAT_PNPM, base
    if _REQ_FILE_RE.fullmatch(base) or (len(parts) >= 2 and parts[-2].lower() == "requirements"
                                         and base.endswith(".txt")):
        return FORMAT_REQUIREMENTS, base
    if base in DEFERRED_LOCKFILES:
        return FORMAT_DEFERRED, DEFERRED_LOCKFILES[base]
    return None, None


def normalize_relpath(path):
    """対象の根からの相対パス（区切りは /）。絶対パス・根の外・空は None。"""
    if not isinstance(path, str) or path == "" or "\x00" in path:
        return None
    value = path.replace("\\", "/")
    if value.startswith("/") or re.match(r"[A-Za-z]:", value):
        return None
    value = posixpath.normpath(value)
    if value in (".", "..") or value.startswith("../"):
        return None
    return value


def decode_text(data):
    """BOM を見て UTF-8・UTF-16 を読む。BOM が無ければ UTF-8、だめなら CP932。NUL を含めばバイナリとして読まない。"""
    try:
        if data.startswith(b"\xef\xbb\xbf"):
            text = data[3:].decode("utf-8")
        elif data.startswith(b"\xff\xfe") or data.startswith(b"\xfe\xff"):
            text = data.decode("utf-16")
        else:
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:
                text = data.decode("cp932")
    except UnicodeDecodeError:
        raise FormatError("encoding")
    if "\x00" in text:
        raise FormatError("binary")
    return text


def _split_lines(text):
    return re.split(r"\r\n|\r|\n", text)


def _url_host(url):
    """URL の (スキーム, ホスト)。userinfo があればホストを None にする（扱わない）。"""
    m = _URL_RE.fullmatch(url)
    if m is None:
        return None, None
    authority = m.group("authority")
    if "@" in authority:
        return m.group("scheme").lower(), None
    host = authority.rsplit(":", 1)[0] if authority.count(":") == 1 else authority
    host = host.lower().rstrip(".")
    if _HOST_RE.fullmatch(host) is None:
        return m.group("scheme").lower(), None
    return m.group("scheme").lower(), host


def _url_path(url):
    m = _URL_RE.fullmatch(url)
    return "" if m is None else m.group("rest")


# ---------------------------------------------------------------- requirements.txt


def _req_logical_lines(text):
    """pip と同じ前処理: 末尾の \\ で次の行とつなぎ（注釈を含む行はつながない）、注釈を除く。(開始の行番号, 文) の列。"""
    joined = []
    buffer = []
    start = 0
    for number, line in enumerate(_split_lines(text), 1):
        if not line.endswith("\\") or _COMMENT_RE.search(line):
            if _COMMENT_RE.search(line):
                line = " " + line
            if buffer:
                buffer.append(line)
                joined.append((start, "".join(buffer)))
                buffer = []
            else:
                joined.append((number, line))
        else:
            if not buffer:
                start = number
            buffer.append(line.strip("\\"))
    if buffer:
        joined.append((start, "".join(buffer)))
    return [(number, _COMMENT_RE.sub("", line).strip()) for number, line in joined]


def _split_option(line):
    """`-r x`・`--requirement=x` の形を (種類, 値) にする。値の無い指定は空文字。知らない指定は ("other", 値)。"""
    if line.startswith("--"):
        m = re.match(r"(--[A-Za-z][A-Za-z0-9-]*)(?:\s*=\s*|\s+|$)(.*)", line)
        if m is None:
            return "other", ""
        return _LONG_OPTIONS.get(m.group(1), "other"), m.group(2).strip()
    name = line[:2]
    rest = line[2:]
    if rest.startswith("="):
        rest = rest[1:]
    return _SHORT_OPTIONS.get(name, "other"), rest.strip()


def _first_token(value):
    try:
        tokens = shlex.split(value, posix=True)
    except ValueError:
        return None
    return tokens[0] if tokens else None


def _egg_name(value):
    m = _EGG_RE.search(value or "")
    if m is None:
        return None
    name = intel_parse.pypi_normalize(m.group(1))
    return name if intel_parse.valid_pypi_name(name) else None


def _is_public_pypi_index(url):
    scheme, host = _url_host(url)
    return scheme in ("http", "https") and host in _PUBLIC_PYPI_INDEX_HOSTS


def _looks_like_path(value):
    first = value.split()[0] if value.split() else value
    if first.startswith((".", "/", "~", "\\")) or re.match(r"[A-Za-z]:[\\/]", first):
        return True
    if "/" in first or "\\" in first:
        return True
    return first.lower().endswith((".whl", ".tar.gz", ".zip", ".tar.bz2", ".tgz", ".tar"))


def _url_reason(url):
    low = url.lower()
    if low.startswith(_VCS_PREFIXES):
        return "vcs"
    if low.startswith("file:"):
        return "path"
    return "url"


def parse_requirements(text, rel):
    """requirements 形式の 1 ファイル。戻り値: candidates・excluded・unsupported・includes・private_index。"""
    out = {"candidates": [], "excluded": [], "unsupported": [], "includes": [], "private_index": False}

    def exclude(reason, number, name=None, version=None):
        out["excluded"].append({"ecosystem": intel_parse.ECOSYSTEM_PYPI, "name": name, "version": version,
                                "reason": reason, "path": rel, "line": number})

    def unsupported(number, detail):
        out["unsupported"].append({"path": rel, "line": number, "detail": detail})

    for number, line in _req_logical_lines(text):
        if not line:
            continue
        if len(line) > LINE_MAX_CHARS:
            unsupported(number, "line_too_long")
            continue
        if line.startswith("-"):
            kind, value = _split_option(line)
            if kind in ("r", "c"):
                ref = _first_token(value) if value else None
                if not ref:
                    unsupported(number, "option_value")
                else:
                    out["includes"].append({"kind": kind, "ref": ref, "line": number})
            elif kind == "e":
                exclude("editable", number, _egg_name(value))
            elif kind in ("i", "x"):
                url = _first_token(value) if value else None
                if not url:
                    unsupported(number, "option_value")
                elif not _is_public_pypi_index(url):
                    out["private_index"] = True
            elif kind in ("f", "n"):
                out["private_index"] = True
            continue
        cut = _REQ_OPTION_START.search(line)
        spec_line = (line[:cut.start()] if cut else line).strip()
        low = spec_line.lower()
        if low.startswith(_VCS_PREFIXES) or low.startswith("file:") or _SCHEME_RE.match(spec_line):
            exclude(_url_reason(spec_line), number, _egg_name(spec_line))
            continue
        head = _REQ_HEAD_RE.match(spec_line)
        if head is not None:
            rest = spec_line[head.end():].strip()
            name = intel_parse.pypi_normalize(head.group("name"))
            if rest.startswith("@"):
                exclude(_url_reason(rest[1:].strip()), number, name if intel_parse.valid_pypi_name(name) else None)
                continue
            if not _looks_like_path(spec_line):
                if not intel_parse.valid_pypi_name(name):
                    unsupported(number, "name")
                    continue
                spec = rest.split(";", 1)[0].strip()
                if spec.startswith("(") and spec.endswith(")"):
                    spec = spec[1:-1].strip()
                if spec == "":
                    exclude("range", number, name)
                    continue
                clauses = [clause.strip() for clause in spec.split(",")]
                if not all(_SPEC_CLAUSE_RE.fullmatch(clause) for clause in clauses):
                    unsupported(number, "line")
                    continue
                pin = _PIN_RE.fullmatch(clauses[0]) if len(clauses) == 1 else None
                if pin is None:
                    exclude("range", number, name)
                elif not intel_parse.valid_version(pin.group(1)):
                    unsupported(number, "version")
                else:
                    out["candidates"].append({"ecosystem": intel_parse.ECOSYSTEM_PYPI, "name": name,
                                              "version": pin.group(1), "path": rel, "line": number, "dev": None})
                continue
        if _looks_like_path(spec_line):
            exclude("path", number, _egg_name(spec_line))
            continue
        unsupported(number, "line")
    return out


def resolve_include(base_rel, ref):
    """-r・-c の参照を対象の根からの相対パスにする。戻り値 (状態, パス)。状態は ok・url・absolute・outside・variable。"""
    if "$" in ref:
        return "variable", None
    if _SCHEME_RE.match(ref):
        return "url", None
    value = ref.replace("\\", "/")
    if value.startswith(("/", "~")) or re.match(r"[A-Za-z]:", value):
        return "absolute", None
    joined = posixpath.normpath(posixpath.join(posixpath.dirname(base_rel), value))
    if joined in (".", "..") or joined.startswith("../"):
        return "outside", None
    # ./C:/x.txt のように、整えた後で絶対パスの形になる綴りもある（所在として扱えないので、ここで外す）
    return ("ok", joined) if normalize_relpath(joined) == joined else ("absolute", None)


# ---------------------------------------------------------------- package-lock.json


class _LineIndex:
    """JSON の本文の中の鍵の行番号を、出現の順に探す（json.loads は位置を残さないため）。"""

    def __init__(self, text, start=0):
        self._text = text
        self._starts = [0]
        for m in re.finditer(r"\r\n|\r|\n", text):
            self._starts.append(m.end())
        self._cursor = start

    def find_key(self, key):
        needle = json.dumps(key, ensure_ascii=False)
        position = self._text.find(needle, self._cursor)
        if position < 0:
            position = self._text.find(needle)
            if position < 0:
                return None
        else:
            self._cursor = position + len(needle)
        low, high = 0, len(self._starts)
        while low + 1 < high:
            middle = (low + high) // 2
            if self._starts[middle] <= position:
                low = middle
            else:
                high = middle
        return low + 1


def _npm_source_reason(entry):
    """package-lock の 1 件の取得元。公開レジストリなら None、ほかは送らない理由。"""
    resolved = entry.get("resolved")
    if resolved is None:
        return "bundled" if entry.get("inBundle") is True else "registry_unknown"
    if not isinstance(resolved, str):
        return "registry_unknown"
    value = resolved.strip()
    low = value.lower()
    if low.startswith("file:"):
        return "path"
    if low.startswith(("git+", "git:", "github:", "gitlab:", "bitbucket:", "gist:", "git@")):
        return "vcs"
    scheme, host = _url_host(value)
    if scheme not in ("http", "https"):
        return "url"
    if host is None:
        return "private_registry"
    if host in _NPM_PUBLIC_HOSTS:
        return None if "/-/" in _url_path(value) else "url"
    if host in _VCS_HOSTS:
        return "vcs"
    return "private_registry" if "/-/" in _url_path(value) else "url"


def parse_package_lock(text, rel):
    """package-lock.json（lockfileVersion 2・3）。ファイル全体が読めなければ FormatError。"""
    try:
        # 桁数の多すぎる整数は、Python の版によらず読まない（core/jsonio.parse_int。3.9.13 までは変換に桁数の 2 乗の時間がかかる）
        doc = json.loads(text, parse_constant=intel_parse._reject_constant, parse_int=jsonio.parse_int)
    except (ValueError, RecursionError):
        raise FormatError("invalid_json")
    if not isinstance(doc, dict):
        raise FormatError("not_object")
    version = doc.get("lockfileVersion")
    if isinstance(version, bool) or not isinstance(version, int):
        raise FormatError("lockfile_version_unknown")
    if version not in (2, 3):
        raise FormatError("lockfile_version_unsupported")
    packages = doc.get("packages")
    if not isinstance(packages, dict):
        raise FormatError("no_packages")
    out = {"candidates": [], "excluded": [], "unsupported": [], "own_names": []}
    start = text.find('"packages"')
    index = _LineIndex(text, start if start >= 0 else 0)
    for key, entry in packages.items():
        number = index.find_key(key)
        if key == "":
            if isinstance(entry, dict) and intel_parse.valid_npm_name(entry.get("name")):
                out["own_names"].append(entry["name"])
            continue
        if not isinstance(entry, dict):
            out["unsupported"].append({"path": rel, "line": number, "detail": "entry_not_object"})
            continue
        position = key.rfind("node_modules/")
        if position < 0 or (position > 0 and key[position - 1] != "/"):
            # 作業ツリーの中のパッケージ（workspace）。自分の名前として記録し、送らない
            name = entry.get("name") if intel_parse.valid_npm_name(entry.get("name")) else None
            if name is not None:
                out["own_names"].append(name)
            out["excluded"].append({"ecosystem": intel_parse.ECOSYSTEM_NPM, "name": name, "version": None,
                                    "reason": "workspace", "path": rel, "line": number})
            continue
        name = entry.get("name") if isinstance(entry.get("name"), str) else key[position + len("node_modules/"):]
        pkg_version = entry.get("version")
        if entry.get("link") is True:
            out["excluded"].append({"ecosystem": intel_parse.ECOSYSTEM_NPM,
                                    "name": name if intel_parse.valid_npm_name(name) else None, "version": None,
                                    "reason": "workspace", "path": rel, "line": number})
            continue
        reason = _npm_source_reason(entry)
        if not intel_parse.valid_npm_name(name):
            out["unsupported"].append({"path": rel, "line": number, "detail": "name"})
            continue
        if reason is not None:
            out["excluded"].append({"ecosystem": intel_parse.ECOSYSTEM_NPM, "name": name,
                                    "version": pkg_version if intel_parse.valid_version(pkg_version) else None,
                                    "reason": reason, "path": rel, "line": number})
            continue
        if not isinstance(pkg_version, str) or _SEMVER_RE.fullmatch(pkg_version) is None or \
                not intel_parse.valid_version(pkg_version):
            out["unsupported"].append({"path": rel, "line": number, "detail": "version"})
            continue
        out["candidates"].append({"ecosystem": intel_parse.ECOSYSTEM_NPM, "name": name, "version": pkg_version,
                                  "path": rel, "line": number,
                                  "dev": bool(entry.get("dev") is True or entry.get("devOptional") is True)})
    return out


# ---------------------------------------------------------------- pnpm-lock.yaml


def _yaml_scalar(raw):
    if raw is None:
        return None
    value = raw.strip()
    if " #" in value:
        value = value.split(" #", 1)[0].strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def _pnpm_major(raw):
    value = _yaml_scalar(raw)
    if value is None:
        return None
    m = re.fullmatch(r"([0-9]{1,3})(?:\.[0-9]{1,3})?", value)
    return int(m.group(1)) if m else None


def _pnpm_key(line):
    """packages の鍵の行（字下げ 2）から (鍵, 値の部分)。読めなければ None。"""
    text = line.rstrip()
    if text.startswith("'"):
        end = 1
        while True:
            end = text.find("'", end)
            if end < 0:
                return None
            if text[end + 1:end + 2] == "'":
                end += 2
                continue
            break
        key = text[1:end].replace("''", "'")
        rest = text[end + 1:]
    elif text.startswith('"'):
        end = text.find('"', 1)
        if end < 0 or "\\" in text[:end]:
            return None
        key = text[1:end]
        rest = text[end + 1:]
    else:
        m = _PNPM_PLAIN_KEY_RE.fullmatch(text)
        if m is None:
            return None
        return m.group("key").strip(), m.group("rest").strip()
    m = re.fullmatch(r":(?:\s+(.*))?", rest)
    if m is None:
        return None
    return key, (m.group(1) or "").strip()


def _pnpm_version_reason(value):
    low = value.lower()
    if low.startswith("file:"):
        return "path"
    if low.startswith(("link:", "workspace:")):
        return "workspace"
    if low.startswith(("git+", "git:", "github:", "gitlab:", "bitbucket:", "git@")):
        return "vcs"
    if low.startswith(("http://", "https://")):
        scheme, host = _url_host(value)
        return "vcs" if host in _VCS_HOSTS else "url"
    return None


def _tarball_reason(url):
    scheme, host = _url_host(url)
    if scheme not in ("http", "https"):
        return "url"
    if host is None:
        return "private_registry"
    if host in _NPM_PUBLIC_HOSTS:
        return None if "/-/" in _url_path(url) else "url"
    if host in _VCS_HOSTS:
        return "vcs"
    return "private_registry" if "/-/" in _url_path(url) else "url"


def _pnpm_entry(entry, rel, out):
    key = entry["key"]
    props = entry["props"]
    joined = " ".join(props + [entry["inline"]])
    number = entry["line"]
    if entry["broken"]:
        # 項目の中に読めない行がある。取得元を確かめられないので送らない（読めない項目として数える）
        out["unsupported"].append({"path": rel, "line": number, "detail": "entry_lines"})
        return

    def prop(name):
        for item in props:
            m = re.fullmatch(name + r":\s*(.*)", item)
            if m is not None:
                return _yaml_scalar(m.group(1))
        return None

    tarball = _PNPM_TARBALL_RE.search(joined)
    is_directory = "directory:" in joined or "type: directory" in joined
    is_git = "type: git" in joined or re.search(r"(?:^|[\s{,])repo:", joined) is not None
    spec = key[1:] if key.startswith("/") else key
    paren = spec.find("(")
    if paren >= 0:
        spec = spec[:paren]
    at = spec.find("@", 1)
    if at <= 0:
        # 鍵に版の無い形（例 v6 の github.com/u/r/sha）。取得元で分けられれば送らない理由にする
        name = prop("name")
        if is_git:
            reason = "vcs"
        elif is_directory:
            reason = "path"
        elif tarball is not None:
            reason = _tarball_reason(tarball.group("url")) or "url"
        else:
            reason = None
        if reason is not None:
            out["excluded"].append({"ecosystem": intel_parse.ECOSYSTEM_NPM,
                                    "name": name if intel_parse.valid_npm_name(name) else None, "version": None,
                                    "reason": reason, "path": rel, "line": number})
        else:
            out["unsupported"].append({"path": rel, "line": number, "detail": "key"})
        return
    name, version = spec[:at], spec[at + 1:]
    if not intel_parse.valid_npm_name(name):
        out["unsupported"].append({"path": rel, "line": number, "detail": "name"})
        return
    reason = _pnpm_version_reason(version)
    if reason is None and tarball is not None:
        reason = _tarball_reason(tarball.group("url"))
    if reason is None and is_git:
        reason = "vcs"
    if reason is None and is_directory:
        reason = "path"
    if reason is not None:
        out["excluded"].append({"ecosystem": intel_parse.ECOSYSTEM_NPM, "name": name,
                                "version": version if _SEMVER_RE.fullmatch(version) else None,
                                "reason": reason, "path": rel, "line": number})
        return
    if _SEMVER_RE.fullmatch(version) is None or not intel_parse.valid_version(version):
        out["unsupported"].append({"path": rel, "line": number, "detail": "version"})
        return
    out["candidates"].append({"ecosystem": intel_parse.ECOSYSTEM_NPM, "name": name, "version": version,
                              "path": rel, "line": number, "dev": True if prop("dev") == "true" else None})


def parse_pnpm_lock(text, rel):
    """pnpm-lock.yaml（lockfileVersion 6.x・9.x）を行で読む。lockfileVersion が分からなければ FormatError。"""
    lines = _split_lines(text)
    major = None
    found = False
    for line in lines:
        m = _PNPM_TOP_RE.fullmatch(line)
        if m is not None and m.group("key") == "lockfileVersion":
            found = True
            major = _pnpm_major(m.group("rest"))
            break
    if not found or major is None:
        raise FormatError("lockfile_version_unknown")
    if major not in (6, 9):
        raise FormatError("lockfile_version_unsupported")
    out = {"candidates": [], "excluded": [], "unsupported": [], "own_names": []}
    section = None
    current = None
    keys_at = {}

    def flush():
        if current is not None:
            _pnpm_entry(current, rel, out)

    for number, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped == "" or stripped.startswith("#"):
            continue
        lead = line[:len(line) - len(line.lstrip())]
        indent = len(lead)
        # pnpm は空白 2 つずつで字下げする。タブと奇数の字下げは読めない行として扱う
        bad_indent = "\t" in lead or indent % 2 == 1
        if indent == 0:
            flush()
            current = None
            keys_at = {}
            m = _PNPM_TOP_RE.fullmatch(line)
            section = m.group("key") if m is not None else None
            if section == "packages" and (m.group("rest") or "") not in ("", "{}"):
                out["unsupported"].append({"path": rel, "line": number, "detail": "inline"})
                section = None
            continue
        if section == "packages":
            if bad_indent:
                if current is not None and not stripped.endswith(":"):
                    # 項目の属性らしい行。その項目を読めないものとして数える（取得元を見落として送らない）
                    current["broken"] = True
                else:
                    flush()
                    current = None
                    out["unsupported"].append({"path": rel, "line": number, "detail": "indent"})
                continue
            if indent == 2:
                flush()
                current = None
                parsed = _pnpm_key(line[2:])
                if parsed is None:
                    out["unsupported"].append({"path": rel, "line": number, "detail": "key"})
                    continue
                key, rest = parsed
                if rest not in ("", "{}") and not rest.startswith("{"):
                    out["unsupported"].append({"path": rel, "line": number, "detail": "key"})
                    continue
                current = {"key": key, "line": number, "props": [], "inline": rest, "broken": False}
            elif current is not None:
                current["props"].append(stripped)
            # 読めない鍵の下の行（current が無い）は、その鍵と一緒に数え済み
        elif section in ("importers", "dependencies", "devDependencies", "optionalDependencies"):
            if bad_indent:
                continue
            m = re.fullmatch(r"""(?:'([^']*)'|"([^"]*)"|([^'"\s][^:]*?)):(?:\s+(.*))?""", stripped)
            if m is None:
                continue
            key = m.group(1) if m.group(1) is not None else m.group(2) if m.group(2) is not None else m.group(3)
            for deeper in [level for level in keys_at if level >= indent]:
                del keys_at[deeper]
            keys_at[indent] = key
            value = _yaml_scalar(m.group(4)) if m.group(4) is not None else None
            if key == "version" and value is not None and value.startswith("link:"):
                name = keys_at.get(indent - 2)
                out["excluded"].append({"ecosystem": intel_parse.ECOSYSTEM_NPM,
                                        "name": name if intel_parse.valid_npm_name(name) else None,
                                        "version": None, "reason": "workspace", "path": rel, "line": number})
    flush()
    return out


# ---------------------------------------------------------------- まとめ


def send_list(public):
    """送る一覧（エコシステム・名前・版だけ。重複なし・順序固定）。"""
    items = {(dep["ecosystem"], dep["name"], dep["version"]) for dep in public}
    return [{"ecosystem": e, "name": n, "version": v} for e, n, v in sorted(items)]


def list_sha256(public):
    """送る一覧の SHA-256（plan.json の intel.list_sha256 と比べる）。"""
    return hashlib.sha256(intel_parse.canonical_bytes(send_list(public))).hexdigest()


def summarize(public):
    """承認の画面と計画本文に出す一覧の要約（エコシステムごとの件数と npm のスコープ）。"""
    by_ecosystem = {}
    scopes = {}
    for dep in public:
        by_ecosystem[dep["ecosystem"]] = by_ecosystem.get(dep["ecosystem"], 0) + 1
        if dep["ecosystem"] == intel_parse.ECOSYSTEM_NPM and dep["name"].startswith("@"):
            scope = dep["name"].split("/", 1)[0]
            scopes[scope] = scopes.get(scope, 0) + 1
    return {
        "by_ecosystem": dict(sorted(by_ecosystem.items())),
        "npm_scopes": [{"scope": s, "count": n} for s, n in sorted(scopes.items(), key=lambda kv: (-kv[1], kv[0]))],
    }


class _Collector:
    def __init__(self, read_file, max_bytes):
        self.read_file = read_file
        self.max_bytes = max_bytes
        self.files = {}
        self.candidates = []
        self.excluded = []
        self.unsupported = []
        self.own_names = set()
        self.req = {}
        self.req_roles = {}
        self.req_edges = []

    def _file(self, rel, fmt, status, detail, data=None, format_name=None):
        self.files[rel] = {
            "path": rel, "format": fmt, "format_name": format_name, "status": status, "detail": detail,
            "sha256": None if data is None else hashlib.sha256(data).hexdigest(),
            "bytes": None if data is None else len(data),
        }

    def _read(self, rel, fmt):
        try:
            data = self.read_file(rel, self.max_bytes)
        except ReadFailure as exc:
            self._file(rel, fmt, "unsupported_format", exc.detail)
            return None
        except Exception:  # 読み手の想定外の失敗も「読めない」として数え、黙って飛ばさない
            self._file(rel, fmt, "unsupported_format", "unreadable")
            return None
        if not isinstance(data, (bytes, bytearray)):
            self._file(rel, fmt, "unsupported_format", "unreadable")
            return None
        data = bytes(data)
        if len(data) > self.max_bytes:
            self._file(rel, fmt, "unsupported_format", "too_large", data)
            return None
        return data

    def deferred(self, rel, format_name):
        self._file(rel, FORMAT_DEFERRED, "out_of_release_scope", "lockfile_format", None, format_name)

    def single(self, rel, fmt, parser):
        if rel in self.files:
            return
        data = self._read(rel, fmt)
        if data is None:
            return
        try:
            result = parser(decode_text(data), rel)
        except FormatError as exc:
            self._file(rel, fmt, "unsupported_format", exc.detail, data)
            return
        self._file(rel, fmt, "parsed", None, data)
        self.candidates.extend(result["candidates"])
        self.excluded.extend(result["excluded"])
        self.unsupported.extend(result["unsupported"])
        self.own_names.update((intel_parse.ECOSYSTEM_NPM, name) for name in result["own_names"])

    def requirements(self, root):
        queue = [(root, 0, "root")]
        while queue:
            rel, depth, role = queue.pop(0)
            self.req_roles.setdefault(rel, set()).add(role)
            if rel in self.req or rel in self.files:
                continue
            data = self._read(rel, FORMAT_REQUIREMENTS)
            if data is None:
                continue
            try:
                text = decode_text(data)
            except FormatError as exc:
                self._file(rel, FORMAT_REQUIREMENTS, "unsupported_format", exc.detail, data)
                continue
            result = parse_requirements(text, rel)
            self.req[rel] = result
            self._file(rel, FORMAT_REQUIREMENTS, "parsed", None, data)
            for include in result["includes"]:
                status, target = resolve_include(rel, include["ref"])
                if status == "ok" and not target.lower().endswith(".txt"):
                    # 在庫を通らずに中身から辿る参照なので、要求の一覧らしい名前（.txt）だけを読む
                    # （ダンプなどを依存の一覧として読んで、その行を送ることを防ぐ）
                    self.unsupported.append({"path": rel, "line": include["line"], "detail": "include_name"})
                    continue
                if status == "ok":
                    if depth + 1 > REQUIREMENTS_MAX_DEPTH:
                        self.unsupported.append({"path": rel, "line": include["line"], "detail": "include_depth"})
                        continue
                    self.req_edges.append((rel, target))
                    queue.append((target, depth + 1, include["kind"]))
                elif status == "variable":
                    self.unsupported.append({"path": rel, "line": include["line"], "detail": "include_variable"})
                else:
                    reason = {"url": "include_url", "absolute": "absolute_path", "outside": "outside_target"}[status]
                    self.excluded.append({"ecosystem": intel_parse.ECOSYSTEM_PYPI, "name": None, "version": None,
                                          "reason": reason, "path": rel, "line": include["line"]})

    def _requirements_finish(self):
        parent = {rel: rel for rel in self.req}

        def find(rel):
            while parent[rel] != rel:
                parent[rel] = parent[parent[rel]]
                rel = parent[rel]
            return rel

        for first, second in self.req_edges:
            if first in parent and second in parent:
                a, b = find(first), find(second)
                if a != b:
                    parent[max(a, b)] = min(a, b)
        private_roots = {find(rel) for rel, result in self.req.items() if result["private_index"]}
        for rel in sorted(self.req):
            result = self.req[rel]
            private = find(rel) in private_roots
            constraint_only = self.req_roles.get(rel, set()) == {"c"}
            for item in result["candidates"]:
                if private:
                    # 非公開の取得元（--index-url・--extra-index-url・--find-links・--no-index）の指定がある木の依存は送らない
                    self.excluded.append({"ecosystem": item["ecosystem"], "name": item["name"],
                                          "version": item["version"], "reason": "private_registry",
                                          "path": item["path"], "line": item["line"]})
                else:
                    item = dict(item)
                    item["constraint"] = constraint_only
                    self.candidates.append(item)
            self.excluded.extend(result["excluded"])
            self.unsupported.extend(result["unsupported"])

    def finish(self, compromised_doc=None):
        self._requirements_finish()
        tainted = set(self.own_names)
        for item in self.excluded:
            if item["reason"] in _TAINT_REASONS and item["name"]:
                tainted.add((item["ecosystem"], item["name"]))
        public_map = {}
        kept = []
        for item in self.candidates:
            if (item["ecosystem"], item["name"]) in tainted:
                # 非公開の取得元・作業ツリーの中でも使われている名前は、ほかの記録でも送らない
                self.excluded.append({"ecosystem": item["ecosystem"], "name": item["name"],
                                      "version": item["version"], "reason": "private_name",
                                      "path": item["path"], "line": item["line"]})
                continue
            kept.append(item)
            key = (item["ecosystem"], item["name"], item["version"])
            record = public_map.get(key)
            if record is None:
                record = {"ecosystem": key[0], "name": key[1], "version": key[2], "locations": [],
                          "occurrences": 0, "dev": True, "constraint": True}
                public_map[key] = record
            record["occurrences"] += 1
            # 上限を超えても、依存の記録ごとに 1 か所は残す（同じ版が別の記録にもあることを、packet と報告書に伝えるため）
            if len(record["locations"]) < MAX_LOCATIONS or all(place["path"] != item["path"] for place in record["locations"]):
                record["locations"].append({"path": item["path"], "line": item["line"]})
            record["dev"] = record["dev"] and item.get("dev") is True
            record["constraint"] = record["constraint"] and item.get("constraint") is True
        public = [public_map[key] for key in sorted(public_map)]
        excluded = sorted(self.excluded, key=lambda e: (e["path"], e["line"] or 0, e["reason"], e["name"] or ""))
        unsupported = sorted(self.unsupported, key=lambda u: (u["path"], u["line"] or 0, u["detail"]))
        compromised = []
        if compromised_doc is not None:
            entries = intel_parse.compromised_entries(compromised_doc)
            seen = set()
            for dep in [{"ecosystem": p["ecosystem"], "name": p["name"], "version": p["version"],
                         "path": p["locations"][0]["path"], "line": p["locations"][0]["line"]} for p in public] + \
                    [e for e in excluded if e["version"]]:
                for match in intel_parse.match_compromised_deps(entries, [dep]):
                    key = (match["entry_id"], match["ecosystem"], match["name"], match["version"], match["path"])
                    if key not in seen:
                        seen.add(key)
                        compromised.append(match)
        files = []
        for rel in sorted(self.files):
            record = dict(self.files[rel])
            record["public"] = sum(1 for item in kept if item["path"] == rel)
            record["excluded"] = sum(1 for item in excluded if item["path"] == rel)
            record["unsupported_items"] = sum(1 for item in unsupported if item["path"] == rel)
            files.append(record)
        by_reason = {}
        for item in excluded:
            by_reason[item["reason"]] = by_reason.get(item["reason"], 0) + 1
        deferred_files = sum(1 for f in files if f["status"] == "out_of_release_scope")
        unsupported_files = sum(1 for f in files if f["status"] == "unsupported_format")
        reasons = []
        reason_counts = {}
        if deferred_files:
            reasons.append("OUT_OF_RELEASE_SCOPE")
            reason_counts["OUT_OF_RELEASE_SCOPE"] = deferred_files
        if unsupported_files or unsupported:
            reasons.append("UNSUPPORTED_FORMAT")
            reason_counts["UNSUPPORTED_FORMAT"] = unsupported_files + len(unsupported)
        return {
            "files": files,
            "public": public,
            "excluded": excluded,
            "unsupported": unsupported,
            "compromised": compromised,
            "counts": {
                "files": len(files),
                "parsed_files": sum(1 for f in files if f["status"] == "parsed"),
                "public": len(public),
                "excluded": len(excluded),
                "excluded_by_reason": dict(sorted(by_reason.items())),
                "unsupported_files": unsupported_files,
                "unsupported_items": len(unsupported),
                "deferred_files": deferred_files,
                "compromised": len(compromised),
            },
            "reasons": reasons,
            "reason_counts": reason_counts,
            "list_sha256": list_sha256(public),
            "destinations": list(intel_parse.DESTINATIONS) if public else [],
            "summary": summarize(public),
        }


def collect(lockfile_paths, read_file, max_bytes=LOCKFILE_MAX_BYTES, compromised_doc=None):
    """在庫が見つけたファイル（対象の根からの相対パス）のうち lockfile を読み、依存の一覧を作る（純粋。読み取りは read_file だけ）。

    read_file(relpath, max_bytes) -> bytes。読めなければ ReadFailure(detail) を投げる。
    戻り値は files・public・excluded・unsupported・compromised・counts・reasons・reason_counts・list_sha256・
    destinations・summary を持つ辞書。lockfile でないファイルは無視する。"""
    collector = _Collector(read_file, max_bytes)
    roots = []
    for path in lockfile_paths:
        rel = normalize_relpath(path)
        if rel is not None and rel not in roots:
            roots.append(rel)
    for rel in sorted(roots):
        kind, format_name = classify(rel)
        if kind == FORMAT_DEFERRED:
            collector.deferred(rel, format_name)
        elif kind == FORMAT_NPM:
            collector.single(rel, FORMAT_NPM, parse_package_lock)
        elif kind == FORMAT_PNPM:
            collector.single(rel, FORMAT_PNPM, parse_pnpm_lock)
        elif kind == FORMAT_REQUIREMENTS:
            collector.requirements(rel)
    return collector.finish(compromised_doc)


# ---------------------------------------------------------------- B18 `intel lockfiles --run <R>`

DEPS_SCHEMA = "bb.intel-deps/1"
DEPS_FILE = "intel-deps.json"
# B15（inventory scan）が作業フォルダの tmp/ に書く在庫。lockfiles（対象の根からの相対パスの列。{"path": ...} の列も読む）
INVENTORY_FILE = "inventory.json"
INVENTORY_MAX_BYTES = 256 * 1024 * 1024
_SAFE_IO_DETAILS = {
    "missing": "not_found", "link": "link", "too_large": "too_large", "not_file": "not_file",
    "not_dir": "not_found", "outside": "outside_target",
}


def run_argument(argv, verb):
    """`intel <verb> --run <R>` の run_id（dispatch が形を確かめた後。直接の呼び出しでも同じ形だけを受ける）。"""
    if (not isinstance(argv, (list, tuple)) or len(argv) != 4 or list(argv[:3]) != ["intel", verb, "--run"]
            or not schema.is_run_id(argv[3])):
        raise BBError("bb.sh の使い方の誤りです（intel %s --run <run_id>）" % verb, exit_code=2)
    return argv[3]


def deps_path(deps, run_id):
    return os.path.join(paths.tmp_dir(deps, run_id), DEPS_FILE)


def inventory_lockfiles(deps, run_id):
    """在庫の lockfiles を読む（無い・形が違うときは止める。黙って「依存なし」にしない）。"""
    path = os.path.join(paths.tmp_dir(deps, run_id), INVENTORY_FILE)
    try:
        doc = safe_io.read_json(path, base=paths.home_base(deps), max_bytes=INVENTORY_MAX_BYTES, missing_ok=True)
    except (jsonio.JsonError, safe_io.SafeIOError):
        raise BBError("在庫（inventory.json）が読めません", exit_code=12)
    if doc is None:
        raise BBError("在庫がありません（inventory scan の後に呼んでください）", exit_code=1)
    rows = doc.get("lockfiles") if isinstance(doc, dict) else None
    if not isinstance(rows, list):
        raise BBError("在庫の形が違います（lockfiles がありません）", exit_code=12)
    out = []
    for row in rows:
        value = row.get("path") if isinstance(row, dict) else row
        if isinstance(value, str):
            out.append(value)
    return out


def display_lines(doc):
    """利用者に見せる行（件数は doc の counts と一致させる）。"""
    counts = doc["counts"]
    if counts["files"] == 0:
        return ["依存の記録（lockfile）は見つかりませんでした（照会 0 件）"]
    lines = ["依存の記録: %d ファイル（照会の対象 %d 件・照会しない %d 件）"
             % (counts["files"], counts["public"], counts["excluded"])]
    if counts["deferred_files"]:
        lines.append("この版では未確認の形式の依存の記録: %d ファイル（『該当なし』ではありません）" % counts["deferred_files"])
    if counts["unsupported_files"] or counts["unsupported_items"]:
        lines.append("読めない依存の記録: ファイル %d・項目 %d（『該当なし』ではありません）"
                     % (counts["unsupported_files"], counts["unsupported_items"]))
    if counts["compromised"]:
        lines.append("既知の侵害版と名前・版が一致した依存: %d 件" % counts["compromised"])
    return lines


def main(argv, deps=None):
    """B18。在庫が見つけた lockfile を読み、作業フォルダの tmp/intel-deps.json に依存の一覧を書いて封筒を出す。"""
    deps = deps_mod.ensure(deps)
    run_id = run_argument(argv, "lockfiles")
    state = window.load_state(deps, run_id)
    target = state.get("target_realpath")
    if not target:
        raise BBError("対象が決まっていません（args validate と preflight run の後に呼んでください）", exit_code=1)
    relpaths = inventory_lockfiles(deps, run_id)

    def read_file(rel, max_bytes):
        path = os.path.join(target, *rel.split("/"))
        try:
            return safe_io.read_bytes(path, base=target, max_bytes=max_bytes)
        except safe_io.SafeIOError as exc:
            raise ReadFailure(_SAFE_IO_DETAILS.get(exc.kind, "unreadable"))

    try:
        compromised = knowledge.load("compromised")
        compromised_status = "loaded"
    except BBError:
        compromised = None
        compromised_status = "unavailable"
    doc = collect(relpaths, read_file, compromised_doc=compromised)
    doc.update({"schema": DEPS_SCHEMA, "run_id": run_id, "created_at": jsonio.iso_utc(deps.now()),
                "compromised_list": compromised_status})
    out_path = deps_path(deps, run_id)
    safe_io.write_json(out_path, doc, paths.roots(deps))
    counts = doc["counts"]
    data = {
        "deps_file": safe_io.to_slash(out_path),
        "files": counts["files"],
        "public": counts["public"],
        "excluded": counts["excluded"],
        "excluded_by_reason": counts["excluded_by_reason"],
        "out_of_release_scope": {"files": counts["deferred_files"],
                                 "detail": "lockfile_format" if counts["deferred_files"] else None},
        "unsupported_format": {"files": counts["unsupported_files"], "items": counts["unsupported_items"]},
        "compromised": counts["compromised"],
        "compromised_list": compromised_status,
        "list_sha256": doc["list_sha256"],
        "destinations": doc["destinations"],
        "summary": doc["summary"],
        "reason_counts": doc["reason_counts"],
    }
    env = output.envelope("intel lockfiles", run_id, 0, reasons=doc["reasons"], display=display_lines(doc), data=data)
    return output.emit(env)
