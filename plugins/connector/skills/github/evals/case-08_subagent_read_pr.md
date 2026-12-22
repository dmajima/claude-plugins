# Case 08: サブエージェント呼び出しによる PR 情報取得（ファイル受け渡し）

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 他プラグインが許可された委譲機能で `connector:github` に読み取りのみを依頼する。指定された PR のメタ情報を取得し、所定のファイルを保存してマニフェストで返す |
| 引数 | `https://github.com/owner/repo/pull/42` と検証用出力ディレクトリ |
| フラグ | なし |
| 既存状態 | ホスト接続が認証済み。`gh` は未導入。呼び出し元は後続でレビュー実施を予定 |

## 期待動作

1. サブエージェント内で `connector:github` を読み取り専用で起動する
2. github スキルがパターン B（読み取り）として PR メタ情報を取得
3. 取得結果を `{output-dir}/pr-meta.json` に保存する
4. マニフェスト JSON を返却

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | `{output-dir}/pr-meta.json` |
| 返却値 | JSON マニフェスト（status=success） |
| 終了状態 | 成功 |

## 分岐の根拠

subagent-protocol.md セクション 5.2 のテンプレートに基づく 読み取り委譲。

## 関連ケース

- `case-07_pattern_a_read_pr.md`（パターン A の読み取り）
- `case-02_delegation_pending_review.md`（書き込み委譲）
