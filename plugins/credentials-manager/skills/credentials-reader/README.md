# credentials-reader

Codex と Claude Code 共通の [参照スキル](SKILL.md) です。「example-dev の登録有無を確認する手順を教えて」と依頼すると、[ホスト別の OS 保管先](../../references/local-vault.md) で指定名の有無を確認する操作をプレビューします。実際の確認は本人が非公開の端末で行います。プレビューでは保管先を開きません。

## このドキュメントについて

これは人間向けのリファレンスです。Claude Code と Codex は実行時にこの README を参照せず、[スキル定義](SKILL.md) と参照資料に従います。

[プラグインの導入方法](../../README.md) で利用するホストの手順を確認してください。

## 利用方法

Claude Code では `/credentials-manager:credentials-reader`、Codex では `$credentials-manager:credentials-reader` を指定します。

「example-dev の有無を確認する手順を教えて」と依頼すると、本人が確認する方法を案内します。保管先は開きません。

## Claude Code 用に作成した既存の JSON 保管先

Claude Code と Codex のどちらでも選択できます。ホストを切り替えたら使用許可を再確認します。保管先・範囲・参照操作を利用者が明示した場合に限り、[専用手順](references/claude-store.md) を使います。URL の指定や検出フックの通知だけで保管先を調べません。

| 操作 | 結果 |
|---|---|
| 有無確認 | 指定名の完全一致だけを対象にし、有無を確認します。 |
| 一覧 | 開示範囲を確認した非機密の別名だけを対象にします。 |
| 送信先確認 | [照合条件](references/auto-match.md) が不明な場合は停止します。完全一致でも自動適用しません。 |
| 管理操作 | 明示された場合に限り [引き継ぎ](references/handoff.md) に従います。 |

実値やその断片は受け付けません。会話に値が含まれた場合は復唱・照合・保存を行わず停止します。

## ファイル構成

[評価一覧](evals/README.md) に入力例と期待結果をまとめています。

```text
skills/credentials-reader/
├── SKILL.md
├── README.md
├── references/
│   ├── claude-store.md     # 既存 JSON の操作手順（両ホスト共通）
│   ├── retrieve.md         # 有無確認・一覧の操作仕様
│   ├── auto-match.md       # 送信先の確認と停止条件
│   ├── handoff.md          # credentials-manager への引き継ぎ仕様
│   └── security.md         # セキュリティ注意（参照系）
└── evals/                  # 動作例と期待結果
```

## 関連スキル

| スキル | 関係 |
|--------|------|
| [`credentials-manager`](../credentials-manager/SKILL.md) | 書き込み（追加・編集・削除）の引き継ぎ先 |
| [`/credentials-manager:manage`](../../adapters/claude-commands/manage.md) | メニューUI で参照・追加・編集・削除を案内 |

## ライセンス

[MIT License](../../LICENSE) の下で配布されています。
