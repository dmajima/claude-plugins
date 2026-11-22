# 開始前の検査（08-impl-contracts の 2.3・3.2 の B05・B13、T1-07）。core と tree だけを import する（2.2）
# - preflight.py: 開始前の検査・D19 の判定（6.2 の順）・保存先の決定・権限モードと版の表示の材料（B05）と B13 の評価のやり直し
# - baseline.py: 対象の設定の基準のハッシュ（U7・LD-24。改行コード・パス区切り・列挙順を正規化）
# - mode.py: 対話・非対話の判定（LD-12 の (1)・LD-35）と B13 の入口
# - client_version.py: claude --version の読み取り（LD-34。このパッケージで subprocess を使うのはここだけ）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")
