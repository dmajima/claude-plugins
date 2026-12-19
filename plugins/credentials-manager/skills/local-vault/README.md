# local-vault

[スキル](SKILL.md) と [手順](../../references/local-vault.md) で、ホスト別の認証情報管理を準備する。値の入力は利用者の非公開端末に限定する。[確認例](evals/README.md) を参照。

## このドキュメントについて

これは人間向けのリファレンスです。Claude Code と Codex は実行時にこの README を参照せず、[スキル定義](SKILL.md) と参照資料に従います。

[プラグインの導入方法](../../README.md) で利用するホストの手順を確認してください。

## 利用方法

Claude Code で `/credentials-manager:local-vault`、Codex で `$credentials-manager:local-vault` を選び、「example-dev の登録をプレビュー」と依頼します。ホスト、別名と操作名を確認できます。登録は行いません。実値を会話・引数・進捗に書かず、操作は本人が非公開の端末で行ってください。
