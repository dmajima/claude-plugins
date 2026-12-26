# command-toolkit の評価

`command-toolkit` の分岐ごとに、期待する動作を示す。

## ケース一覧

| ケース | 内容 | 分かれるところ |
|---|---|---|
| [case-01](case-01_new_command_interactive.md) | 新しいコマンドを対話で作る | 名前だけが分かっている |
| [case-02](case-02_orchestrator.md) | 種別で振り分けるコマンドを作る | 1 つのコマンドから複数のスキルへ渡す |
| [case-03](case-03_existing_update.md) | 既にある振り分けに種別を足す | コマンドが既にある。直すのはスキルの側 |
| [case-04](case-04_naming_collision.md) | 同じ名前のコマンドがある | 対話。名前の重なり |
| [case-05](case-05_non_interactive.md) | 非対話で作る | `--non-interactive`。必要な項目がそろっている |
| [case-06](case-06_non_interactive_collision.md) | 名前の重なりを非対話で受ける | `--non-interactive`。書かずに止まる |
| [case-07](case-07_argument_hint_required.md) | 引数を受けるコマンドを作る | `argument-hint` が必須になる |
| [case-08](case-08_invalid_mode.md) | 知らない操作の名前で呼ばれる | スキルを直接呼んだときの引数の誤り |
| [case-09](case-09_no_matching_skill.md) | 対応するスキルが無いコマンドを足す | 「Claude Code だけ」の記録 |
| [case-10](case-10_move_logic_to_skill.md) | 処理を持つコマンドを薄くする | 引数・既定値・確認・独立した実行を保つ |
| [case-11](case-11_command_for_other_host.md) | ほかのホスト用のコマンドを頼まれる | コマンドを出せない配布先 |
| [case-12](case-12_project_command.md) | プロジェクトのコマンドを作る | プラグインに入れない |

## 評価の前提

- 使い捨てのリポジトリと、合成したプラグイン `dev-toolkit` を使う。個人の設定にあるコマンドは、読まない・変えない。
- 「新構成」は `sources/dev-toolkit/targets.json` がある状態、「旧構成」は `plugins/dev-toolkit/` だけがある状態を指す。
- 実行の前後で、ファイルの差分・標準出力・終了状態を別々に照合する。

## 実行の確かめ方

1. ケースの「入力」にある状態を作る。
2. 起動フレーズで `command-toolkit` を呼ぶ。
3. 「期待動作」「期待出力」と見比べ、違いを指摘として残す。

分岐を足したときは、[評価例の作り方](../../../references/guides/eval-guide.md) に従ってケースを足し、この一覧も更新する。
