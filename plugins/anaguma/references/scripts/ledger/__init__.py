# 指摘台帳（ledger）。台帳のファイルに書くのは ledger/ledger.py だけ（08-impl-contracts の 2.2・SC-11・INV-16）
# 指紋・状態の写像・重大度・受容・網羅の閉包・NSM は純粋な部品として同じフォルダに置く
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")
