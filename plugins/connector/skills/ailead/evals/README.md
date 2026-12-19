# Evals: ailead

Claude Code と Codex で使う14件の動作例。各ファイルの「入力」「期待動作」「期待出力」「分岐の根拠」「関連ケース」を照合する。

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

## 実行確認方法

- 入力例はテスト用。実サービスには送信せず、模擬応答で検証する。URL、共有キー、ハッシュ値、会議内容、応答本文、HTTP の reason 句や例外原文を診断に出さない。
- 各ケースは動作仕様として用いる。`run_evals.py` 用の `runnable` は指定しない。対話や委譲の確認は、両ホストでの実施状況を取得スクリプトの検査と分けて記録する。
- 以下の Bash 例は [SKILL.md](../SKILL.md) があるディレクトリから実行する。

## demo.sh（構造検証）

[構造検証](demo.sh) ではスキル名、参照資料・スクリプト・14件のケースファイルの存在を確認する。ファイルへの書き込みや外部通信は行わない。

```bash
# 計画のみ
bash evals/demo.sh

# 読み取り専用の検査
bash evals/demo.sh --no-whatif
```

存在しないファイルを使う負例は検査機能自体の確認に使い、意図した検出を総合判定に加算しない。

## オフライン検証（verify_offline.py）

[検証スクリプト](../references/scripts/evals/verify_offline.py) は `requests.get` と `requests.post` を模擬し、ソケット接続と名前解決を禁止して [取得スクリプト](../references/scripts/fetch/fetch_share.py) を検査する。取得処理を変更したときは全51シナリオを実行する。

[環境構築](../references/setup.md) で準備した venv の Python を `PY` に設定する。Windows では `$FETCH_WORK/.venv/Scripts/python.exe`、Unix では `$FETCH_WORK/.venv/bin/python` を使う。Windows の PowerShell 経由の場合は[実行手順](../references/procedures.md)のラッパーを使う。

```bash
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
"${PY:?}" references/scripts/evals/verify_offline.py --script references/scripts/fetch/fetch_share.py
```

- 結果は標準出力に Markdown の表で表示する。全件が期待どおりなら終了コード 0、判定の不一致があれば 1。
- `--baseline <比較元の fetch_share.py>` を加えると比較元の結果を併記する。同一動作を期待するシナリオでは終了状態、GET・POST 回数、出力ファイルを比較する。検証対象の診断と秘匿条件は各シナリオで別途検査する。読み込むのは内容を確認したスクリプトに限る。
- `--workdir "${WORK_DIR:?}"` を指定すると、作業先に毎回新しい専用フォルダを作成し結果を残す。省略時は一時フォルダを使用し、終了時に削除する。スキル内に `__pycache__` は作らない。

| 分類 | シナリオ | 確認対象 |
|---|---|---|
| A 成功系 | S01〜S07、S48 | 既知候補、HTTP 400 / 200 + `BAD_REQUEST` を含む再抽出、上限ちょうどの応答（case-01、02） |
| B 既知ハッシュでの失敗 | S08〜S19、S39〜S43、S47 | 通信・形式エラー、上限超過、HTTP の reason 句の非表示（case-12） |
| C 再抽出しない GraphQL エラー | S20〜S25、S44〜S46、S49、S51 | 更新対象外や不正なコード、未知の値の非表示、閲覧可能な会議がない場合の停止 |
| D 再抽出 | S26〜S36 | 抽出不能（case-10）、JS 取得失敗（case-14）、再送防止（case-13）、再抽出後の失敗（case-12） |
| E 共有ページと入力 | S37、S38、S50 | HTTP 404（case-03）、不正 URL（case-07）、接続例外に含まれる URL の非表示 |
