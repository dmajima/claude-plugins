"""依存の照会（T1-05）。

- lockfile.py: lockfile の 3 形式の解析（B18 `intel lockfiles`）。ネットワークを使わない
- intel_parse.py: 照会結果の解釈（純粋関数）。ネットワークもファイルも使わない
- intel_net.py: OSV・KEV・EPSS への照会とキャッシュ（B19 `intel query`）。このパッケージでネットワークを使うのはここだけ〔INV-39〕
"""
import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")
