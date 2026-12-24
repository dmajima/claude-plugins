# 報告書の文の部品と、Markdown への書き出し
# - 部品（Text・Field・Prose・Code・Links）は書式を持たない。文は伏せる前の文のままで、書き出す側が必ず伏せて記号を逃がす
#   （Markdown は下の markdown、HTML は report_html）
# - 部品は namedtuple（同じ文の部品は等しいので、同じ文の重ね書きを見つけられる）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import collections

from report import mask, outline

Text = collections.namedtuple("Text", "text")  # 1 つの文
Field = collections.namedtuple("Field", "label text")  # 見出しと 1 つの文
Prose = collections.namedtuple("Prose", "label text")  # 見出しと、エージェント・利用者の複数行の文
# 見出しと、コード・差分・逐語の引用（start は、対象のファイルでの初めの行の番号。分からなければ None。HTML だけが使う）
Code = collections.namedtuple("Code", "label text lang start", defaults=(None,))
Links = collections.namedtuple("Links", "label items")  # 見出しと、((表示, URL か None), …)
# 機械の値（プラグインの定数と台帳の ID だけから組み立てた文）。Mark は理由コード、Command は利用者が打つ命令
Mark = collections.namedtuple("Mark", "label text")
Command = collections.namedtuple("Command", "label text")
# 節の組み立て: Para は段落、Heading は小見出し、Table は表（wide は省略しない列の番号）、Entry は 1 件の文とその下の部品
Para = collections.namedtuple("Para", "text")
Heading = collections.namedtuple("Heading", "text")
Table = collections.namedtuple("Table", "head rows wide")
Entry = collections.namedtuple("Entry", "text items")
# 報告書の中の章か節を指す文: 前の文・章か節の id・後ろの文（指す名前は report/outline.py から作る。HTML ではその場所へのリンクになる）
See = collections.namedtuple("See", "text place after")
# 部品のまとまり。ids は、その部品がどの指摘（ID）のものか（該当箇所の指摘のすべてに共通なら空）
Block = collections.namedtuple("Block", "ids items")


# HTML だけに出す補助のリンク（値の横に置く、計算機や一覧のページ）。Markdown では行が長くなるので出さない
AID_CVSS = "FIRST の計算機で開く"
AID_KEV = "CISA の一覧"
AID_EPSS = "FIRST の説明"
AIDS = frozenset((AID_CVSS, AID_KEV, AID_EPSS))


def join_text(items, sep="・"):
    """空でない文だけをつなぐ"""
    return sep.join(item for item in items if item)


def count_of(value):
    """ほかの担当の出力の件数の欄（0 以上の整数でなければ 0。形の違う値から件数を作らない）"""
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0


def dict_of(value):
    """ほかの担当の出力の欄（形が違えば空として扱う。黙って値を作らない）"""
    return value if isinstance(value, dict) else {}


def link_text(shown, url):
    """リンクの 1 件の文（URL があれば後ろに添える。表示が URL と同じなら URL だけ）"""
    if not url:
        return shown
    return url if shown == url else "%s %s" % (shown, url)


def see_text(item):
    """章か節を指す文（See）の全体"""
    return item.text + outline.point(item.place) + item.after


def _joined(items):
    """リンクの並び。URL の後ろは空白で切る（続く文字まで URL として読まれないように）"""
    text, after_url = "", False
    for shown, url in items:
        if shown in AIDS:
            continue
        text += ((" ・" if after_url else "・") if text else "") + mask.inline(link_text(shown, url))
        after_url = bool(url)
    return text


def markdown_blocks(blocks, names):
    """まとまりの並びを Markdown にする。ID のまとまりは、先に「ID（観点か勧告）」の行を置く（names は ID → 観点か勧告）"""
    lines = []
    for block in blocks:
        if block.ids:
            heads = "・".join("%s（%s）" % (finding_id, mask.inline(names.get(finding_id, ""))) for finding_id in block.ids)
            lines += ["", "**%s**" % heads, ""] if lines else ["**%s**" % heads, ""]
        lines += markdown(block.items)
    return lines


def markdown_table(table):
    """表（wide の列と見出しのほかは 1 セル 40 字以内に切る）"""
    lines = ["| %s |" % " | ".join(mask.inline(name) for name in table.head), "|%s" % ("---|" * len(table.head))]
    for row in table.rows:
        cells = [mask.inline(value) if index in table.wide else mask.cell(value) for index, value in enumerate(row)]
        lines.append("| %s |" % " | ".join(cells))
    return lines


def markdown(items, level=3):
    """部品の並びを Markdown にする（小見出しの前と、表と文の間は空行。Entry の下の部品は 1 段下げた箇条）。level は小見出しの # の数"""
    lines = []
    for item in items:
        table = lines and lines[-1].startswith("|")
        if lines and not isinstance(item, Heading) and (table or isinstance(item, Table)) and not lines[-1].startswith("#"):
            lines.append("")
        if isinstance(item, Heading):
            lines += ["", "#" * level + " " + mask.inline(item.text)]
        elif isinstance(item, Para):
            lines += ([""] if lines and lines[-1].startswith(("- ", "  - ")) else []) + [mask.inline(item.text)]
        elif isinstance(item, Table):
            lines += markdown_table(item)
        elif isinstance(item, Entry):
            lines.append("- " + mask.inline(item.text))
            lines += ["  " + line for line in markdown(item.items)]
        elif isinstance(item, Text):
            lines.append("- " + mask.inline(item.text))
        elif isinstance(item, See):
            lines.append("- " + mask.inline(see_text(item)))
        elif isinstance(item, Field):
            lines.append("- %s: %s" % (mask.inline(item.label), mask.inline(item.text)))
        elif isinstance(item, Mark):
            lines.append("- %s: %s" % (mask.inline(item.label), mask.mask(item.text)))
        elif isinstance(item, Command):
            lines.append("- %s: `%s`" % (mask.inline(item.label), mask.mask(item.text)))
        elif isinstance(item, Links):
            lines.append("- %s: %s" % (mask.inline(item.label), _joined(item.items)))
        else:
            lines.append("- %s:" % mask.inline(item.label))
            lines.append(mask.code_block(item.text, getattr(item, "lang", "text")))
    return lines
