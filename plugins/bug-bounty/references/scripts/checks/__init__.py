"""決定論の検査（lint）。配布物の根を受け取り、違反（パス・行・規則）の一覧を返す（08-impl-contracts の 1.1・7.1）。

配布物の列挙は distribution.py の 1 か所だけで行う。各モジュールは git を呼ばず、書き込まず、ネットワークを使わない。
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")
