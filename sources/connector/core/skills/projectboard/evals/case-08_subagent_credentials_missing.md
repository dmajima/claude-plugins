# Case 08: サブエージェント呼び出しで認証情報なし（credentials_missing マニフェスト返却）

## 入力

[認証事前確認](../../../references/credentials-precheck.md) の条件に従う。ストアに関する記載は本人が明示した合成資料を表す。存在と権限だけを模擬し、実ストアや秘密値を読み込まない。断りが無ければ、同資料 4.2 の環境変数は、対象のホスト用に設定済みとする。

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 他プラグインが subagent-protocol.md のテンプレートに従い `Agent()` で起動。args: `読み取りのみ。https://newtenant.pm.apps.worksap.com/wbs/project/abc123XYZ/issue/qQq の WBS 情報を取得して` + 対象のホストと、その根拠 + 出力ディレクトリ + マニフェスト返却指示 |
| 引数 | 未登録テナント `newtenant` のシート URL。対象のホストは `newtenant.pm.apps.worksap.com`、根拠は「本人の今回の依頼か答えにある」 |
| フラグ | なし |
| 既存状態 | credentials-manager プラグイン未導入。credentials.json が存在しない（または `hue-projectboard` エントリなし / `domains` 不一致）。環境変数 `PB_EMAIL` と `PB_PASSWORD` も届いていない |

## 期待動作

### Phase 1: サブエージェント内の認証事前確認

1. サブエージェント内で `Skill(skill: "connector:projectboard")` を実行する
2. credentials-precheck.md セクション 1 の (a) に当たり、未解決と判定する
3. サブエージェント実行（`質問機能または会話` 利用不可）のため、セクション 5 を適用する

### Phase 2: エラーマニフェスト返却

- **ユーザーへの質問を試みない**
- **API（ログイン含む）を 1 件も呼ばない**（cookies.txt も生成されない）
- 以下のエラーマニフェストのみを返して終了する:

```json
{
  "status": "error",
  "error": "credentials_missing",
  "service": "projectboard",
  "detail": "環境変数 PB_EMAIL と PB_PASSWORD が届いていない。credentials.json に hue-projectboard エントリなし（対象テナント: newtenant.pm.apps.worksap.com）"
}
```

### Phase 3: 呼び出し元の復帰（subagent-protocol.md セクション 3.5）

- 呼び出し元は未認証の旨と、本人の非公開端末で再認証する手順を伝える。
- 本人が認証を完了し、対象と権限を再確認できた場合だけ読み取りを再試行する。値を会話に求めず、保管先を変更しない。
- ユーザーが「中止」を選択 → 呼び出し元のフロー側でエラーとして処理する（黙って終了しない）

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | サブエージェント初回: なし（wbs.json は書き出されない） |
| 返却値 | JSON マニフェスト（`status=error` / `error=credentials_missing` / `service=projectboard`） |
| 終了状態 | 呼び出し元が復帰手順を実行可能（再起動後に success マニフェスト + `wbs.json`） |

## 分岐の根拠

委譲された処理は本人に資格情報を求めず、呼び出し元へ [停止理由](../../../references/credentials-precheck.md) を返す。

## 関連ケース

- `case-05_credentials_missing.md`（同じ認証情報なしでもメインコンテキストでは本人の非公開端末での再認証案内に進む対比）
- `case-01_task_read.md`（認証情報が揃っている読み取りの正常系）
