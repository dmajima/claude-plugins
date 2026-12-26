# Case 02: 2 つのカタログに登録する

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`dev-toolkit` を Claude Code と Codex のカタログに登録して」 |
| 引数 | `--add-plugin dev-toolkit --target claude-code,codex` |
| 既存状態 | 新構成。`dev-toolkit` は `create` で作られ、`build` と `validate` に合格している。2 つのカタログはあり、`dev-toolkit` は載っていない。README は共通の表 |

## 期待動作

### Phase 1: 状態を確かめる

- 台帳の状態が「新規」で、正しい参照先は `./distributions/<対象>/dev-toolkit` だと判断する
- 同じ名前の項目が、どちらのカタログにも無いことを確かめる

### Phase 2: プレビューから適用へ進む

- `register` を `--apply` なしで動かし、変わるのが 2 つのカタログと `README.md` の 3 つだけであることを示す
- 同じ引数に `--apply` を足す

### Phase 3: 確かめる

- `check.mjs` に合格する
- Copilot CLI のカタログ、`sources/`、`distributions/` が変わっていない
- 版がカタログに書かれておらず、README の版が `core/plugin.json` と同じである

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変更ファイル | 2 つのカタログと `README.md` |
| 一覧の行 | 1 行。2 つのホストの導入のコマンドが入り、備考は `—` |
| 報告 | 変わった行、検査の結果、公開はしていないこと |
| 終了状態 | 成功 |

## 分岐の根拠

`--add-plugin` があり、名前がどのカタログにも無く、旧構成も残っていない。

## 関連ケース

- [case-05](case-05_duplicate_blocked.md)（既に載っている場合）
- [case-12](case-12_imported_source_kept.md)（旧構成が残っている場合）
