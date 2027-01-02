# projectboard スキル evals

実サービスを操作せず、架空の案件と合成した応答で確認する。実際の接続先での挙動は別途記録する。

## ケース一覧

| ケース | シナリオ | 主な分岐 |
|-------|---------|---------|
| [case-01_task_read.md](case-01_task_read.md) | URL からタスク一覧を CSV 化（読み取り） | 読み取り経路（承認ゲートなし） |
| [case-02_sheet_structure.md](case-02_sheet_structure.md) | シート全体の構造解析・クリティカルパス（読み取り） | 解析経路（analyze_schedule.py） |
| [case-03_task_add.md](case-03_task_add.md) | タスク追加（書き込み） | 承認ゲート + updateNodeContent の addNodes + 反映検証 |
| [case-04_task_update.md](case-04_task_update.md) | ステータス更新（書き込み） | ID 解決 + 承認ゲート + updateNodeContent |
| [case-05_credentials_missing.md](case-05_credentials_missing.md) | 認証情報なし | API を呼ばず端末上の再認証案内（中止時のみ終了） |
| [case-06_session_expired.md](case-06_session_expired.md) | セッション切れ（401） | 自動再ログイン + リトライ |
| [case-07_write_cancel.md](case-07_write_cancel.md) | 書き込み承認で中止 | POST 未発行・正常中止 |
| [case-08_subagent_credentials_missing.md](case-08_subagent_credentials_missing.md) | サブエージェント呼び出しで認証情報なし | 質問せず `credentials_missing` マニフェスト返却（呼び出し元が対話復帰） |
| [case-09_relogin_bad_credentials.md](case-09_relogin_bad_credentials.md) | 自動再ログインで badCredentials（セッション例外の境界） | 同一値で再送せず端末上の再認証案内へ（サブエージェント時は `auth_failed` 返却） |
| [case-10_delegated_read.md](case-10_delegated_read.md) | 読み取り委譲の成功 | 委譲元が出力先と、ホストの根拠を指定しており、読み取り条件が揃っている。 |
| [case-11_not_ignored_warning.md](case-11_not_ignored_warning.md) | 作業フォルダが Git の除外の設定に入っていない | 止めずに、ログイン済みのセッションが入ることを添えて警告してから続ける |
| [case-12_tracked_work_folder.md](case-12_tracked_work_folder.md) | 作業フォルダに追跡済みのファイルがある | 理由コードで止まり、取得回を作らず、ログインもしない |
| [case-13_no_task_id.md](case-13_no_task_id.md) | 作業 ID を採れない場所で使う | 止まらずに続ける。リポジトリの中では、尋ねずに、その回のフォルダを `.agent/.local/work/` の下に作る。Node.js が無いときだけ、ログインせずに未実施とする |

## 機械での検査

リポジトリのルートで動かす。どちらも外部と通信しない。

```bash
node tooling/toolkit.mjs validate --name connector      # frontmatter、必須のファイル、リンク切れ、配布物との一致
node --test tests/v100/plugins/connector.test.mjs       # 同梱スクリプトの動作
```

| 検証できる | 検証できない（目視確認が必要） |
|---|---|
| 取得回の作成・片付けと、除外の設定・追跡・リンクの判定 | 実ログイン（フォーム認証・SSO 検知） |
| 全 .sh の bash 構文、偽の応答での取得・再ログイン・書き込みの組み立て | 実 API の取得・SPA フォールバック検知 |
| urlkey.py の round-trip（正常 + 不正入力の拒否） | 書き込み（updateNodeContent）の実発行と反映 |
| CSV 化とスケジュール解析の計算 | 質問機能または会話での承認・中止フロー |

実 API を伴う動作（ログイン・取得・書き込み・承認）は、検証用シートを用意のうえ、
各ケースの起動フレーズを対象のホストのセッションに入力して目視確認する。
特に書き込み API はボディの一部が推定仕様のため、初回は検証用シートでの実機確認を必須とする
（[../references/api-write.md](../references/api-write.md) セクション 7-8）。
