# 報告書の章立て（HTML・詳細・要約の 3 つで、同じ名前の章と節を同じ順に使う）
# - 1 総括（全体の状況・優先対応事項・留意事項）→ 2 診断の概要（対象・方法・評価基準）→ 3 診断結果（件数・指摘一覧・受容と撤回）→
#   4 指摘の詳細 → 5 診断範囲（診断した範囲・していない範囲・項目別の結果）→ 付録（用語・参照資料・免責事項）。要約は、この中の節の
#   抜き出し（DIGEST）。HTML では、章と節の id をページの中の移り先に使う
# - 見出しは名詞にそろえる。番号は章だけに付ける（節に 1.1 と付けると、該当箇所の番号 1-1 と紛らわしいため）
# - 文の中で章か節を指すときは、必ず下の関数で名前を作る（名前だけが古くならないように）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

# (章の id, 番号, 名前, ((節の id, 名前), …))。4 章の節の後ろには、指摘が 1 件ずつ並ぶ
CHAPTERS = (
    ("summary", "1", "総括", (("status", "全体の状況"), ("priority", "優先対応事項"), ("notes", "留意事項"))),
    ("overview", "2", "診断の概要", (("target", "診断対象"), ("method", "診断方法"), ("criteria", "評価基準"))),
    ("index", "3", "診断結果", (("counts", "件数の内訳"), ("list", "指摘一覧"), ("closed", "受容・撤回した指摘"))),
    ("details", "4", "指摘の詳細", (("common", "共通の留意事項"),)),
    ("coverage", "5", "診断範囲", (("covered", "診断した範囲"), ("limits", "診断していない範囲と制約"), ("results", "項目別の結果"))),
    ("appendix", "", "付録", (("terms", "用語"), ("sources", "参照資料"), ("disclaimer", "免責事項"))),
)
DIGEST = ("status", "priority", "notes", "counts", "limits")  # 要約（summary.md）に載せる節（この順）
_CHAPTER_OF = dict((name, chapter[0]) for chapter in CHAPTERS for name, _title in chapter[3])
_TITLES = dict((name, title) for chapter in CHAPTERS for name, title in chapter[3])
_HEADS = dict((chapter[0], (chapter[1] + " " if chapter[1] else "") + chapter[2]) for chapter in CHAPTERS)


def section(name):
    """節の見出し"""
    return _TITLES[name]


def chapter(name):
    """章の見出し（番号と名前）"""
    return _HEADS[name]


def point(name):
    """文の中で章か節を指す言い方（章は「3 診断結果」、節は「5 診断範囲」の「項目別の結果」）"""
    if name in _HEADS:
        return "「%s」" % _HEADS[name]
    return "「%s」の「%s」" % (_HEADS[_CHAPTER_OF[name]], _TITLES[name])
