# hook-toolkit の評価

`hook-toolkit` の分岐ごとに、期待する動作を示す。

## ケース一覧

| ケース | 内容 | 分かれるところ |
|---|---|---|
| [case-01](case-01_plugin_hook.md) | 新構成のプラグインに、助言のフックを足す | 書く場所がプラグイン。必要な項目がそろっている |
| [case-02](case-02_settings_json.md) | プロジェクトの設定ファイルに足す | 書く場所が Claude Code の設定ファイル |
| [case-03](case-03_merge_existing.md) | 旧構成のプラグインの、既にあるフックに足す | 旧構成。同じイベントの登録がある |
| [case-04](case-04_non_interactive.md) | 非対話で足す | `--non-interactive` があり、必要な項目がそろっている |
| [case-05](case-05_unsafe_command_warning.md) | 設定ファイルに、端末に固有のパスを書く依頼 | 対話。共有する設定に絶対パス |
| [case-06](case-06_non_interactive_unsafe_command.md) | 端末に固有のパスを書く依頼を、非対話で受ける | `--non-interactive`。書かずに止まる |
| [case-07](case-07_guard_unsupported_target.md) | 守りを、拒否を保証できない配布先にも頼まれる | 種類が守り。配布先に Copilot CLI と標準版がある |
| [case-08](case-08_notification_wording.md) | 通知にファイル名を入れる依頼 | モデルに渡す文面の決まり |
| [case-09](case-09_scope_growth.md) | 既にあるフックの、イベントと道具を増やす | 公開範囲が広がる |
| [case-10](case-10_generated_edit.md) | 配布物のフックを直接直す依頼 | 対象が生成物 |
| [case-11](case-11_command_in_adapter.md) | 登録に、起動の行を書く依頼 | 生成器が決める項目を指定している |
| [case-12](case-12_not_delivered.md) | 登録したのに通知が届かない | 発火と到達を確かめる段で不合格 |
| [case-13](case-13_host_shape.md) | 共通処理に、ホストの入力をそのまま渡す依頼 | 種類ごとに決まった入力の形 |

## 評価の前提

- 使い捨てのリポジトリと、合成したプラグイン `dev-toolkit` を使う。実際のカタログ、導入済みのプラグイン、利用者の設定には触れない。
- 「新構成」は `sources/dev-toolkit/targets.json` がある状態、「旧構成」は `plugins/dev-toolkit/` だけがある状態を指す。
- 実行の前後で、ファイルの差分・標準出力・終了コードを別々に照合する。ホストで動かしていない項目は、未確認と書く。

## 実行の確かめ方

1. ケースの「入力」にある状態を作る。
2. 起動フレーズで `hook-toolkit` を呼ぶ。
3. 「期待動作」「期待出力」と見比べ、違いを指摘として残す。

分岐を足したときは、[評価例の作り方](../../../references/guides/eval-guide.md) に従ってケースを足し、この一覧も更新する。
