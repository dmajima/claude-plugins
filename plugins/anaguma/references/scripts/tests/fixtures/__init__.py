# 試験の fixture（AC-01 の 4 版のリポジトリ・照会と点検のスナップショット）。test_ で始まるファイルを置かない
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")
