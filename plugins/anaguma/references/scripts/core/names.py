# 本プラグインの名前と、名前から組み立てる綴り（Python のコードの値としては、ここ 1 か所だけに名前を書く）
# 表示の文の接頭辞・スキルとエージェントの名前空間・コマンドの綴り・状態の置き場所・対象の側の提案ファイルのフォルダ・通信の製品名
# （User-Agent と robots.txt の照合）は、ここの PLUGIN_NAME から組み立てる。plugin.json の name・シェルの各ファイルの先頭の変数・
# フックの設定と入口のスクリプト・許可名・固定文・文書の綴りとの一致は checks/naming.py が確かめる
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

PLUGIN_NAME = "anaguma"

# 表示の文の接頭辞（フックの理由文・標準エラーの 1 行・固定文の FT-SF1 と FT-SF2 の頭）
DISPLAY_PREFIX = PLUGIN_NAME + ": "
# スキルとエージェントの名前空間（Skill と Agent の照合・packet の subagent_type）
NAMESPACE = PLUGIN_NAME + ":"
# コマンドの綴りの頭（/<名前>:audit など）
COMMAND_PREFIX = "/" + NAMESPACE
# 状態の置き場所（ホーム側の基点と、作業ディレクトリのリポジトリの側の基点。ホームかリポジトリのルートからの相対）
DATA_ROOT_RELATIVE = (".claude", ".local", "plugins", PLUGIN_NAME)
DATA_ROOT_SLASH = "/".join(DATA_ROOT_RELATIVE)
# 利用者が見る成果物（報告書と承諾）の置き場所（対象のリポジトリのルートか、ホームからの相対。決め方は core/outputs.py）
OUTPUT_ROOT_RELATIVE = (".agent", ".local", "plugins", PLUGIN_NAME)
OUTPUT_ROOT_SLASH = "/".join(OUTPUT_ROOT_RELATIVE)
# 対象の側の受容・誤検知の提案ファイルのフォルダ（対象のルートの直下。読み取りだけ）
PROPOSAL_DIR = "." + PLUGIN_NAME
# 通信の製品名: 依存の照会と送信路の User-Agent の製品名・参照資料の点検の製品名。robots.txt の user-agent の群は、この 2 つの
# どちらかの名前で照合する（大文字と小文字を区別しない）
PRODUCT = PLUGIN_NAME
REFRESH_PRODUCT = PLUGIN_NAME + "-refresh"
ROBOTS_TOKENS = (REFRESH_PRODUCT, PRODUCT)
# User-Agent に添えるリポジトリの URL（利用者の連絡先などの個人の情報は入れない）
REPOSITORY_URL = "https://github.com/dmajima/claude-plugins"


def in_output_root(parts):
    """パスの部分の並びが、成果物の置き場所（OUTPUT_ROOT_RELATIVE）そのものか、その下か。どの深さでも見る（対象の中に、別に診断した
    リポジトリが入れ子になっていることがある）。大文字小文字の違う綴りも同じ場所とみなす"""
    folded = [part.casefold() for part in parts]
    size = len(OUTPUT_ROOT_RELATIVE)
    return any(tuple(folded[start : start + size]) == OUTPUT_ROOT_RELATIVE for start in range(len(folded) - size + 1))


# 在庫（B15）が見つけた、対象の中の置き場所の一覧（作業フォルダの tmp/ に書く。フックが、glob つきの検索がそこへ降りるかを見る）
OWN_PLACES_FILE, OWN_PLACES_SCHEMA = "own-places.json", "bb.own-places/1"


def command(name):
    """コマンドの綴り（/<名前>:<name>）"""
    return COMMAND_PREFIX + name


def qualified(name):
    """スキル・エージェントの名前空間つきの名前（<名前>:<name>）"""
    return NAMESPACE + name
