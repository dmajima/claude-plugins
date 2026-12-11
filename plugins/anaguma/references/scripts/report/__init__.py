# 報告書（report）。報告書 2 ファイルの生成（report_render.py）と、報告書・封筒の秘匿（mask.py）
# 依存の向き（08-impl-contracts の 2.2）: report → ledger・core。ledger から report は呼ばない
# entry/dispatch.py は封筒の秘匿の検査に mask.mask_text を読むので、ここで重いモジュールを import しない
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")
