# native-toolkit

ローカルでプラグインの雛形を作成し、ホスト別のカタログと配布物を検査します。

## このドキュメントについて

この README は人間向けのリファレンスです。Claude Code と Codex は実行時にこのファイルを参照せず、[スキルの手順](SKILL.md) に従います。

## 利用方法

[導入方法](../../README.md) と [コマンド例](../../references/native.md) を参照してください。

- Codex で `$extension-toolkit:native-toolkit`、Claude Code で `/extension-toolkit:native-toolkit` を選択します。
- 「現在のリポジトリのカタログを検査」「作者 Example、名前 sample で共通プラグインをプレビュー」のように依頼します。作成とカタログ登録は別の操作です。
- Node.js 22 以上と Git が必要です。スキルが提供するのは雛形と静的検査です。生成後の業務手順と実機の動作は用途に合わせて確認してください。
