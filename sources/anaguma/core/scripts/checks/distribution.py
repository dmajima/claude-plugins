"""配布物の列挙（lint の共通の土台）と、配布物の形の検査（同梱しない形式・references の行数の上限）。

- 配布物の列挙はこのモジュールの snapshot() だけで行う。プラグインの根から再帰し、__pycache__ のフォルダを除く。
  git は呼ばない（作業ツリーにあるものが配布物）。シンボリックリンクと junction は辿らず、種類 link の要素として返す
- 違反は Violation（パス・行・規則・内容）。パスは根からの相対で「/」区切り、行は 1 始まり（行に結び付かないものは 0）
- check_bundle: PDF・Excel・Word・画像・フォント・圧縮・データとキャッシュ・実行形式を同梱しない。
  拡張子と先頭のバイト列の両方で見て、UTF-8 として読めないファイルとリンクも違反にする
- check_line_limit: references と scripts の文書（md）と、モデルが読むデータ（references の JSON）は 300 行以内。scripts/ のコードと
  試験のデータ（JSON）は対象外
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import collections
import os
import stat

SKIP_DIRS = ("__pycache__",)
SCRIPTS = "scripts/"
REFERENCES = "references/"
REPARSE_POINT = 0x400  # Windows の FILE_ATTRIBUTE_REPARSE_POINT（junction とシンボリックリンク）

# ---- 検査の対象（除外と許可の決め。ここ 1 か所に書き、各検査は下の関数 code_entries・doc_entries・is_test・is_sample で選ぶ）----
# (1) 試験（tests/・hooks/tests/）: 試験のコードは送信路の偽物とスタブ（http.server・ssl）・子プロセス・一時フォルダへの書き込み・
#     __main__ の入口を使う。ただし先頭の UTF-8 と読み込み先の決まりには従う。よって、実行時の閉じ込めの AST の検査（ネットワーク・
#     環境変数・書き込み・使わない呼び出し・subprocess・CLI の注入口・__main__）からは外し、先頭の UTF-8・open の encoding・
#     読み込み先の検査と、テキストの検査（隠し文字・分類 C・検査文字列・秘密と個人情報の形・同梱しない形式）には含める。
#     理由コード・固定文・語・内部の ID の検査（文書の規則）からも外す（試験は、一覧の外の符号や違反の例を書いて、拒否されることを
#     確かめるため。試験の表の欄と試験の名前の番号は、受け入れの基準と試験を結ぶ識別子として働くため）。内部の ID の検査は、
#     置き場所によらず tests という名のフォルダの下をすべて外す（in_tests_folder。試験のファイルは ID を残す）
# (2) 誤検知ベンチの検体（tests/bench/samples/）: 診断の対象の言語（Python・JavaScript・TypeScript・C#）で書いた合成のコード断片で、
#     プラグインのスクリプトではなくデータ（脆弱な書き方を含む）。コードの検査（AST のすべて）から外し、テキストの検査と合成データの
#     検査には含める
# (3) 合成データの対象は試験（検体を含む）と evals とデモ。値の許可（RFC 2606・6761 の予約名・許可台帳・
#     代表の公開アドレス〔試験のファイルだけ〕と電話の形）は、checks/synthetic.py の定数に理由つきで置く。evals とデモは配布物に入らない
#     ので、開発元のリポジトリの試験が、配布物の写しに evals を足した根で同じ検査を回す（has_evals が真の根）
# (4) 共有の部品（scripts/_shared/）: 生成器が入れる、ほかのプラグインと共通のランチャーで、このプラグインの外で保守し、外で試験する。
#     このプラグインのコードの書き方の決まり（シェルの構文・理由コード・名前・索引）の検査から外し、テキストの検査（隠し文字・分類 C・
#     検査文字列・旧い名前・同梱しない形式）には含める
TESTS = ("scripts/tests/", "scripts/hooks/tests/")
SAMPLES = ("scripts/tests/bench/samples/",)
SHARED = ("scripts/_shared/",)

Violation = collections.namedtuple("Violation", "path line rule detail")


class Entry(object):
    """配布物の 1 要素。kind は file か link。text は UTF-8 として読めたときだけ str（BOM は残す）"""

    __slots__ = ("rel", "path", "kind", "data", "text")

    def __init__(self, rel, path, kind, data):
        self.rel = rel
        self.path = path
        self.kind = kind
        self.data = data
        self.text = None
        if data is not None:
            try:
                self.text = data.decode("utf-8")
            except UnicodeDecodeError:
                self.text = None


def plugin_root():
    """プラグインの根（checks → scripts → プラグイン）の実体パス"""
    here = os.path.dirname(os.path.realpath(__file__))
    return os.path.dirname(os.path.dirname(here))


class Pinned(object):
    """走査の結果を固定した根。検査の関数の始めに pin() で作ると、その検査の中の参照で走査を繰り返さない"""

    __slots__ = ("base", "entries", "by_rel")

    def __init__(self, base, entries, by_rel):
        self.base = base
        self.entries = entries
        self.by_rel = by_rel


def resolve(root):
    if isinstance(root, Pinned):
        return root.base
    return os.path.realpath(plugin_root() if root is None else root)


def pin(root=None):
    if isinstance(root, Pinned):
        return root
    entries, by_rel = _load(root)
    return Pinned(resolve(root), entries, by_rel)


def violation(path, line, rule, detail):
    return Violation(path, int(line or 0), rule, detail)


def render(violations):
    """違反の一覧を 1 件 1 行の文字列にする（試験の失敗の表示に使う。空なら空文字列）"""
    return "\n".join("%s:%d: [%s] %s" % (item.path, item.line, item.rule, item.detail) for item in sorted(violations))


def line_of(text, index):
    """text の index の位置の行番号（1 始まり）"""
    return text.count("\n", 0, max(0, index)) + 1


def is_test(rel):
    return rel.startswith(TESTS)


def is_sample(rel):
    return rel.startswith(SAMPLES)


def is_shared(rel):
    """共有の部品か（上の (4)）"""
    return rel.startswith(SHARED)


def has_evals(root=None):
    """evals を持つ根か（配布物は持たない。上の (3)）"""
    return any(item.rel.startswith("skills/") and item.rel.split("/")[2:3] == ["evals"] for item in snapshot(root))


def in_tests_folder(rel):
    """置き場所によらず tests という名のフォルダの下か（上の (1) の内部の ID の検査が使う）"""
    return is_test(rel) or "tests" in rel.split("/")[:-1]


def is_link(st):
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & REPARSE_POINT)


def _walk(base, rel_dir, found):
    # scandir は Windows でフォルダの一覧と同時に属性を返す（要素ごとの lstat を呼ばない）
    try:
        with os.scandir(os.path.join(base, *rel_dir.split("/")) if rel_dir else base) as listing:
            items = sorted(listing, key=lambda item: item.name)
    except OSError:
        return
    for item in items:
        rel = rel_dir + "/" + item.name if rel_dir else item.name
        try:
            st = item.stat(follow_symlinks=False)
        except OSError:
            continue
        if is_link(st):
            found.append((rel, item.path, "link", 0, 0))
        elif stat.S_ISDIR(st.st_mode):
            if item.name not in SKIP_DIRS:
                _walk(base, rel, found)
        elif stat.S_ISREG(st.st_mode):
            found.append((rel, item.path, "file", st.st_size, st.st_mtime_ns))


_MEMO = {}


def _load(root):
    """(要素の一覧, 相対パス → 要素)。同じ根で中身の大きさと時刻が変わらなければ前に読んだものを返す"""
    if isinstance(root, Pinned):
        return root.entries, root.by_rel
    base = resolve(root)
    found = []
    _walk(base, "", found)
    key = tuple((rel, kind, size, mtime) for rel, _full, kind, size, mtime in found)
    cached = _MEMO.get(base)
    if cached is not None and cached[0] == key:
        return cached[1], cached[2]
    entries = []
    for rel, full, kind, _size, _mtime in found:
        data = None
        if kind == "file":
            try:
                with open(full, "rb") as handle:
                    data = handle.read()
            except OSError:
                data = None
        entries.append(Entry(rel, full, kind, data))
    entries = tuple(entries)
    by_rel = dict((item.rel, item) for item in entries)
    _MEMO[base] = (key, entries, by_rel)
    return entries, by_rel


def snapshot(root=None):
    """配布物の要素の一覧（相対パスの辞書順）"""
    return _load(root)[0]


def index(root=None):
    """相対パス → 要素の辞書（同じ検査の中で何度も引くときに、走査を 1 回にする）"""
    return _load(root)[1]


def entry(root, rel):
    """相対パスの要素（無ければ None）"""
    return index(root).get(rel)


def text_of(root, rel):
    item = entry(root, rel)
    return None if item is None else item.text


def text_entries(root=None, prefixes=None, suffixes=None, exclude=None):
    """UTF-8 として読めるファイルのうち、prefixes のどれかで始まり suffixes のどれかで終わり、exclude のどれでも始まらないもの"""
    result = []
    for item in snapshot(root):
        if item.kind != "file" or item.text is None:
            continue
        if prefixes is not None and not item.rel.startswith(tuple(prefixes)):
            continue
        if suffixes is not None and not item.rel.endswith(tuple(suffixes)):
            continue
        if exclude is not None and item.rel.startswith(tuple(exclude)):
            continue
        result.append(item)
    return result


def code_entries(root=None, runtime=False):
    """Python の検査の対象（scripts の .py。検体を除く）。runtime が真なら試験も除く（実行時の閉じ込めの検査。上の (1)(2)）"""
    exclude = SAMPLES + (TESTS if runtime else ())
    return text_entries(root, prefixes=(SCRIPTS,), suffixes=(".py",), exclude=exclude)


def doc_entries(root=None, suffixes=None, exclude=()):
    """文書の規則の検査の対象（試験を除く。上の (1)）。exclude は検査ごとに足す除外"""
    return text_entries(root, suffixes=suffixes, exclude=TESTS + tuple(exclude))


def is_synthetic_target(rel):
    """合成データの検査の対象（試験〔検体を含む〕・evals・デモ。上の (3)）"""
    if is_test(rel):
        return True
    parts = rel.split("/")
    return len(parts) >= 3 and parts[0] == "skills" and parts[2] == "evals"


# ---- 同梱しない形式 ----

FORBIDDEN_EXTENSIONS = {
    "文書（PDF・Office・リッチテキスト）": (".pdf", ".doc", ".docx", ".docm", ".dot", ".dotx", ".odt", ".rtf",
                                     ".xls", ".xlsx", ".xlsm", ".xlsb", ".xlt", ".xltx", ".ods", ".csv",
                                     ".ppt", ".pptx", ".pptm", ".odp", ".pages", ".numbers", ".key"),
    "画像": (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".webp", ".ico", ".svg", ".heic", ".avif", ".psd", ".ai", ".eps"),
    "フォント": (".ttf", ".otf", ".woff", ".woff2", ".eot", ".fon", ".pfb", ".pfm"),
    "圧縮・パッケージ": (".zip", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar", ".jar", ".war", ".whl", ".egg", ".nupkg", ".cab", ".iso"),
    "データ・キャッシュ": (".db", ".sqlite", ".sqlite3", ".pkl", ".pickle", ".npy", ".npz", ".parquet", ".feather", ".h5", ".hdf5", ".dat", ".bin"),
    "実行形式・中間コード": (".pyc", ".pyo", ".pyd", ".so", ".dll", ".dylib", ".exe", ".msi", ".class", ".o", ".a", ".lib"),
}
# OS の付帯ファイル（.mcp.json は MCP の自動起動として classc.check_manifest が見る）
FORBIDDEN_NAMES = (".DS_Store", "Thumbs.db", "desktop.ini")
# 先頭のバイト列（拡張子を変えて同梱したものも見つける）
SIGNATURES = (
    (b"%PDF-", "PDF"),
    (b"PK\x03\x04", "ZIP 形式（Office 文書・圧縮）"),
    (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "OLE 形式（旧 Office 文書）"),
    (b"\x89PNG\r\n\x1a\n", "PNG"),
    (b"GIF87a", "GIF"),
    (b"GIF89a", "GIF"),
    (b"\xff\xd8\xff", "JPEG"),
    (b"wOFF", "WOFF"),
    (b"wOF2", "WOFF2"),
    (b"\x00\x01\x00\x00\x00", "TrueType"),
    (b"OTTO", "OpenType"),
    (b"\x1f\x8b", "gzip"),
    (b"7z\xbc\xaf\x27\x1c", "7z"),
    (b"Rar!\x1a\x07", "RAR"),
    (b"SQLite format 3\x00", "SQLite"),
    (b"MZ", "Windows の実行形式"),
    (b"\x7fELF", "ELF"),
)


def _forbidden_extension(rel):
    lower = rel.lower()
    for label, extensions in FORBIDDEN_EXTENSIONS.items():
        if lower.endswith(extensions):
            return label
    return None


def check_bundle(root=None):
    """同梱しない形式の違反（拡張子・先頭のバイト列・UTF-8 でない・リンク）"""
    root = pin(root)
    problems = []
    for item in snapshot(root):
        name = item.rel.rsplit("/", 1)[-1]
        if item.kind == "link":
            problems.append(violation(item.rel, 0, "bundle.link", "シンボリックリンクか junction は同梱しない（実体のファイルを置く）"))
            continue
        label = _forbidden_extension(item.rel)
        if label is not None:
            problems.append(violation(item.rel, 0, "bundle.extension", "同梱しない形式（%s）。参照は URL と要約にする" % label))
            continue
        if name in FORBIDDEN_NAMES:
            problems.append(violation(item.rel, 0, "bundle.name", "同梱しないファイル（OS の付帯ファイル）"))
            continue
        data = item.data or b""
        for magic, kind in SIGNATURES:
            # 印字できる ASCII だけの署名（MZ・OTTO など）は、UTF-8 のテキストの書き出しと見分けられないので、テキストでないときだけ見る
            if item.text is not None and all(32 <= code < 127 for code in bytearray(magic)):
                continue
            if data.startswith(magic):
                problems.append(violation(item.rel, 0, "bundle.signature", "先頭のバイト列が %s の形（拡張子を変えた同梱）" % kind))
                break
        else:
            if item.data is None:
                problems.append(violation(item.rel, 0, "bundle.unreadable", "読めないファイル"))
            elif item.text is None:
                problems.append(violation(item.rel, 0, "bundle.not_utf8", "UTF-8 のテキストでない（バイナリか別の文字コード）"))
    return problems


# ---- references の行数の上限 ----

LINE_LIMIT = 300
LINE_SCOPE_SUFFIXES = (".md", ".json")


def in_line_scope(rel):
    """行数の上限の対象: 文書（md）とモデルが読むデータ（JSON）。scripts/ の下は文書（CLAUDE.md・README.md など）だけを見て、
    コード（.py・.sh・.mjs）と試験のデータ（試験の表・ベンチのラベルなどの JSON）は行数で縛らない"""
    if not rel.endswith(LINE_SCOPE_SUFFIXES):
        return False
    if rel.startswith(SCRIPTS):
        return rel.endswith(".md")
    if rel.startswith(REFERENCES):
        return True
    parts = rel.split("/")
    return len(parts) >= 4 and parts[0] == "skills" and parts[2] == "references"


def count_lines(text):
    if not text:
        return 0
    return text.count("\n") + (0 if text.endswith("\n") else 1)


def check_line_limit(root=None, limit=LINE_LIMIT):
    """references（プラグインとスキルの）の md・JSON と scripts の md で、行数が上限を超えるもの"""
    root = pin(root)
    problems = []
    for item in text_entries(root):
        if not in_line_scope(item.rel):
            continue
        lines = count_lines(item.text)
        if lines > limit:
            problems.append(violation(item.rel, lines, "lines.limit",
                                      "%d 行で上限 %d 行を超える。分けて元と新の双方に相互参照のリンクを入れる（JSON は 1 件を 1 行に詰めてよい）" % (lines, limit)))
    return problems
