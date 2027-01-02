# Case 11: サブエージェント呼び出しによる PR 情報取得（ファイル受け渡し）

## 入力

[認証事前確認](../../../references/credentials-precheck.md) の条件に従う。ストアに関する記載は本人が明示した合成資料を表す。存在と権限だけを模擬し、実ストアや秘密値を読み込まない。断りが無ければ、同資料 4.2 の環境変数は、対象のホスト用に設定済みとする。

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 他プラグイン（deep-code-review）が許可された委譲機能で `connector:azure` に PR 123 のメタ情報の読み取りとファイル・マニフェストの返却を依頼 |
| 引数 | PR URL（`https://tfs.example.local/tfs/…/pullrequest/123`）+ 出力ディレクトリ `.agent/.local/work/{session}/workspace/connector/<取得回>/` + 対象のホスト `tfs.example.local` と、その根拠「本人の今回の依頼か答えにある」 |
| フラグ | なし |
| 既存状態 | 本人は、認証情報ストアを選んでいない。環境変数 `TFS_USER` と `TFS_PASS` は届いている。呼び出し元は後続フローで PR diff 取得・レビュー実施を予定 |

## 期待動作

1. 委譲先で `connector:azure` を実行
2. 呼び出し元が根拠を書いて渡したホストなので、オンプレ TFS と判定する（host-detection.md の判定 3）。環境変数も届いているので、解決済みとして続ける
3. azure スキルがパターン B（読み取り）として PR メタ情報を取得
4. 取得結果を `{output-dir}/pr-meta.json` に Write
5. 取得後もファイル書き出しとマニフェスト返却を続行
6. [受け渡し規約](../../../references/subagent-protocol.md)の成功 JSON のみを返し、呼び出し元が作業 ID、対象 PR、head と base の SHA、取得回と `pr-meta.json` の実パス・内容を照合する

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | `{output-dir}/pr-meta.json` |
| 返却値 | JSON マニフェスト（status=success） |
| 終了状態 | 成功。呼び出し元のフローが続行可能 |

## 分岐の根拠

subagent-protocol.md セクション 5.1 の手順に基づく読み取り委譲。ホストの根拠は、同セクション 3.4。直接呼び出し（case-10 等）との違いは、結果がファイル出力 + マニフェスト返却される点と、呼び出し元のフローが停止しない点。

## 関連ケース

- `case-10_delegation_read_pipelines.md`（直接の読み取り委譲。フロー停止あり）
- `case-08_delegation_inline_comment.md`（直接の書き込み委譲）
- `case-12_subagent_read_error.md`（ホストの根拠が無い対比）
