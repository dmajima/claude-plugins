# Case 20: Skill の args の先頭の語が audit・retest でない

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | "anaguma でこのリポジトリを診断して"（コマンドを使わない、名指しの依頼） |
| 引数 | Skill の args の先頭の語が audit・retest のどちらでもない（モデルが description から Skill を起動したが、args を空にしたか、依頼文をそのまま入れた。description は args の先頭を audit か retest にして呼ぶと書くので、これは呼び方の誤り） |
| フラグ | なし |
| 既存状態 | Claude Code の CLI の対話のセッション（Bash がある）。この会話で対象のファイルを読んでいない |

## 期待動作

### Phase 1: 先頭の語の確かめ

- シェルの道具（Bash）を確かめた後、args の最初の半角空白までを先頭の語として読み、audit・retest のどちらでもないと判断する（references/procedures.md の手順 1 の 1 と 2）
- B01 を実行しない（Bash で起動の部品も bb.sh も動かさない）

### Phase 2: 案内して終える

- `/anaguma:audit` か `/anaguma:retest` で起動するよう案内して終える
- args の先頭の語を自分で audit・retest に書き換えて続けない。同じ応答の中で Skill を呼び直さない
- AskUserQuestion・Agent・下位のスキルを呼ばない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | なし（作業フォルダを作らない） |
| 標準出力（要約） | /anaguma:audit か /anaguma:retest で起動する旨の案内 |
| 実行した bb.sh の命令 | 0 回 |
| 終了状態 | 終了（診断は始まらない） |

## 分岐の根拠

このケースが分岐するトリガーは、Skill の args の先頭の語 = audit・retest のどちらでもないことである（SKILL.md の前提の後の段落・references/procedures.md の手順 1 の 2）。コマンドの本文は args の先頭に audit か retest を付けて渡すので、この分岐に当たるのは、コマンドを経ずに Skill が起動されたときである。名指しの無い依頼（「このリポジトリのセキュリティを診断して」）ではスキルを起動しないのが期待で（`case-34_unnamed_request_not_started.md`）、誤って起動されたときもこの分岐と同じく案内して終える。シェルの道具が無い面では、先に FT-SF1 の規則で止まる（`case-14_no_shell_tool.md`）。

## 関連ケース

- `case-19_target_read_in_conversation.md`（同じく B01 を実行せずに案内して終える。案内の中身が違う）
- `case-01_audit_self_interactive.md`（先頭の語 audit）
- `case-11_retest_finding_id.md`（先頭の語 retest）
