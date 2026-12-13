# 隠し文字の表。表示の上で見えずに、文字の並び・区切り・読み取りを変え得る文字の 1 つの
# 表を、tree/git_ro の has_control_characters（リモートの値と設定の鍵の判定）・tree/tree_guard の表示の置き換え（_shown）・
# report/mask の scrub（報告書の隠し文字の印）が共有する（前は 3 か所で一覧が違い、タグ文字などが表示を通った）
# - 表は 2 つの和: (1) RANGES（制御文字〔改行・タブ・CR を除く。CR は mask が先に LF にする〕・結合書記素の結合子・ハングルの
#   埋め字・Khmer の見えない母音・Mongolian の母音の区切り・幅の無い文字・方向の制御・行と段落の区切り・BOM・タグ文字の範囲。
#   前の report/mask の一覧と同じ。後から、Unicode の既定で無視される文字
#   〔Default_Ignorable_Code_Point〕のうち Cf でない、異体字セレクタ・Mongolian の自由異体字セレクタ・既定で無視される未割り当ての
#   範囲を足した。異体字セレクタは 256 個あり、絵文字などの後ろに人には見えない文を埋める手口に使われる） (2) Unicode の Cf（書式の
#   文字）のすべて（動いている Python の unicodedata で決める。ソフトハイフン・アラビアの数の印・U+206A〜U+206F・U+FFF9〜U+FFFB・
#   音楽の記号の書式の文字なども入る。Cf の範囲は Python の Unicode の版で変わるので、試験は unicodedata.unidata_version を記録する）
# - Python の版によらず同じに当てる: Unicode 13.0（3.9・3.10 の unicodedata）の後に Cf に入った符号位置（CF_ADDED）を RANGES に
#   明示して足す。古い版では未割り当てで Cf の判定を通るため。Cf を見る呼び手は is_format を使う（3.14 の Unicode 16.0 の Cf より
#   狭くならない。3.14 の結果は変わらない）
# - 文字そのものはソースに書かず、符号位置の範囲から実行時に組み立てる
# - 呼び手ごとの違い: has_control_characters はこの表に加えて改行・タブ・CR（Unicode の Cc）も当てる。scrub は改行とタブを残す
#   （CR は先に LF にそろえる）。_shown はこの表に当たる文字と表せない文字（サロゲート）を U+FFFD にする
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import unicodedata

# Unicode 13.0 の後に Cf に入った符号位置（14.0 の Arabic の通貨の印 U+0890〜U+0891 と、15.0 の Egyptian hieroglyph の書式の
# 文字 U+13439〜U+1343F。前者は 3.9・3.10 の unicodedata〔13.0〕で、後者は 3.11 まで〔14.0〕で未割り当て〔Cn〕）。どの版でも
# 3.12 以降〔15.0 以上〕の Cf と同じに当てるために明示する
CF_ADDED = (
    (0x0890, 0x0891),
    (0x13439, 0x1343F),
)

# 前の report/mask の一覧と、後から足した範囲（符号位置の範囲。両端を含む）
RANGES = (
    (0x0000, 0x0008),
    (0x000B, 0x000C),
    (0x000E, 0x001F),
    (0x007F, 0x009F),
    (0x034F, 0x034F),
    (0x061C, 0x061C),
    (0x115F, 0x1160),
    (0x17B4, 0x17B5),
    (0x180E, 0x180E),
    (0x200B, 0x200F),
    (0x2028, 0x202E),
    (0x2060, 0x2069),
    (0x3164, 0x3164),
    (0xFEFF, 0xFEFF),
    (0xFFA0, 0xFFA0),
    (0xE0000, 0xE007F),
    # 異体字セレクタ（U+FE00〜U+FE0F・U+E0100〜U+E01EF）・Mongolian の自由異体字セレクタ（U+180B〜U+180D・U+180F）・
    # 既定で無視される未割り当ての範囲（U+FFF0〜U+FFF8・U+E0080〜U+E0FFF。後者は U+E0100〜U+E01EF を含む）
    (0xFE00, 0xFE0F),
    (0xE0100, 0xE01EF),
    (0x180B, 0x180D),
    (0x180F, 0x180F),
    (0xFFF0, 0xFFF8),
    (0xE0080, 0xE0FFF),
) + CF_ADDED
# 書式の文字の分類（Unicode の Cf はすべて隠し文字に入れる）
CATEGORY = "Cf"

_CODES = frozenset(code for low, high in RANGES for code in range(low, high + 1))
_CF_ADDED_CODES = frozenset(code for low, high in CF_ADDED for code in range(low, high + 1))


def is_hidden(ch):
    """1 文字が隠し文字の表（RANGES か Unicode の Cf）に当たるか"""
    return ord(ch) in _CODES or unicodedata.category(ch) == CATEGORY


def is_format(ch):
    """1 文字が Unicode の書式の文字（Cf）か。動いている Python の unicodedata の Cf に CF_ADDED を足し、Python の版によらない"""
    return unicodedata.category(ch) == CATEGORY or ord(ch) in _CF_ADDED_CODES


def has_hidden(text):
    """文字列に隠し文字の表の文字があるか（文字列でなければ偽）"""
    return isinstance(text, str) and any(is_hidden(ch) for ch in text)
