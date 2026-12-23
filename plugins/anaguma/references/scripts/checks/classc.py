"""分類 C の持ち込みと検査文字列の引用の検査。

ハッシュ一覧の平文（分類 C の内容・検査文字列）は配布物に無い。違反の内容にも平文を出さない（所在と長さだけ）。
一覧が無い・空・形が違う・件数が台帳と合わないときは、検査を失敗にする（fail-closed）。
- check_ngrams      分類 C の n-gram（provenance.md の 5 章）: 各テキストファイルを NFKC → URL を区切りに置き換え → casefold →
                    [a-z0-9]+ のトークンにし、8 トークンの n-gram（空白 1 つでつなぐ）の SHA-256 をすべて一覧と照合する（間引かない）
- check_teststrings 検査文字列（provenance.md の 6 章）: 各テキストファイルを NFKC で正規化し、str.isspace が真の文字を除き、
                    一覧にある長さごとの窓のすべての位置の部分文字列の SHA-256 を一覧と照合する
- check_manifest    plugin.json に mcpServers が無く、鍵が決まった集合の中。hooks は Claude Code のフックの設定
                    （adapters/claude-code.json）を指し、その設定がある（無いと既定の置き場所を探し、フックが登録されない）。.mcp.json を
                    同梱しない。コマンド・スキル・エージェントの名前が分類 C の名前の一覧に無い。出典台帳に分類 C の行が無い。
                    Codex のマニフェスト（.codex-plugin/plugin.json）か Codex のフックの設定（adapters/codex.json）があれば、マニフェストが
                    あり（設定だけでは登録されない）、鍵が決まった集合の中（dependencies と allowCrossMarketplaceDependenciesOn を置かない）、
                    name・license・version が Claude Code のマニフェストと同じ、hooks がちょうど ./adapters/codex.json でその設定があり、
                    skills が ./skills/、description が空でない文字列、interface の鍵が決まった集合の中で、displayName と
                    shortDescription は空でない文字列、defaultPrompt は空でない文字列の空でない並び

check_teststrings の速さ（2026-11-23 の実測。Windows・Python 3.14・配布物の正規化の後 約 363 万字・窓 約 6,500 万）:
素直に窓ごとに文字列を切り出して UTF-8 にしてから hashlib で照合すると約 31 秒。ファイルごとに 1 回だけ UTF-8 にして
文字の位置からバイトの位置への表を作り、窓をバイト列の切り出しにして map の連なり（C の中の繰り返し）で照合し、
組み込みの _sha2（Python 3.12 以降。無ければ hashlib）を使うと約 26 秒。一致を探す段では位置を求めず、
一致したファイルだけを位置つきで調べ直す。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import hashlib
import itertools
import json
import operator
import re
import unicodedata

from checks import distribution
from core import names

try:
    from _sha2 import sha256 as _window_sha256
except ImportError:  # Python 3.11 以前（hashlib の sha256 は同じ値を返す。少し遅い）
    _window_sha256 = hashlib.sha256

NGRAMS = "references/provenance/classc-ngrams.sha256"
TESTSTRINGS = "references/provenance/ipa-teststrings.sha256"
PROVENANCE = "references/provenance/provenance.json"
HASH_LISTS = (NGRAMS, TESTSTRINGS)
N = 8
PER_LINE_MAX = 64
URL = re.compile(r"(?:https?://|www\.)[^\s<>\"'()\[\]{}|\\^`]+", re.IGNORECASE)
TOKEN = re.compile(r"[a-z0-9]+")
HEX64 = re.compile(r"[0-9a-f]{64}")
COUNT = re.compile(r"(?:^|\s)count=([0-9]+)(?:\s|$)")
TESTSTRING_LINE = re.compile(r"([1-9][0-9]*)\t([0-9a-f]{64})")

MANIFEST = ".claude-plugin/plugin.json"
MANIFEST_KEYS = ("name", "version", "description", "author", "homepage", "repository", "license", "category", "keywords",
                 "dependencies", "hooks")
# plugin.json の hooks の値（マニフェストからの相対）と、その設定の配布物の中の場所
MANIFEST_HOOKS = "./adapters/claude-code.json"
HOOKS_ADAPTER = "adapters/claude-code.json"
# Codex のマニフェスト（鍵の集合・hooks の値・その設定の場所・skills の値・interface の鍵）。Claude Code の依存の欄（dependencies・
# allowCrossMarketplaceDependenciesOn）は Codex のマニフェストに写さない（鍵の集合の外）
CODEX_MANIFEST = ".codex-plugin/plugin.json"
CODEX_MANIFEST_KEYS = ("name", "version", "description", "license", "author", "hooks", "skills", "interface")
CODEX_MANIFEST_HOOKS = "./adapters/codex.json"
CODEX_HOOKS_ADAPTER = "adapters/codex.json"
CODEX_SKILLS = "./skills/"
CODEX_INTERFACE_KEYS = ("displayName", "shortDescription", "defaultPrompt")
# interface の値の型: 文字列の欄（画面の名前と短い説明）と、文字列の並びの defaultPrompt（モデルに送る文の例）
CODEX_INTERFACE_TEXT_KEYS = ("displayName", "shortDescription")
CODEX_LICENSE = "MIT"
PLUGIN_NAME = names.PLUGIN_NAME

_DIGEST = operator.methodcaller("digest")


def _ledger_count(root, key):
    text = distribution.text_of(root, PROVENANCE)
    try:
        return json.loads(text)["hash_lists"][key]["count"]
    except (TypeError, ValueError, KeyError):
        return None


def _header_count(lines):
    for line in lines:
        if line.startswith("#"):
            match = COUNT.search(line)
            if match:
                return int(match.group(1))
    return None


def load_ngrams(text, rel=NGRAMS, ledger_count=None):
    """(ハッシュの集合, 違反)"""
    if text is None:
        return set(), [distribution.violation(rel, 0, "classc.list", "分類 C の n-gram のハッシュ一覧が無い（fail-closed）")]
    problems = []
    hashes = []
    lines = text.split("\n")
    for number, line in enumerate(lines, start=1):
        if not line or line.startswith("#"):
            continue
        parts = line.split(" ")
        if len(parts) > PER_LINE_MAX:
            problems.append(distribution.violation(rel, number, "classc.list", "1 行のハッシュが %d 個を超える" % PER_LINE_MAX))
        for part in parts:
            if not HEX64.fullmatch(part):
                problems.append(distribution.violation(rel, number, "classc.list", "SHA-256（小文字の 16 進 64 桁）でない要素がある"))
                break
            hashes.append(part)
    if not hashes:
        problems.append(distribution.violation(rel, 0, "classc.list", "分類 C の n-gram のハッシュ一覧が空（fail-closed）"))
    if hashes != sorted(set(hashes)):
        problems.append(distribution.violation(rel, 0, "classc.list", "ハッシュが辞書順でないか重なっている"))
    header = _header_count(lines)
    for label, expected in (("注記の count", header), ("出典台帳の hash_lists.classc.count", ledger_count)):
        if expected is None or expected != len(hashes):
            problems.append(distribution.violation(rel, 0, "classc.list", "件数 %d が %s（%s）と合わない" % (len(hashes), label, expected)))
    return set(hashes), problems


def load_teststrings(text, rel=TESTSTRINGS, ledger_count=None):
    """({長さ: ダイジェストのバイト列の集合}, 違反)"""
    if text is None:
        return {}, [distribution.violation(rel, 0, "teststrings.list", "検査文字列のハッシュ一覧が無い（fail-closed）")]
    problems = []
    by_length = {}
    count = 0
    lines = text.split("\n")
    for number, line in enumerate(lines, start=1):
        if not line or line.startswith("#"):
            continue
        match = TESTSTRING_LINE.fullmatch(line)
        if match is None:
            problems.append(distribution.violation(rel, number, "teststrings.list", "「長さ<TAB>SHA-256」の形でない行"))
            continue
        by_length.setdefault(int(match.group(1)), set()).add(bytes.fromhex(match.group(2)))
        count += 1
    if not count:
        problems.append(distribution.violation(rel, 0, "teststrings.list", "検査文字列のハッシュ一覧が空（fail-closed）"))
    if sum(len(digests) for digests in by_length.values()) != count:
        problems.append(distribution.violation(rel, 0, "teststrings.list", "同じ行が重なっている"))
    header = _header_count(lines)
    for label, expected in (("注記の count", header), ("出典台帳の hash_lists.ipa_teststrings.count", ledger_count)):
        if expected is None or expected != count:
            problems.append(distribution.violation(rel, 0, "teststrings.list", "件数 %d が %s（%s）と合わない" % (count, label, expected)))
    return by_length, problems


def scan_entries(root):
    """照合する配布物のテキストファイル（ハッシュ一覧そのものを除く）"""
    return [item for item in distribution.text_entries(root) if item.rel not in HASH_LISTS]


# ---- 分類 C の n-gram ----

def tokens_with_lines(text):
    """[(トークン, 行番号)]。行ごとに正規化する（NFKC は改行をまたいで合成せず、URL は空白の前で終わるので、全体と同じ結果）"""
    result = []
    for number, line in enumerate(text.split("\n"), start=1):
        normalized = URL.sub(" ", unicodedata.normalize("NFKC", line)).casefold()
        result.extend((token, number) for token in TOKEN.findall(normalized))
    return result


def ngram_hits(text, hashes):
    """一致した n-gram の先頭のトークンの行番号の一覧"""
    tokens = tokens_with_lines(text)
    words = [token for token, _line in tokens]
    lines = []
    for index in range(len(words) - N + 1):
        digest = hashlib.sha256(" ".join(words[index:index + N]).encode("utf-8")).hexdigest()
        if digest in hashes:
            lines.append(tokens[index][1])
    return lines


def check_ngrams(root=None, list_rel=NGRAMS):
    root = distribution.pin(root)
    hashes, problems = load_ngrams(distribution.text_of(root, list_rel), list_rel, _ledger_count(root, "classc"))
    if problems:
        return problems
    for item in scan_entries(root):
        hits = ngram_hits(item.text, hashes)
        if hits:
            problems.append(distribution.violation(item.rel, hits[0], "classc.ngram",
                                                   "分類 C の内容の n-gram と %d 箇所で一致（平文は出さない。持ち込んだ節を除く）" % len(hits)))
    return problems


# ---- 検査文字列 ----

def normalize_teststring_text(text):
    """NFKC の後に str.isspace が真の文字をすべて除く（provenance.md の 6 章）"""
    return "".join(unicodedata.normalize("NFKC", text).split())


def _windows(normalized, by_length):
    """一致する長さの一覧（位置は求めない速い段）"""
    data = normalized.encode("utf-8")
    size = len(normalized)
    if len(data) == size:
        offsets = None
    else:
        offsets = [0]
        offsets.extend(itertools.accumulate(map(len, map(str.encode, normalized))))
    get = data.__getitem__
    found = []
    for length in sorted(by_length):
        if size < length:
            continue
        if offsets is None:
            starts, ends = range(0, size - length + 1), range(length, size + 1)
        else:
            starts, ends = offsets[: size - length + 1], offsets[length:]
        if not by_length[length].isdisjoint(map(_DIGEST, map(_window_sha256, map(get, map(slice, starts, ends))))):
            found.append(length)
    return found


def teststring_lines(text, length, digests):
    """一致した窓の先頭の文字の元の行番号の一覧（一致したファイルだけで使う遅い段）"""
    normalized = unicodedata.normalize("NFKC", text)
    kept = []
    line = 1
    for char in normalized:
        if char == "\n":
            line += 1
        if not char.isspace():
            kept.append((char, line))
    chars = "".join(char for char, _line in kept)
    lines = []
    for index in range(len(chars) - length + 1):
        if hashlib.sha256(chars[index:index + length].encode("utf-8")).digest() in digests:
            lines.append(kept[index][1])
    return lines


def check_teststrings(root=None, list_rel=TESTSTRINGS):
    root = distribution.pin(root)
    by_length, problems = load_teststrings(distribution.text_of(root, list_rel), list_rel, _ledger_count(root, "ipa_teststrings"))
    if problems:
        return problems
    for item in scan_entries(root):
        for length in _windows(normalize_teststring_text(item.text), by_length):
            for line in teststring_lines(item.text, length, by_length[length]) or [0]:
                problems.append(distribution.violation(item.rel, line, "teststrings.quote",
                                                       "ウェブ健康診断の検査文字列（長さ %d）の引用。検査文字列は引用しない（平文は出さない）" % length))
    return problems


# ---- plugin.json と名前と台帳 ----

def _names(root):
    commands, skills, agents = set(), set(), set()
    for item in distribution.snapshot(root):
        parts = item.rel.split("/")
        if len(parts) == 2 and parts[0] == "commands" and parts[1].endswith(".md"):
            commands.add(parts[1][: -len(".md")])
        elif len(parts) == 3 and parts[0] == "skills" and parts[2] == "SKILL.md":
            skills.add(parts[1])
        elif len(parts) == 2 and parts[0] == "agents" and parts[1].endswith(".md"):
            agents.add(parts[1][: -len(".md")])
    return commands, skills, agents


def _check_codex_manifest(root, claude):
    """Codex のマニフェストの違反（Codex のマニフェストも Codex のフックの設定も無ければ空）。claude は Claude Code のマニフェスト（辞書か None）"""
    text = distribution.text_of(root, CODEX_MANIFEST)
    adapter = distribution.entry(root, CODEX_HOOKS_ADAPTER) is not None
    if text is None:
        if adapter:
            return [distribution.violation(CODEX_HOOKS_ADAPTER, 0, "manifest.hooks",
                                           "%s があるのに %s が無い（Codex のフックの設定がマニフェストから指されず、登録されない）"
                                           % (CODEX_HOOKS_ADAPTER, CODEX_MANIFEST))]
        return []
    try:
        manifest = json.loads(text)
    except ValueError:
        manifest = None
    if not isinstance(manifest, dict):
        return [distribution.violation(CODEX_MANIFEST, 0, "manifest.json", "Codex の plugin.json が JSON の辞書でない")]
    problems = []
    for key in sorted(manifest):
        if key in ("mcpServers", "lspServers"):
            problems.append(distribution.violation(CODEX_MANIFEST, 0, "manifest.mcp", "Codex の plugin.json に %s を置かない" % key))
        elif key not in CODEX_MANIFEST_KEYS:
            problems.append(distribution.violation(CODEX_MANIFEST, 0, "manifest.key",
                                                   "Codex の plugin.json の鍵 %s は決まった集合の外（dependencies と allowCrossMarketplaceDependenciesOn は"
                                                   "写さない）" % key))
    if manifest.get("name") != PLUGIN_NAME:
        problems.append(distribution.violation(CODEX_MANIFEST, 0, "manifest.name", "Codex の plugin.json の name は %s" % PLUGIN_NAME))
    if manifest.get("hooks") != CODEX_MANIFEST_HOOKS:
        problems.append(distribution.violation(CODEX_MANIFEST, 0, "manifest.hooks",
                                               "Codex の plugin.json の hooks は %s（フックの設定を明示する）" % CODEX_MANIFEST_HOOKS))
    elif not adapter:
        problems.append(distribution.violation(CODEX_MANIFEST, 0, "manifest.hooks", "Codex の plugin.json の hooks が指す %s が無い" % CODEX_HOOKS_ADAPTER))
    if manifest.get("license") != CODEX_LICENSE:
        problems.append(distribution.violation(CODEX_MANIFEST, 0, "manifest.codex", "Codex の plugin.json の license は %s" % CODEX_LICENSE))
    if manifest.get("skills") != CODEX_SKILLS:
        problems.append(distribution.violation(CODEX_MANIFEST, 0, "manifest.codex",
                                               "Codex の plugin.json の skills は %s（文字列。共通のスキルをすべて公開する）" % CODEX_SKILLS))
    version = manifest.get("version")
    if not isinstance(version, str) or claude is None or claude.get("version") != version:
        problems.append(distribution.violation(CODEX_MANIFEST, 0, "manifest.codex",
                                               "Codex の plugin.json の version が Claude Code の plugin.json の version と同じでない"))
    if not _text_value(manifest.get("description")):
        problems.append(distribution.violation(CODEX_MANIFEST, 0, "manifest.codex",
                                               "Codex の plugin.json の description は空でない文字列（一覧に出る説明）"))
    interface = manifest.get("interface")
    if interface is not None and (not isinstance(interface, dict) or not set(interface) <= set(CODEX_INTERFACE_KEYS)):
        problems.append(distribution.violation(CODEX_MANIFEST, 0, "manifest.codex",
                                               "Codex の plugin.json の interface は %s の鍵だけの辞書" % "・".join(CODEX_INTERFACE_KEYS)))
    elif interface is not None:
        for key in CODEX_INTERFACE_TEXT_KEYS:
            if key in interface and not _text_value(interface[key]):
                problems.append(distribution.violation(CODEX_MANIFEST, 0, "manifest.codex",
                                                       "Codex の plugin.json の interface の %s は空でない文字列" % key))
        prompts = interface.get("defaultPrompt")
        if "defaultPrompt" in interface and not (isinstance(prompts, list) and prompts and all(_text_value(item) for item in prompts)):
            problems.append(distribution.violation(CODEX_MANIFEST, 0, "manifest.codex",
                                                   "Codex の plugin.json の interface の defaultPrompt は空でない文字列の空でない並び"))
    return problems


def _text_value(value):
    """空白だけでない文字列か"""
    return isinstance(value, str) and bool(value.strip())


def check_manifest(root=None):
    root = distribution.pin(root)
    problems = []
    text = distribution.text_of(root, MANIFEST)
    try:
        manifest = json.loads(text) if text is not None else None
    except ValueError:
        manifest = None
    if not isinstance(manifest, dict):
        problems.append(distribution.violation(MANIFEST, 0, "manifest.json", "plugin.json が無いか JSON の辞書でない"))
    else:
        for key in sorted(manifest):
            if key in ("mcpServers", "lspServers"):
                problems.append(distribution.violation(MANIFEST, 0, "manifest.mcp", "plugin.json に %s を置かない" % key))
            elif key not in MANIFEST_KEYS:
                problems.append(distribution.violation(MANIFEST, 0, "manifest.key", "plugin.json の鍵 %s は決まった集合の外" % key))
        if manifest.get("name") != PLUGIN_NAME:
            problems.append(distribution.violation(MANIFEST, 0, "manifest.name", "plugin.json の name は %s" % PLUGIN_NAME))
        if manifest.get("hooks") != MANIFEST_HOOKS:
            problems.append(distribution.violation(MANIFEST, 0, "manifest.hooks",
                                                   "plugin.json の hooks は %s（フックの設定を明示する）" % MANIFEST_HOOKS))
        elif distribution.entry(root, HOOKS_ADAPTER) is None:
            problems.append(distribution.violation(MANIFEST, 0, "manifest.hooks", "plugin.json の hooks が指す %s が無い" % HOOKS_ADAPTER))
    problems.extend(_check_codex_manifest(root, manifest if isinstance(manifest, dict) else None))
    for item in distribution.snapshot(root):
        if item.rel.rsplit("/", 1)[-1] == ".mcp.json":
            problems.append(distribution.violation(item.rel, 0, "manifest.mcp", ".mcp.json を同梱しない（MCP の自動起動）"))
    ledger_text = distribution.text_of(root, PROVENANCE)
    try:
        ledger = json.loads(ledger_text) if ledger_text is not None else None
        names = ledger["classc_names"]
        classc = set(names["skills"]) | set(names["commands"])
    except (TypeError, ValueError, KeyError):
        return problems + [distribution.violation(PROVENANCE, 0, "manifest.classc", "出典台帳の分類 C の名前の一覧を読めない（fail-closed）")]
    if not classc:
        problems.append(distribution.violation(PROVENANCE, 0, "manifest.classc", "分類 C の名前の一覧が空（fail-closed）"))
    commands, skills, agents = _names(root)
    for kind, found in (("コマンド", commands), ("スキル", skills), ("エージェント", agents)):
        for name in sorted(found & classc):
            problems.append(distribution.violation(PROVENANCE, 0, "manifest.classc", "%s の名前 %s が分類 C の名前の一覧にある" % (kind, name)))
    for entry in ledger.get("entries") or []:
        classes = entry.get("class") if isinstance(entry.get("class"), list) else [entry.get("class")]
        parts = [source.get("part_class") for source in entry.get("sources") or [] if isinstance(source, dict)]
        if "C" in classes or "C" in parts:
            problems.append(distribution.violation(PROVENANCE, 0, "manifest.classc_row", "出典台帳の行 %s に分類 C がある（C は台帳の行にしない）" % entry.get("id")))
    for row in ledger.get("items") or []:
        if row.get("class") == "C":
            problems.append(distribution.violation(PROVENANCE, 0, "manifest.classc_row", "出典台帳の項目の行 %s が分類 C" % row.get("id")))
    return problems
