# Evals: ailead

18件の動作例。各ファイルの「入力」「期待動作」「期待出力」「分岐の根拠」「関連ケース」を照合する。

## ケース一覧

| ケース | 入力・条件 | 期待結果 |
|---|---|---|
| [case-01](case-01_share_fetch_success.md) | 公開共有リンクが有効 | 4ファイルを新規保存し、単独実行時は会議情報と HLS URL の有無を報告 |
| [case-02](case-02_hash_outdated.md) | 既知ハッシュがすべて更新対象のエラー | JS チャンクから未試行の値を再抽出し、1回の再送で復旧 |
| [case-03](case-03_expired_link.md) | 共有ページで HTTP 404 | 期限切れと断定せず、現在有効なリンクを確認 |
| [case-04](case-04_no_url.md) | URL がない | 共有 URL を確認し、入力を待つ |
| [case-05](case-05_empty_transcript.md) | 文字起こしが空で処理中 | 未完了と報告し、既存結果を保護 |
| [case-06](case-06_password_protected.md) | パスワード保護リンク | 保護を確認できた場合に非対応と報告し、パスワードは求めない |
| [case-07](case-07_invalid_url.md) | URL の形式やドメインが不正 | 通信せず、対応形式を案内 |
| [case-08](case-08_null_call_summary.md) | `callSummary` が null | `topicCount` を 0 として正常出力 |
| [case-09](case-09_transcripts_unordered.md) | 文字起こしが時刻順でない | 空の発言を除き、開始時刻の昇順で出力 |
| [case-10](case-10_js_extraction_failure.md) | JS チャンクのパスやハッシュがない、またはリダイレクト | 再抽出に失敗し exit 1 |
| [case-11](case-11_subagent_fetch.md) | 読み取りを委譲 | 同じタスクの `workspace/` 直下に直接保存し、マニフェストを返す |
| [case-12](case-12_known_hash_request_error.md) | 既知ハッシュでの通信失敗、上限超過、不正な応答 | `ERROR: GraphQL query failed` で停止。再抽出なし |
| [case-13](case-13_same_hash_no_resend.md) | 再抽出したハッシュが拒否済みの値と一致 | `already rejected` を報告し、再送せず exit 1 |
| [case-14](case-14_js_chunk_fetch_failure.md) | JS チャンク取得時の HTTP エラー、タイムアウト、上限超過 | `ERROR: Failed to fetch JS chunk` で停止。再送なし |
| [case-15](case-15_not_ignored_warning.md) | 作業フォルダが Git の除外の設定に入っていない | 止めずに確かめ、保存する内容を添えて伝えてから取得を続ける |
| [case-16](case-16_no_task_id.md) | 作業 ID を採れない場所（Git の外、コミットの無いリポジトリ、ブランチの上にいない） | 止まらずに保存する。リポジトリの中では、尋ねずに、その回のフォルダを `.agent/.local/work/` の下に作る。引き継ぎと再開ができないことを先に伝える |
| [case-17](case-17_no_task_id_delegated.md) | 作業 ID の無い呼び出し元から、委譲で頼まれる | 断らずに、渡されたフォルダを照合してから取得する |
| [case-18](case-18_node_missing.md) | Node.js 24 以上を使えない | 環境を準備できないので、取得だけを未実施とし、要るものを伝える |

## 実行確認方法

- 入力例はテスト用。実サービスには送信せず、模擬応答で検証する。URL、共有キー、ハッシュ値、会議内容、応答本文、HTTP の reason 句や例外原文を診断に出さない。
- 各ケースは動作仕様として用いる。`run_evals.py` 用の `runnable` は指定しない。対話や委譲の確認は、ホストごとの実施状況を取得スクリプトの検査と分けて記録する。

## 機械での検査

リポジトリのルートで動かす。どちらも外部と通信しない。

```bash
node tooling/toolkit.mjs validate --name connector      # frontmatter、必須のファイル、リンク切れ、配布物との一致
node --test tests/v100/plugins/connector.test.mjs       # 同梱スクリプトの動作
```

[検証スクリプト](../../../../../../tests/v100/plugins/connector/ailead-scenarios.py) は `requests.get` と `requests.post` を模擬し、ソケット接続と名前解決を禁止して [取得スクリプト](../scripts/fetch/fetch_share.py) を検査する。上の試験は、`requests` の入った Python を環境変数 `V100_PLUGIN_PYTHON` に指定したときだけ、これを呼ぶ。取得処理を変更したときは、全51シナリオを実行する。1 つだけ確かめるときは、次のように直接動かす。

```bash
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
"${V100_PLUGIN_PYTHON:?}" -B tests/v100/plugins/connector/ailead-scenarios.py --script sources/connector/core/skills/ailead/scripts/fetch/fetch_share.py
```

- 結果は標準出力に Markdown の表で表示する。全件が期待どおりなら終了コード 0、判定の不一致があれば 1。
- `--baseline <比較元の fetch_share.py>` を加えると比較元の結果を併記する。同一動作を期待するシナリオでは終了状態、GET・POST 回数、出力ファイルを比較する。検証対象の診断と秘匿条件は各シナリオで別途検査する。読み込むのは内容を確認したスクリプトに限る。
- `--workdir <作業先>` を指定すると、作業先に毎回新しい専用フォルダを作成し結果を残す。省略時は一時フォルダを使用し、終了時に削除する。

| 分類 | シナリオ | 確認対象 |
|---|---|---|
| A 成功系 | S01〜S07、S48 | 既知候補、HTTP 400 / 200 + `BAD_REQUEST` を含む再抽出、上限ちょうどの応答（case-01、02） |
| B 既知ハッシュでの失敗 | S08〜S19、S39〜S43、S47 | 通信・形式エラー、上限超過、HTTP の reason 句の非表示（case-12） |
| C 再抽出しない GraphQL エラー | S20〜S25、S44〜S46、S49、S51 | 更新対象外や不正なコード、未知の値の非表示、閲覧可能な会議がない場合の停止 |
| D 再抽出 | S26〜S36 | 抽出不能（case-10）、JS 取得失敗（case-14）、再送防止（case-13）、再抽出後の失敗（case-12） |
| E 共有ページと入力 | S37、S38、S50 | HTTP 404（case-03）、不正 URL（case-07）、接続例外に含まれる URL の非表示 |
