# チームの定義

`extension-toolkit` に同梱している、レビューのチームの一覧。

## このドキュメントについて

人向けの説明。エージェントは、実行のときにこの README を読まない。動作の本体は、それぞれの定義のファイルにある。

## チームの一覧

| チーム | 用途 | リード | 人数 |
|---|---|---|---|
| [plugin-review-team](plugin-review-team.md) | プラグイン全体 | `architect` | 5 人。フック・MCP サーバー・外部への通信があれば 6 人 |
| [skill-review-team](skill-review-team.md) | スキル 1 つ | `plugin-structure-reviewer` | 3 人 |
| [hook-security-team](hook-security-team.md) | フックの安全と、通知の到達 | `security-engineer` | 3 人 |

人数はリードを含む。

## 使い方

「このプラグインをレビューして」のように頼むと、`extension-review` が対象の種類を見て、チームを選ぶ。チームの名前を指定する必要はない。

チームを作る機能が無いホストでは、同じ観点を、独立した担当に 1 人ずつ割り当てる。担当を用意できなかった観点は、結果に「未実施」と書かれ、合格には数えられない。

## 役割について

`plugin-structure-reviewer`・`evals-coverage-reviewer`・`marketplace-fit-reviewer`・`description-trigger-reviewer` は、このプラグインに同梱している。
`architect`・`implementation-engineer`・`security-engineer`・`infrastructure-engineer` は同梱していない。お使いのホストに同じ名前の担当が登録されていれば使い、無ければ、チームの定義にある観点を別の担当に渡す。

説明文の評価は、チームの外の担当が独立して行う。利用者と対話するプラグインでは、使いやすさの担当も加わる。

## 足す・直す

チームの作成と改修は `agent-toolkit` が受け持つ。人数の決まりは [役割の分担](../guides/agent-utilization.md) にある。
