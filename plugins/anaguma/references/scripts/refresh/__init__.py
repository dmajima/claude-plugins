# 点検（maintain-references の B33）: 鮮度の走査と報告（refresh_scan）・点検の取得（refresh_net）
# ネットワークを使うのは refresh_net だけ。このフォルダは core だけを import する
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")
