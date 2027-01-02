"""配布物の Python の関数を順に呼び、結果を JSON で返す。期待値は、呼び出す側（../convert-doc.test.mjs）に置く。

使い方: python -I -B probe.py <配布物の scripts/>  （標準入力に [["convert-html/convert.py", "minify_css", ["a {}"]], …]）
"""
import sys
sys.stdin.reconfigure(encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
import json
import runpy
from pathlib import Path

modules = {}
results = []
for file, function, arguments in json.load(sys.stdin):
    if file not in modules:
        modules[file] = runpy.run_path(str(Path(sys.argv[1]) / file))
    value = modules[file][function](*arguments)
    results.append(str(value) if isinstance(value, Path) else value)
print(json.dumps(results, ensure_ascii=False))
