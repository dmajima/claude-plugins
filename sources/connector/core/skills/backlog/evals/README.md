# Evals: backlog

このディレクトリは `backlog` スキルの動作分岐の期待挙動を例示する。

## ケース一覧

| ケース | 内容 | 主な分岐根拠 |
|-------|-----|-------------|
| case-01 | 課題取得 + コメント取得（認証確認 OK → API 呼び出し → 整形報告） | 操作種別 = 読み取り（Step 3 経路） |
| case-02 | キーワード + プロジェクト指定の課題検索（プロジェクトキー → projectId 数値解決を経由） | 検索系操作（`projectId[]` が数値 ID 必須） |
| case-03 | コメント投稿（textFormattingRule 取得 → render-check PASS → 承認 → POST → コメント URL 報告） | 操作種別 = 書き込み（本文あり） |
| case-04 | ステータス変更（ステータス名 → statusId 解決 → 変更前後の提示 → 承認 → PATCH） | 書き込み（メタ情報のみ・ID 解決必要・render-check 不要） |
| case-05 | 対象スペースの認証情報が credentials.json にない（API を呼ばず端末上の再認証案内で取得して続行。中止時のみ終了） | 認証事前確認（Step 1） = 解決順序 1〜2 で解決不可 → 3a（対話取得） |
| case-06 | render-check FAIL（Backlog 記法に Markdown 見出し混入）→ 修正採用 → 再チェック PASS → 投稿 | render-check 総合判定 = FAIL |
| case-07 | コメント投稿の承認でユーザーが「中止」を選択（render-check PASS 済みでも POST を発行せず終了） | 質問機能または会話 の選択 = 中止 |
| case-08 | 課題取得で HTTP 401 を受領（同一キーでリトライせず、端末上の再認証案内で再取得を確認） | HTTP ステータス = 401（同一値リトライ厳禁・新キー受領時のみ 1 回再実行） |
| case-09 | 他プラグイン委譲による課題取得（パターン B・読み取りのみ・`Skill()` 経由） | 委譲パターン B（読み取り専用） |
| case-10 | ダイレクトパス URL によるフォルダ内共有ファイル一覧取得 | URL `/file/` 検出 + 末尾 `/` → ディレクトリパスで API 呼び出し |
| case-11 | エイリアス URL からのファイル情報取得（download API ヘッダ方式） | URL `/alias/file/` 検出 → プロジェクトキー取得 → download API ヘッダでメタデータ取得 |
| case-12 | ダイレクトパス URL によるファイル情報取得（親ディレクトリ一覧+フィルタ） | URL `/file/` 検出 + 末尾がファイル名 → 親ディレクトリ一覧から名前抽出 |
| case-13 | エイリアス URL からのフォルダ一覧取得（ツリー走査方式） | download API 404 → フォルダ判定 → ツリー走査で ID 検索 |
| case-14 | エイリアス解決失敗（ダイレクトパス URL 依頼） | download API 404 + ツリー走査で未検出 → ユーザーに代替情報を依頼 |
| case-15 | サブエージェント呼び出しで認証情報なし（質問せず `credentials_missing` マニフェスト返却 → 呼び出し元が対話復帰） | 実行コンテキスト = サブエージェント（解決順序 3b） |
| case-16 | 明示したストアに対象が無いときの停止（ほかの保管先にある記録を探さず、採用しない） | 解決順序 2 = 本人が選んだストアだけを照合（credentials-precheck.md セクション 2.1） |
| case-17 | サブエージェント実行中の HTTP 401（再取得確認を試みず `auth_failed` マニフェスト返却） | 実行コンテキスト = サブエージェント + HTTP 401 |
| [case-18_ambiguous_file.md](case-18_ambiguous_file.md) | 同名ファイルの選択 | 候補の場所と識別子を提示し選択を待つ。先頭候補を決め打ちしない。 |
| [case-19_store_not_ignored.md](case-19_store_not_ignored.md) | リポジトリの中のストアが、Git の除外の設定に入っていない | 保存済みの認証情報は、未除外なら止まるまま（警告だけにするのは、作業フォルダの一時のファイル） |
| [case-20_variable_missing.md](case-20_variable_missing.md) | ストアに登録はあるが、環境変数が設定されていない | 値をストアから取り出さず、変数の名前と設定のしかたを伝えて止まる |
| [case-21_host_mismatch.md](case-21_host_mismatch.md) | 値を使ってよいホストと、依頼の対象が違う | 何も送らずに止まる。`APIKEY_HOST` を対象に合わせて書き換えない |

## 実行確認方法

各ケースの「入力」セクションのフレーズで対象のホストを起動し、「期待動作」「期待出力」と一致することを目視確認する。

- 各ケースは外部 API（Backlog REST API v2）への実アクセスを前提とするため、`run_evals.py` による自動実行の対象外とする（runnable フロントマターなし）
- 書き込み系ケース（case-03 / 04 / 06）の確認は、検証用スペース・検証用課題に対して行うこと
- 質問機能または会話 の実発火・承認 UX は機械検証の射程外のため、人間レビューで確認する

## 機械での検査

リポジトリのルートで動かす。どちらも外部と通信しない。

```bash
node tooling/toolkit.mjs validate --name connector      # frontmatter、必須のファイル、リンク切れ、配布物との一致
node --test tests/v100/plugins/connector.test.mjs       # 同梱スクリプトの動作
```
