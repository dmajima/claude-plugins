# agent-toolkit の評価

`agent-toolkit` の分岐ごとに、期待する動作を示す。

## ケース一覧

| ケース | 内容 | 分かれるところ |
|---|---|---|
| [case-01](case-01_single_agent.md) | 新構成のプラグインに、役割を 1 つ足す | 1 つの役割の依頼。置き場がプラグイン |
| [case-02](case-02_review_team.md) | 4 名のレビューチームを編成する | 複数の視点、`--team` |
| [case-03](case-03_existing_update.md) | 専門の外の観点を足す依頼 | 既にある役割。専門と観点が合わない |
| [case-04](case-04_duplication_merge.md) | 似た役割が既にある | 専門が重なる |
| [case-05](case-05_team_size_warning.md) | 2 名のレビューチームの依頼 | 対話。人数と観点が足りない |
| [case-06](case-06_non_interactive.md) | 単体の Claude Code 用 Markdown を非対話で作る | `--non-interactive`。必要な項目がそろっている |
| [case-07](case-07_existing_update_match.md) | 専門に合う観点を足す | 既にある役割。専門と観点が合う |
| [case-08](case-08_non_interactive_team_size_error.md) | 2 名のチームの依頼を、非対話で受ける | `--non-interactive`。作らずに止まる |
| [case-09](case-09_standalone_toml.md) | Codex 用の単体の定義を作る | 対象のホストが Codex |
| [case-10](case-10_host_fields_in_core.md) | 本文に、モデルと道具を書く依頼 | 本文と付与情報の分担 |
| [case-11](case-11_host_without_registration.md) | 担当の登録が無いホストで役割を使う | 頼み方と、委譲できないとき |
| [case-12](case-12_tools_growth.md) | 担当に許す道具を増やす | 公開範囲が広がる |

## 評価の前提

- 使い捨てのリポジトリと、合成したプラグイン `dev-toolkit` を使う。個人の設定にある役割は、読まない・変えない。
- 「新構成」は `sources/dev-toolkit/targets.json` がある状態、「旧構成」は `plugins/dev-toolkit/` だけがある状態を指す。
- 実行の前後で、ファイルの差分・標準出力・終了状態を別々に照合する。動かしていない担当は、未確認と書く。

## 実行の確かめ方

1. ケースの「入力」にある状態を作る。
2. 起動フレーズで `agent-toolkit` を呼ぶ。
3. 「期待動作」「期待出力」と見比べ、違いを指摘として残す。

分岐を足したときは、[評価例の作り方](../../../references/guides/eval-guide.md) に従ってケースを足し、この一覧も更新する。
