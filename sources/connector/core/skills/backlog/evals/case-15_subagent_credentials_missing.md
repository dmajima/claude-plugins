# Case 15: サブエージェント呼び出しで認証情報なし（credentials_missing マニフェスト返却）

## 入力

[認証事前確認](../../../references/credentials-precheck.md) の条件に従う。ストアに関する記載は本人が明示した合成資料を表す。存在と権限だけを模擬し、実ストアや秘密値を読み込まない。断りが無ければ、同資料 4.2 の環境変数（値と `_HOST`）は、対象のホスト用に設定済みとする。

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 他プラグインが subagent-protocol.md のテンプレートに従い `Agent()` で起動。args: `読み取りのみ。OTHER-1 の件名・本文・コメントを取得して` + 出力ディレクトリ + マニフェスト返却指示 |
| 引数 | 課題キー `OTHER-1`（対象スペース `otherspace.backlog.jp`） |
| フラグ | なし |
| 既存状態 | credentials-manager プラグイン未導入。本人が選んだ `credentials.json` が無い（またはエントリ・`domains` 不一致）。環境変数 `APIKEY` と `APIKEY_HOST` も届いていない |

## 期待動作

### Phase 1: サブエージェント内の認証事前確認

1. サブエージェント内で `Skill(skill: "connector:backlog")` を実行する
2. credentials-precheck.md セクション 1 の解決順序 1〜2 で解決不可と判定する
3. サブエージェント実行（`質問機能または会話` 利用不可）のため、解決順序 3b（セクション 5）を適用する

### Phase 2: エラーマニフェスト返却

- **ユーザーへの質問を試みない**（本人の非公開端末での再認証案内はサブエージェント内では実行不可）
- **API を 1 件も呼ばない**
- 以下のエラーマニフェストのみを返して終了する:

```json
{
  "status": "error",
  "error": "credentials_missing",
  "service": "backlog",
  "detail": "環境変数 APIKEY と APIKEY_HOST が届いていない。credentials.json に otherspace.backlog.jp 用エントリなし"
}
```

### Phase 3: 呼び出し元の復帰（subagent-protocol.md セクション 3.5）

- 呼び出し元は未認証の旨と、本人の非公開端末で再認証する手順を伝える。
- 本人が認証を完了し、対象と権限を再確認できた場合だけ読み取りを再試行する。値を会話に求めず、保管先を変更しない。
- ユーザーが「中止」を選択 → 呼び出し元のフロー側でエラーとして処理する（黙って終了しない）

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | サブエージェント初回: なし（issue.json は書き出されない） |
| 返却値 | JSON マニフェスト（`status=error` / `error=credentials_missing` / `service=backlog`） |
| 終了状態 | 呼び出し元が復帰手順を実行可能（再起動後に success マニフェスト + `issue.json`） |

## 分岐の根拠

委譲された処理は本人に資格情報を求めず、呼び出し元へ [停止理由](../../../references/credentials-precheck.md) を返す。

## 関連ケース

- `case-05_credentials_missing.md`（同じ認証情報なしでもメインコンテキストでは本人の非公開端末での再認証案内に進む対比）
- `case-09_delegation_read.md`（認証情報が揃っている委譲読み取りの正常系）
