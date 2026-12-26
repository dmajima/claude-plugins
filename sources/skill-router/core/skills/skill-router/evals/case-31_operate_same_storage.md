# case-31 operate same storage

Claude Code が操作に渡さない変数に頼らず、操作がフックと同じ保存先と索引を見ることを確認する正例。プロジェクトの下のフォルダからの操作も含む。

## 入力

| 項目 | 内容 |
|-----|------|
| 起動フレーズ | "skill-router の索引の件数と、直近の推奨の内訳を教えて" |
| 既存状態 | Claude Code に、カタログ（市場の名前は英数字・`-`・`_` だけ）から導入してある / 推薦が 1 度以上動いた / `CLAUDE_PLUGIN_DATA` と `CLAUDE_PROJECT_DIR` は、操作には渡されない / 作業ディレクトリは、プロジェクトの下のフォルダ |
| モード | 対話 |

## トリガープロンプト

```text
skill-router の索引の件数と、直近の推奨の内訳を教えて
```

## 期待動作

| Phase | 動作 |
|-------|------|
| 1 | `node "$TOOL" claude router-status` を実行する |
| 2 | 操作のスクリプトが、自分の導入先（`<設定フォルダ>/plugins/cache/<市場>/skill-router/<版>/`）から、`<設定フォルダ>/plugins/data/skill-router-<市場>/` を `<base>` とする |
| 3 | 作業ディレクトリから上へ順に探し、索引のあるいちばん近いフォルダを見る。その場所を `project` に出す |
| 4 | `project` が開いているプロジェクトであることを確かめ、`base`・件数・直近の判定の内訳を示す |

## 期待出力

| ケース | 結果 |
|-------|------|
| 上の状態 | フックが作った索引の件数と、フックが残した判定の内訳が出る |
| 同じ場所で `router-rebuild` | フックが使う索引が新しくなる。別の索引は増えない |
| 親のフォルダを前に開いたことがあり、開いているプロジェクトには、まだ索引が無い（止めたまま開いて、再開したときなど） | `project` が親のフォルダになる。`router-rebuild` で、親とプロジェクトの両方ができ、次の入力から推薦が戻る |
| Git のルートより上や、リポジトリの途中のフォルダを開いていて、まだ索引が無い | `router-rebuild` の後も `project` が違う。`CLAUDE_PROJECT_DIR` に開いているフォルダを入れて、操作をやり直す |
| `CLAUDE_PLUGIN_DATA` に、別のプラグインの領域などの値が残っている | 使わない。導入先から求めた場所を見る |
| 市場の名前に記号がある、`--plugin-dir` で試している、領域がまだ無い | 推測しない。リポジトリの中 → 設定フォルダの順に探す。`base` が `plugins/data/` の下でないので、フックと違う場所を見ていることを伝える |
| Codex | 操作もフックも、`CODEX_HOME` の下の同じ場所を見る |
| 副作用 | 開いたリポジトリに何も書かない |

## 分岐の根拠

`scripts/lib/places.mjs` の `installedData()` と、`scripts/routing/index_store.py` の `find_project()`・`projects_to_build()`。別の場所を見ると、示した設定ファイルを直しても推薦に効かず、停止の印だけが別の場所に残る。

## 関連ケース

- `case-02_status` — 状態の確認
- `case-01_rebuild` — 索引の再構築
- `case-28_storage_not_ignored` — 保存先が使えないとき

## 備考

- 自動の試験は `tests/v100/plugins/skill-router/` の `router.test.mjs` と `places.test.mjs`
