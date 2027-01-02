# 実行記録（runlog）。連番と前の行の SHA-256 の連鎖
# 実行記録に書くのは runlog/run_log.py だけ。連鎖の部品は指摘台帳（ledger）も使う
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")
