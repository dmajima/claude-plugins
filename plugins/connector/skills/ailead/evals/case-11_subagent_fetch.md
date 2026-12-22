# case-11: サブエージェント経由の会議データ取得

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | meeting-minutes から `connector:ailead` に会議データの読み取りを委譲する |
| 引数 | `operation=ailead-read`、共有 URL、親の作業 ID、出力先 `.agent/.local/work/<ID>/workspace/` |
| 既存状態 | 委譲機能の使用が許可され、共有リンクは有効。保存先に同名の4ファイルはない |

## 期待動作

1. 委譲先は親の作業 ID と `progress.md` を照合する。別タスクの作成や進捗の更新を行わない。
2. 出力先が同じタスクの `workspace/` 直下であることを確認する。範囲外のパス、リンク、既存成果物への上書きは拒否する。
3. `workspace/connector/workspace/.venv` を使って取得し、4ファイルを指定先に直接保存する。コピーしない。
4. 全件の保存と照合に成功した場合だけ成功マニフェストを返す。失敗時はエラー JSON のみを返し、呼び出し元は古いファイルで続行しない。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | `workspace/` 直下の `transcript.txt`、`summary.md`、`metadata.json`、`response.json` |
| 返却値 | `{"status":"success","outputDir":"<同じタスクの workspace>","files":{"transcript":"transcript.txt","summary":"summary.md","metadata":"metadata.json","response":"response.json"},"summary":"<会議タイトル — 日時 — 参加者数>"}` |
| 終了状態 | 呼び出し元が成功と出力先を照合し、後続処理を開始できる |

## 分岐の根拠

[受け渡し手順](../../../references/subagent-protocol.md) の 5.4 に従い、親タスクと出力先を共用し、仮想環境だけを分ける。

## 関連ケース

- [case-01 単独での正常取得](case-01_share_fetch_success.md)
