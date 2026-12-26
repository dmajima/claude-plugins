```text
/plugin marketplace add dmajima/claude-plugins
/plugin install extension-toolkit@dmajima-claude-plugins
```

導入の後、`/extension-toolkit:extension` と入力し、作りたいものを答えると始まります。新しい版は `/plugin update` で取り込みます。セッションの開始時に自動で更新するには、`~/.claude/settings.json` の `extraKnownMarketplaces` で、このカタログに `"autoUpdate": true` を付けます。

### コマンド

| コマンド | 用途 |
|---|---|
| `/extension-toolkit:extension <種別> <名前>` | 作成・検査・公開の入口。種別は、下の一覧の「種別」の列 |
| `/extension-toolkit:restructure <操作> <名前>` | 旧構成のプラグインの移行 |

### 自動の通知

| いつ | 知らせること | 宛先 |
|---|---|---|
| 拡張のファイルを編集する直前 | 対象の種類と件数、対応するスキル | Claude |
| commit の直前 | 版の上がっていないプラグインの件数 | Claude |
| 応答の終わり | 版の上げ忘れ | 利用者の画面 |

どれも実行を止めません。知らせる文には、パスやファイル名を含めません。

### 制限

- Windows では Git Bash が要ります。Git Bash の無い Windows は対象外です。
- Node.js が無いと、通知は出ません。スキルの手順の中の検査も動きません。
