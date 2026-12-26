---
description: 拡張（プラグイン・スキル・フックなど）の作成・検査・公開
argument-hint: "<種別> <名前>"
---

引数: $ARGUMENTS

最初の語を種別として、対応するスキルを Skill ツールで起動し、残りの引数をそのまま渡す。このコマンドでは、作成や検査をしない。

| 種別 | スキル |
|---|---|
| `native` | `extension-toolkit:native-toolkit` |
| `plugin` | `extension-toolkit:plugin-toolkit` |
| `skill` | `extension-toolkit:skill-toolkit` |
| `hook` | `extension-toolkit:hook-toolkit` |
| `agent`・`team` | `extension-toolkit:agent-toolkit` |
| `command` | `extension-toolkit:command-toolkit` |
| `setup`・`environment` | `extension-toolkit:environment-setup-toolkit` |
| `license` | `extension-toolkit:mit-license-toolkit` |
| `readme` | `extension-toolkit:readme-toolkit` |
| `marketplace` | `extension-toolkit:marketplace-toolkit` |
| `publish` | `extension-toolkit:marketplace-publish` |
| `restructure` | `extension-toolkit:restructure-toolkit` |
| `review` | `extension-toolkit:extension-review` |

- 引数が無い、または種別が表に無いときは、何をしたいか（作る・直す・確かめる・公開する・移す）を尋ね、当てはまる種別を選んでもらう。`--non-interactive` があれば尋ねず、使える種別を示して止まる。
- 「公開したい」のように、置き場が決まっていない依頼は、名前と内容の重なりを `marketplace-publish` で確かめてから、`plugin-toolkit` か `skill-toolkit` に渡す。
- `--remove`・`--remove-plugin`・`--also-delete-files`・`--full-auto`・`--confirm-destructive` は、空白で区切った語の完全一致で見分ける。どれかがあれば、起動の前に、対象と影響を示して確かめる。`--confirm-destructive` だけが渡されたときは、対象が分からないので止まる。
- 登録・commit・push・PR は、起動したスキルの手順に従い、それぞれ指示を受けてから行う。
