# Case 12: サブエージェント呼び出しでのエラー時マニフェスト返却

## 入力

[認証事前確認](../../../references/credentials-precheck.md) の条件に従う。ストアに関する記載は本人が明示した合成資料を表す。存在と権限だけを模擬し、実ストアや秘密値を読み込まない。断りが無ければ、同資料 4.2 の環境変数（値と `_HOST`）は、対象のホスト用に設定済みとする。

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 他プラグインが `Agent()` ツールで起動。PR URL: `https://tfs.unknown.com/.../pullrequest/999` |
| 引数 | 存在しないホストの PR URL + 出力ディレクトリ |
| フラグ | なし |
| 既存状態 | `tfs.unknown.com` は、環境変数 `TFS_PASS_HOST` のホストと違い、credentials.json の `tfs-password.domains` にも無い（変数が届いていない場合、credentials.json 自体が存在しない場合も同一の分岐） |

## 期待動作

1. サブエージェント内で `Skill(skill: "connector:azure")` を実行
2. 認証事前確認で、`tfs.unknown.com` に使える値が無いと判明。`TFS_PASS_HOST` を、対象に合わせて設定・上書きしない（credentials-precheck.md セクション 1 の解決順序 1〜2 で解決不可）
3. サブエージェント実行（`質問機能または会話` 利用不可）のため、ユーザーへの質問・本人の非公開端末での再認証案内を試みない（同セクション 5）
4. API を 1 件も呼ばず、エラーマニフェスト JSON を返却する: `{"status":"error","error":"credentials_missing","service":"azure-tfs","detail":"環境変数 TFS_PASS_HOST が tfs.unknown.com でない（credentials.json にも未登録）"}`
5. 呼び出し元は停止理由を伝え、本人が非公開端末で連携を準備し直した後、許可された範囲を再確認して読み取りを再試行する。

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | なし |
| 返却値 | JSON マニフェスト（`status=error` / `error=credentials_missing` / `service=azure-tfs`） |
| 終了状態 | エラー。呼び出し元がセクション 3.5 の復帰手順で構造的にリカバリ可能 |

## 分岐の根拠

サブエージェントプロトコルのエラー系分岐。認証情報が解決できない場合も標準エラー種別 `credentials_missing`（subagent-protocol.md セクション 3.3）のマニフェスト形式で返し、呼び出し元が復帰手順（同セクション 3.5）へ機械的に接続できることを確認する。

## 関連ケース

- `case-11_subagent_read_pr.md`（正常系）
- `case-05_unregistered_host.md`（同じ未登録ホストでもメインコンテキストでは本人の非公開端末での再認証案内に進む対比）
