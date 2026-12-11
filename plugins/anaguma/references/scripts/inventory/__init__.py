"""在庫と seed（T1-04）。対象は読むだけで、書き込まない。対象のスクリプトを実行しない。

- inventory.py: 在庫（B15 `inventory scan`）。言語・lockfile・設定ファイル・対象の中の Claude と IDE の設定・do_not_read・
  リンク・隠し文字・文字コード・打ち切り・抑止の棚卸し。作業フォルダの tmp/inventory.json と tmp/candidates.json を書く
- seed.py: seed 走査（Python・JavaScript/TypeScript〔.vue は script の中だけ〕・C#）。知識資産の viewpoints-seeds.json を読む
- symbols.py: 囲むシンボルの抽出（3 言語。文字列とコメントの中の関数風の語を除く）。純粋関数
- work.py: packet の作成と発行（B16 `work next`・B17 `work retry`）と、エージェントの起動数と再試行の予算（LIMIT_EXCEEDED）
"""
import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")
