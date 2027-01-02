---
name: usage-report
description: "現在または指定 ID のセッション使用量をホスト別に集計し、数値と欠測の理由を利用者に表示する。「セッションの使用量」「トークン数を再集計」「今回の使用量をコピー」で使う。Use when reporting usage for an explicitly selected session. SKIP when aggregating anonymous figures (local-usage)."
compatibility: Node.js 24 以上が要る。集計できるのは、Claude Code と Codex のセッションの記録。
---

# セッションの使用量

## 責務

指定セッションの利用量を集計する。入力・キャッシュ・出力を分け、モデル別内訳と期間を示す。

## 責務外

請求額、残り枠、他ホストの自動探索、複数セッションの自動合算、会話やツール入力の表示。

## トリガー条件

セッション使用量の明示依頼または `session-usage [UUID]`。匿名数値表が渡されたら [local-usage](../local-usage/SKILL.md) を使う。

## 前提

Node.js 24 以上、本人が対象としたセッション。現在のセッションの選び方と、選択肢の出し方は [ホスト別の補足](../../references/host.md) にある。ログの内容を直接チャットに読み込まない。

## 実行モード判定

既定は表示だけ。コピー・タイトル表示・他ホストへの集計の引き渡しはそれぞれ利用者が選んだ場合だけ行う。

## 実行フロー

1. [集計手順](references/procedures.md) でホスト、UUID と引数を検査する。ID が不明なら確認し、別の履歴に切り替えない。
2. このスキルから [usage-report.mjs](../../scripts/usage-report.mjs) を解決し、`node "<script>" --host <記録のホスト>` を実行する。記録のホストは `claude` か `codex` で、現在のホストの値は補足にある。指定 ID は `--session-id <UUID>` で渡す。
3. 集計結果をそのままコードブロックまたはプレビューで表示し、「クリップボードへコピー」「再集計」「終了」をホストの選択 UI または会話で提示する。非対話なら表示で終了する。
4. コピー指定時のみ同じ対象で `--copy`、再集計では表示コマンドを再実行し、再度選択を受け付ける。終了または失敗で停止する。

## 重要な制約

共有する場合は、同じ作業 ID の `inputs/` に匿名数値表だけを保存し、[作業 ID と進捗の手順](../../scripts/_shared/work/guide.md) で、相対リンクと次の工程を `progress.md` に記録する。作業 ID を採れないときは、[集計手順](references/procedures.md)の終わりのとおりに渡す。許可、履歴、セッション名、UUID は渡さない。

## 参照

- [集計項目と欠測の扱い](references/procedures.md)
- [ホスト別の補足](../../references/host.md)
