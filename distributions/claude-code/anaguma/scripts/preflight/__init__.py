# 開始前の検査（B05・B13）。core と tree だけを import する
# - preflight.py: 開始前の検査・開始の関門の判定・保存先の決定・権限モードと版の表示の材料（B05）と B13 の評価のやり直し
# - baseline.py: 対象の設定の基準のハッシュ（改行コード・パス区切り・列挙順を正規化）
# - mode.py: 対話・非対話の判定と B13 の入口
# - client_version.py: claude --version の読み取り（このパッケージで subprocess を使うのはここだけ）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")
