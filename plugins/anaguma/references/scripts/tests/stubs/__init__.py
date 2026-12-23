# 試験のスタブ（応答再生スタブ・照会と点検のスナップショットの取得の偽物）。test_ で始まるファイルを置かない
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")
