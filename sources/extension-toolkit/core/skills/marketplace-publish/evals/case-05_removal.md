# Case 05: プラグイン削除（明示確認、ADR-020 委譲）

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | "`legacy-plugin` をマーケットプレイスから削除" |
| 引数 | `legacy-plugin --remove` |
| フラグ | `--remove` |
| 既存状態 | `legacy-plugin` が marketplace.json に登録済 |

## 期待動作

掲載・説明更新・掲載解除だけの例では対象カタログとルート README の該当差分に限定する。新規本体を同時に公開する場合だけ、承認済みの個別ファイルを明記して追加する。既存のステージ済み変更や対象ファイル内の無関係な差分があるときは変更せず停止する。ステージ前とコミット直前に、対象ファイル全体の秘密検査と承認済み差分との一致を確認し、送信前に未送信コミット全体と送信先も再照合する。不一致なら自動解除・コミット・送信を行わない。

### Phase 1: 現状確認

該当エントリを検出。

### Phase 2: marketplace-toolkit への委譲（ADR-020 準拠）

削除操作（`marketplace.json` エントリ削除 + マーケットプレイス README 同期 + 必要に応じてファイル本体削除）は本スキルでは行わない。
ホストのスキル呼び出し機能経由で `marketplace-toolkit` を呼び出し:

```text
marketplace-toolkit --host claude --remove-plugin legacy-plugin
```

`marketplace-toolkit` 側で実行されること（[`../../marketplace-toolkit/evals/case-03_remove_plugin.md`](../../marketplace-toolkit/evals/case-03_remove_plugin.md) 参照）:

- 対象を提示し、掲載と README の該当箇所だけを外すかキャンセルするかを確認する。プラグイン本体を保持し、他ホストの掲載を変更しない。
- 本体の削除は別途明示依頼があり、他ホストへの掲載が残らず、`--also-delete-files` と `--confirm-destructive` の両方を指定した場合に限る。対話時は二重確認する。今回の入力には含まれない。

戻り値（成功/失敗、どの選択で実行されたか）を受け取る。キャンセル時は本スキルでの後続処理を中断。

### Phase 3: 同期確認 + 公開モード確認

| 確認項目 | 動作 |
|---------|------|
| `marketplace.json` から `legacy-plugin` エントリが削除されている | 必須 |
| リポジトリルート `README.md` のテーブルから該当行が削除されている | 必須 |
| ファイル本体削除有無 | `marketplace-toolkit` の戻り値で確認 |

ユーザに「ハンドオフ / フルオート」を選択させる（`質問機能または会話`）。

### Phase 4: コミット範囲

```bash
git add -- .claude-plugin/marketplace.json README.md
git diff --cached --check
git commit -m "Remove plugin: legacy-plugin"
```

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 変更ファイル | `.claude-plugin/marketplace.json`（エントリ削除）+ リポジトリルート `README.md`（テーブル行削除）。`plugins/legacy-plugin/` は保持 |
| 標準出力 | 削除確認結果 + 公開ハンドオフ or フルオート |
| 終了状態 | 確認結果により異なる |

## 分岐の根拠

`--remove` フラグ + 既存エントリあり。
削除操作は ADR-020 に従い `marketplace-toolkit` に委譲し、明示確認・README 同期もそちらで完結する。

## 関連ケース

- `case-04_full_auto.md`（フルオート公開）
- `../../marketplace-toolkit/evals/case-03_remove_plugin.md`（委譲先の詳細フロー）
