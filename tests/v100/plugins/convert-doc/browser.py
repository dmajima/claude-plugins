"""変換した結果を、端末にある Chromium 系のブラウザで開き、見えたことを JSON で返す。通信はさせない。期待値は置かない。

使い方: python -I -B browser.py <ブラウザの実行ファイル>  （標準入力に {"css": ["a {}", …], "html": "<HTML の絶対パス>"}）
"""
import sys
sys.stdin.reconfigure(encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

RULES = """css => {
  const style = document.createElement('style')
  style.textContent = css
  document.head.append(style)
  const rules = [...style.sheet.cssRules].map(rule => rule.cssText)
  style.remove()
  return rules
}"""

given = json.load(sys.stdin)
seen = {}
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=sys.argv[1])
    context = browser.new_context(offline=True, viewport={"width": 1400, "height": 900})
    page = context.new_page()
    seen["rules"] = [page.evaluate(RULES, css) for css in given["css"]]
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(Path(given["html"]).as_uri())
    seen["title"] = page.title()
    seen["text"] = page.inner_text("#main-content")
    collapsed = lambda: page.evaluate("document.getElementById('toc-sidebar').classList.contains('toc-collapsed')")
    overlay = lambda: page.evaluate("getComputedStyle(document.getElementById('lb-overlay')).display")
    seen["toc"] = [collapsed()]
    page.click("#toc-toggle-btn")
    seen["toc"].append(collapsed())
    seen["lightbox"] = [overlay()]
    page.click(".article-body img")
    seen["lightbox"].append(overlay())
    page.keyboard.press("Escape")
    seen["lightbox"].append(overlay())
    seen["errors"] = errors
    browser.close()
print(json.dumps(seen, ensure_ascii=False))
