# 対象の不変（tree_guard）と git の読み取り専用の呼び出し（git_ro）
# core だけを import する（core から tree は import しない）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")
