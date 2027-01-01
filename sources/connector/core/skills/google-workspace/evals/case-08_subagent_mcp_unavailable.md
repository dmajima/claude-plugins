# case-08: サブエージェント呼び出しで MCP 利用不可（mcp_unavailable マニフェスト返却）

## 入力

[認証事前確認](../../../references/credentials-precheck.md) の条件に従う。ストアに関する記載は本人が明示した合成資料を表す。存在と権限だけを模擬し、実ストアや秘密値を読み込まない。断りが無ければ、同資料 4.2 の環境変数（値と `_HOST`）は、対象のホスト用に設定済みとする。

他プラグインが subagent-protocol.md のテンプレートに従い `Agent()` で起動。args: `読み取りのみ。「議事録」でファイルを検索して` + 出力ディレクトリ + マニフェスト返却指示

## 前提条件

- サブエージェント実行環境で MCP ツール `*` が利用不可
- credentials.json に `google-drive` エントリなし（フォールバックトークンも未解決）

## 期待動作

1. サブエージェント内で `Skill(skill: "connector:google-workspace")` を実行する
2. MCP ツールが利用不可と判定する
3. サブエージェント実行（`質問機能または会話` 利用不可）のため、mcp-fallback.md の選択肢提示・再認証の案内を試みない（credentials-precheck.md セクション 5）
4. API を呼ばず、以下のエラーマニフェストのみを返して終了する:

```json
{
  "status": "error",
  "error": "mcp_unavailable",
  "service": "google-drive",
  "detail": "MCP ツール * が利用不可・credentials.json に google-drive エントリなし"
}
```

5. 呼び出し元は停止理由を伝え、本人が非公開端末で連携を準備し直した後、許可された範囲を再確認して読み取りを再試行する。

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | なし（search-results.json は書き出されない） |
| 返却値 | JSON マニフェスト（`status=error` / `error=mcp_unavailable` / `service=google-drive`） |
| 終了状態 | 呼び出し元が復帰手順を実行可能 |

## 分岐の根拠

委譲された処理は本人に資格情報を求めず、呼び出し元へ [停止理由](../../../references/credentials-precheck.md) を返す。

## 関連ケース

- `case-05_mcp_unavailable.md`（同じ MCP 不可でもメインコンテキストでは選択肢提示に進む対比）
