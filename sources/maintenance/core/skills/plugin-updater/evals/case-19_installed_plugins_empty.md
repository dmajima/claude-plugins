# Case 19: installed_plugins.json の plugins が空オブジェクト

## 入力

Claude Code 側の合成設定を使う。Codex 側では [公式 CLI の対象判定](../../../../../../client-adapters/codex/maintenance/host.md) に従い、他ホストの実データを読まない。

| 項目 | 値 |
|-----|---|
| 起動経路 | `/update-all` |
| コマンドから委譲される `mode` | `normal` |
| コマンドから委譲される `target` | `all` |
| `installed_plugins.json` の内容 | `{"version": 2, "plugins": {}}` |
| 既存状態 | User の `enabledPlugins` に 2 件あるが、導入記録には全スコープで 0 件。 |

## 期待動作

### Phase A-0-1: 引数バリデーション
- `target` を `all` と確定

### Phase A-0-2: CLI 存在チェック
- 通常通り通過

### Phase A: 対象収集
- `claude plugin marketplace list` でマーケットプレイス列挙
- User の有効な登録 2 件を抽出。projectPath がないため案件別設定は探索しない。

### Phase A-3: スコープ真値判定
- `installed_plugins.json` の `plugins` が `{}` のため、交差集合が空集合
- User の 2 件とも Skipped（未インストール）。

### Phase B: マーケットプレイス更新
- マーケットプレイスを通常通り更新

### Phase C: User スコープ更新
- 対象なし。変更系 CLI 呼び出しなし

### Phase D: Project スコープ更新
- 対象なし。変更系 CLI 呼び出しなし

### Phase E: Local スコープ更新
- 対象なし（同上）。変更系 CLI 呼び出しなし

### Phase F: 結果報告
- F-1 サマリ: User の Skipped 件数を表示（「未インストール」区分）
- F-3 詳細テーブル: 各エントリの備考列に `installed_plugins.json に該当エントリがありません`（output-formats.md F-3 定型文）
- F-4 次のアクション: **Skipped（未インストール）が 1 件以上** の旨のメッセージ（「該当エントリを enabledPlugins から除外するか、claude plugin install <plugin>@<marketplace> でインストールしてください」）を出力

### Phase G: 失敗対応
- マーケットプレイスの Failed 件数に応じて発火（Project / Local の Skipped はリトライ対象外）

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 変更系 CLI 呼び出し | 承認済みの MP 一括更新 1 回のみ |
| Project / Local の変更系 CLI 呼び出し | なし（全 Skipped） |
| F-3 備考列 | `installed_plugins.json に該当エントリがありません`（User 全 2 件） |
| F-4 アクション | 「該当エントリを enabledPlugins から除外するか、claude plugin install でインストールしてください」を含む |
| 終了状態 | MP が成功なら exit 0 |

## 分岐の根拠

このケースが分岐するトリガーは `installed_plugins.json` の `plugins` が空オブジェクト `{}` であることである。`enabledPlugins` にエントリが存在しても `installed_plugins.json` との交差集合が空集合となり、User スコープの全エントリが `Skipped（未インストール）` となる（output-formats.md F-3「Skipped 区分定型文」の `未インストール` 分岐）。

`case-15_a3_installed_plugins_oversize.md` が `installed_plugins.json` の物理的異常（サイズ超過・version 非対応）に起因する見送りを扱うのに対し、本ケースは構造的に正常だが `plugins` が空というデータ上の異常を対象とする。

## 関連ケース

- `case-15_a3_installed_plugins_oversize.md`（installed_plugins.json の物理的異常 → A-3 スキップ + 見送り）
- `case-17_target_all_projectpath_missing.md`（projectPath ディレクトリ不在による Skipped）
- output-formats.md F-3 Skipped 区分定型文（`未インストール`）
- output-formats.md F-4 次のアクション提示（Skipped（未インストール）のメッセージ）
- ADR-PU-009: installed_plugins.json をスコープ判定 SSOT として採用
