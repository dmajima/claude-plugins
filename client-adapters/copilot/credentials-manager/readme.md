```sh
copilot plugin marketplace add dmajima/claude-plugins
copilot plugin install credentials-manager@dmajima-copilot-plugins
```

導入の後、`/skills list` で読み込まれたスキルを確かめ、次のどれかを選びます。

| したいこと | 選ぶスキル |
|---|---|
| OS の保管先の操作をプレビューする | `/local-vault` |
| 登録の有無を確認する | `/credentials-reader` |
| 登録・更新・削除の手順を見る、既存の JSON 保管先を管理する | `/credentials-manager` |

### 制限

- セッションの開始時・入力のとき・道具を使う直前の、自動の通知はありません。外部への通信や、認証情報のファイルの操作の前に、自分で確かめます。目安は [検出する範囲](references/detection.md) にあります。
- OS の保管先の領域は、`codex` 用と `claude` 用の 2 つだけです。どちらを使うかを、依頼のときに指定します。更新・削除すると、選んだ領域を使うホスト（Codex か Claude Code）の項目が変わります。削除は元に戻せません。
- 以前に、Claude Code 用のカタログからこのリポジトリを登録していた場合は、カタログの名前が変わるので、登録し直します。
