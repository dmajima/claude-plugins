# Evals: azure

このディレクトリは `azure` スキルの動作分岐の期待挙動を例示する。

## ケース一覧

| ケース | 内容 | 主な分岐根拠 |
|-------|-----|-------------|
| case-01 | オンプレ TFS への PR 作成（ホスト判定 TFS → ブランチ・重複確認 → render-check → 承認 → POST → PR URL 報告） | ホスト種別 = TFS（curl --ntlm / api-version 6.0）+ 操作 = PR 作成 |
| case-02 | クラウド PR へのコメント投稿（az devops invoke / api-version 7.1。render-check → 承認 → 投稿） | ホスト種別 = クラウド（dev.azure.com → az CLI） |
| case-03 | PR 承認（vote=10。connectionData で自分の reviewer ID を取得 → PUT） | 操作種別 = 書き込み（本文なし）= render-check 省略・vote 値明示の承認必須 |
| case-04 | TFS 作業項目へのコメント投稿（render-check FAIL → HTML 変換 → JSON Patch で System.History に add） | 投稿先 = TFS 作業項目（System.History は Markdown 非解釈・HTML レンダリング） |
| case-05 | 未登録ホストへの操作依頼（API を発行せずユーザー確認 → 端末上の再認証案内で登録・続行、中止時のみ終了） | ホスト判定 = 4（クラウドにも登録済み TFS にも該当しない） |
| case-06 | TFS PR コメント投稿の承認でユーザーが「中止」を選択（threads API を発行せず中止を報告） | 質問機能または会話 の選択 = 中止 |
| case-07 | TFS PR へのインラインコメント投稿（threadContext 付き。パターン A・全安全ゲート通過） | 操作種別 = インラインコメント（threadContext 付きスレッド作成） |
| case-08 | インラインコメント投稿の承認検証 | 委譲・非対話・キーワードだけの書き込みを拒否 |
| case-09 | スレッドのステータス変更の承認検証 | 委譲・非対話・キーワードだけの書き込みを拒否 |
| case-10 | 他プラグイン委譲による Pipelines ビルド結果取得（パターン B。読み取り・透過返却） | 呼び出しパターン = B（委譲）+ 読み取り系 |
| case-11 | サブエージェント呼び出しによる PR 情報取得（環境変数だけを設定したオンプレ TFS。ファイル書き出し + success マニフェスト返却） | 呼び出し方式 = `Agent()`（subagent-protocol.md）正常系 |
| case-12 | サブエージェント呼び出しで、対象のホストの根拠が無い（送らずに `credentials_missing` マニフェスト返却 → 呼び出し元が本人に確かめる） | 実行コンテキスト = サブエージェント + 未解決の条件 (b) |
| case-13 | パターン A（ユーザー直接）の PR 情報読み取り | 呼び出しパターン = A + 読み取り系 |
| case-14 | 登録済み TFS 資格情報の失効（401。同一値でリトライせず端末上の再認証案内で再取得を確認） | HTTP ステータス = 401（同一値リトライ厳禁・新値受領時のみ 1 回再実行） |
| [case-15_pr_metadata.md](case-15_pr_metadata.md) | PR の表題のみ変更 | 表題だけを更新する。コメント・投票・マージは行わない。 |
| [case-16_out_of_range.md](case-16_out_of_range.md) | 読み取りの操作 ID に、投稿の依頼が混ざる | 範囲の中だけを行い、`azure-post` を案内して止まる |
| [case-17_subagent_no_task_id.md](case-17_subagent_no_task_id.md) | 作業 ID の無い呼び出し元からの読み取り | 断らず、ファイルを作らずに、全件を会話で返す |

## 実行確認方法

各ケースの「入力」セクションのフレーズで対象のホストを起動し、「期待動作」「期待出力」と一致することを目視確認する。

- 各ケースは外部 API（Azure DevOps / TFS REST API・az CLI）への実アクセスを前提とするため、`run_evals.py` による自動実行の対象外とする（runnable フロントマターなし）
- 書き込み系ケース（case-01 / 02 / 03 / 04）の確認は、検証用プロジェクト・検証用 PR / 作業項目に対して行うこと
- 質問機能または会話 の実発火・承認 UX は機械検証の射程外のため、人間レビューで確認する

## 機械での検査

リポジトリのルートで動かす。どちらも外部と通信しない。

```bash
node tooling/toolkit.mjs validate --name connector      # frontmatter、必須のファイル、リンク切れ、配布物との一致
node --test tests/v100/plugins/connector.test.mjs       # 同梱スクリプトの動作
```
