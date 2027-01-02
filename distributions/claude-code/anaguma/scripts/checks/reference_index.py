"""references の直下のフォルダと scripts/ の索引（CLAUDE.md）の検査。

extension-toolkit の claude-md-policy の 2.1（references/ の直下の各フォルダに CLAUDE.md を置き、「目的」「ファイル一覧」「利用ルール」の
節と、子孫のすべてのファイルの相対パスと用途の対応表を持たせる）を配布物に当て、scripts/ にも 1 つの索引として同じ決まりを当てる。照らし方は
extension-toolkit の自動の検査（extension-review の run_checks.py の索引の検査）と同じにして、ファイルを足したときの索引の漏れを自己試験で
見つける。
- 対象は references/ の直下のフォルダと scripts/ の子孫のファイル。README.md と CLAUDE.md は、雛形のフォルダ（template・templates）の中の
  ほかは数えない（索引自身と人向けの説明）。共有の部品（scripts/_shared/）は、外で保守するので数えない。リンクは数えない（同梱しない形式の
  検査が別に違反にする）。__pycache__ は配布物の列挙が除く
- 索引は、そのフォルダの直下の CLAUDE.md。無ければ違反（index.missing）
- 見出し「## 目的」「## 利用ルール」「## ファイル一覧」で始まる節が、空でない中身を持つ（index.section）
- 子孫のファイルの、フォルダからの相対パスが、表の行（「|」を含む行）のどれかのセルに逐語であり（前後が語の文字・「.」・「/」・「-」で
  ない。パスは `…` で囲んで書く）、同じ行にそのパスを含まない空でないセル（用途）がある（index.path・index.purpose）
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import re

from checks import distribution

BASE = distribution.REFERENCES
SCRIPTS_FOLDER = distribution.SCRIPTS.rstrip("/")
INDEX = "CLAUDE.md"
SKIPPED_NAMES = ("README.md", "CLAUDE.md")
TEMPLATE_FOLDERS = ("template", "templates")
SECTIONS = ("目的", "利用ルール", "ファイル一覧")
_HEADING = re.compile(r"(?m)^##[ \t]+([^\n]+)\n")


def indexed_files(root=None):
    """{フォルダ（根からの相対）: [フォルダからの相対パス]}（索引に載せるファイル）"""
    root = distribution.pin(root)
    grouped = {}
    for item in distribution.snapshot(root):
        if item.kind != "file" or distribution.is_shared(item.rel):
            continue
        parts = item.rel.split("/")
        if item.rel.startswith(BASE) and len(parts) > 2:
            parts = ["/".join(parts[:2])] + parts[2:]
        elif parts[0] != SCRIPTS_FOLDER:
            continue
        if parts[-1] in SKIPPED_NAMES and (len(parts) <= 2 or not set(TEMPLATE_FOLDERS).intersection(parts[:-1])):
            continue
        grouped.setdefault(parts[0], []).append("/".join(parts[1:]))
    return grouped


def sections(text):
    """{見出しの文: 中身}（「## 」の見出しごと）"""
    pieces = _HEADING.split(text)
    return dict((title.strip(), body.strip()) for title, body in zip(pieces[1::2], pieces[2::2]))


def table_rows(text):
    """表の行（「|」を含む行）のセルの並び"""
    return [line.strip().strip("|").split("|") for line in text.splitlines() if "|" in line]


def path_pattern(rel):
    return re.compile(r"(?<![\w./-])(?:\./)?" + re.escape(rel) + r"(?![\w./-])")


def check(root=None):
    root = distribution.pin(root)
    problems = []
    for folder, children in sorted(indexed_files(root).items()):
        index_rel = folder + "/" + INDEX
        text = distribution.text_of(root, index_rel)
        if text is None:
            problems.append(distribution.violation(index_rel, 0, "index.missing",
                                                   "%s/ の索引（CLAUDE.md）が無い（子孫のファイルの相対パスと用途を載せる）" % folder))
            continue
        found = sections(text)
        for title in SECTIONS:
            if not any(key.startswith(title) and body for key, body in found.items()):
                problems.append(distribution.violation(index_rel, 0, "index.section", "「## %s」の節が無いか空" % title))
        rows = table_rows(text)
        for rel in sorted(children):
            pattern = path_pattern(rel)
            matches = [row for row in rows if any(pattern.search(cell) for cell in row)]
            if not matches:
                problems.append(distribution.violation(index_rel, 0, "index.path",
                                                       "%s が索引の表に無い（相対パス `%s` と用途の行を足す）" % (folder + "/" + rel, rel)))
            elif not any(any(cell.strip() and not pattern.search(cell) for cell in row) for row in matches):
                problems.append(distribution.violation(index_rel, 0, "index.purpose", "%s の行に用途のセルが無い" % (folder + "/" + rel)))
    return problems
