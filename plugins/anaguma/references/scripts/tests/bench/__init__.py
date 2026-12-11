# L4 の誤検知ベンチ（検体・ラベル・採点）。test_ で始まるファイルを置かない（採点の試験は tests/ の直下の test_bench_score.py）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")
