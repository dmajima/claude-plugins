# credentials-manager

Codex と Claude Code 共通の [管理スキル](SKILL.md) です。登録・更新・削除は [ホスト別の OS 保管先](../../references/local-vault.md) の操作をプレビューします。有無確認は [credentials-reader](../credentials-reader/SKILL.md) が担当します。

## このドキュメントについて

これは人間向けのリファレンスです。Claude Code と Codex は実行時にこの README を参照せず、[スキル定義](SKILL.md) と参照資料に従います。

[プラグインの導入方法](../../README.md) で利用するホストの手順を確認してください。

## 利用方法

Claude Code では `/credentials-manager:credentials-manager`、Codex では `$credentials-manager:credentials-manager` を指定します。

「example-dev の登録手順を確認したい」と依頼します。操作名と公開可能な別名だけを指定し、値は会話に含めません。プレビューで登録は行われません。実際の入力や変更は利用者本人が非公開の端末で行います。

## Claude Code 用に作成した既存の JSON 保管先

Claude Code と Codex のどちらでも選択できます。ホストを切り替えたら使用許可を再確認します。保管先・範囲・操作を利用者が明示した場合に限り、[専用手順](references/claude-store.md) を使います。[管理メニュー](../../adapters/claude-commands/manage.md) や参照手順からの引き継ぎでも、操作ごとに対象と承認を確認します。

| 操作 | 確認事項 |
|---|---|
| 追加 | 未登録の識別名と指定範囲を確認します。 |
| 更新 | 完全一致する 1 件と変更項目を確認します。 |
| 削除 | 完全一致する 1 件について直前の承認が必要です。 |
| 修復 | 保全・復旧を優先し、初期化には個別承認が必要です。 |

旧 JSON は平文のため本番用の秘密には使いません。リポジトリ内の除外・追跡状況が不明な場合、曖昧な入力、非対話、未承認の場合は停止します。会話に実値を含めた場合は復唱・転送・保存を行いません。

## ファイル構成

[評価一覧](evals/README.md) に入力例と期待結果をまとめています。

```text
skills/credentials-manager/
├── SKILL.md                # スキル定義（両ホスト共通）
├── README.md               # このファイル
├── references/
│   ├── claude-store.md     # 既存 JSON の操作手順（両ホスト共通）
│   ├── operations.md       # save / update / delete / repair の詳細仕様
│   └── security.md         # セキュリティ注意・制約
└── evals/                  # 動作例と期待結果
```

## 関連ドキュメント

| 用途 | 参照先 |
|-----|------|
| プラグイン全体の概要 | [認証情報の管理](../../README.md) |
| 書き込み系操作詳細 | `references/operations.md` |
| セキュリティ注意 | `references/security.md` |
| 参照系スキル | `../credentials-reader/SKILL.md` |
| メニューUIコマンド | `../../adapters/claude-commands/manage.md` |
