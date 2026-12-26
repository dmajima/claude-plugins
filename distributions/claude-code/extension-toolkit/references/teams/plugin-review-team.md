# チーム: plugin-review-team

プラグイン全体を、構造・実装・評価例・掲載・安全の観点から評価し、1 つの判定にまとめる。

## チーム情報

| 項目 | 内容 |
|---|---|
| 目的 | プラグインを、依頼された目的（作業中の確認、掲載・公開、移行の前後の比較）に進めてよいかを判断する |
| リード | `architect` |
| メンバー | `plugin-structure-reviewer`・`implementation-engineer`・`evals-coverage-reviewer`・`marketplace-fit-reviewer`。フックか MCP サーバーを含むとき、または外部へ通信するときは `security-engineer` を加える |
| 人数 | 5 人。`security-engineer` を加えるときは 6 人（どちらもリードを含む） |
| 議論 | 最低 3 回、上限 5 回 |

## 起動する場面

- 掲載・公開の前の、最後のレビュー
- 大きな改修や、旧構成からの取り込みの後
- `extension-review` に、プラグインが対象として渡されたとき

## メンバーと観点

| 役割 | 本文 | 見ること |
|---|---|---|
| `architect`（リード） | 下の「同梱していない役割」 | 全体の分け方、正本とアダプターの境目、配布先ごとの差 |
| `plugin-structure-reviewer` | [同梱](../../agents/plugin-structure-reviewer.md) | 置き場、分類、本文の規約 |
| `implementation-engineer` | 下の「同梱していない役割」 | 手順とスクリプトが、書いてあるとおりに動くか |
| `evals-coverage-reviewer` | [同梱](../../agents/evals-coverage-reviewer.md) | 分岐と評価例の対応 |
| `marketplace-fit-reviewer` | [同梱](../../agents/marketplace-fit-reviewer.md) | カタログ・版・台帳・公開範囲の増減・依存・README |
| `security-engineer` | 下の「同梱していない役割」 | フックと MCP の安全、通知の到達、秘密と外部への通信 |

説明文は、チームに入れない `description-trigger-reviewer` が独立して見る。スキルが 5 つ以上あるとき、利用者と対話するときなどに加える担当は、[チームの選び方](../../skills/extension-review/references/team-selection.md) で決める。

### 同梱していない役割

ホストに同じ名前の担当が登録されていれば、専門を確かめて使う。無ければ、次の観点を新しい担当に渡す。

| 役割 | 渡す観点 |
|---|---|
| `architect` | 1 つの決まりや処理が 2 か所に無いか。共通の本文だけで、どの配布先でも作業が進むか。必須・任意・未対応の分け方と理由が実際と合うか。使えない機能が、その配布先の補足と README に書かれているか。スキルどうしの責務が重なっていないか |
| `implementation-engineer` | 手順の順番、入力と出力、止まる条件に抜けが無いか。スクリプトが自分の位置から資料を探し、失敗を呼び出し元に伝えるか。書かれているコマンドの引数と終了コードが、実物と合うか。Windows と Linux の両方で成り立つか |
| `security-engineer` | [hook-security-team](hook-security-team.md) の「見る項目」。MCP の接続先と、送る内容が、利用者に説明されているか。導入や通信を、開いたプロジェクトの設定だけで有効にできないか |

## 進め方

1. 担当ごとに、独立して初回の評価を行う。機械検査の結果と、機械が見ていないことを渡す。
2. リードが食い違いを挙げ、根拠のファイルと行を示して、互いに反例を探す。
3. リードが、合意した指摘、合意できなかった点、確かめられなかった点をまとめる。

合意できなかった点は、選択肢と、それぞれの良し悪しを並べて、利用者の判断に任せる。規格・設計・実測の採点は [レビューの観点](../../skills/extension-review/references/review-perspectives.md) に従う。

## 頼む文

チームを作れないときは、この文から担当ごとの観点を取り出し、個別に頼む（[役割の分担](../guides/agent-utilization.md) の 6.1）。渡すものと渡さないものは [review-freshness.md](../checklists/review-freshness.md) に従う。

```text
plugin-review-team として、次のプラグインを評価してください。

担当:
- architect（リード）: 全体の分け方、正本とアダプターの境目、配布先ごとの差。論点の整理とまとめ
- plugin-structure-reviewer: 置き場、分類、本文の規約
- implementation-engineer: 手順とスクリプトの実行できるかどうか
- evals-coverage-reviewer: 分岐と評価例の対応
- marketplace-fit-reviewer: カタログ、版、台帳、公開範囲の増減、依存、README
- security-engineer: フックと MCP の安全、通知の到達、秘密（フック・MCP・外部への通信が無ければ省く）

目的: {{作業中の確認 / 掲載・公開の前 / 移行の前後の比較}}
対象: {{プラグインの名前、新構成か旧構成か、対象の配布先、基準のコミット}}
利用者の指摘と要件: {{今回の依頼。無ければ「なし」}}
機械検査の結果: {{指摘と、機械が見ていないこと}}
比べる材料: {{移行や更新のときだけ。前後の公開範囲と、通知の実測の記録}}

最低 3 回の議論を経て、重大度ごとの指摘と、総合判定（APPROVE / CONDITIONAL_APPROVE / REJECT）をまとめてください。
規格への適合、このリポジトリの設計、ホストでの実測は、分けて書いてください。確かめていないことを、合格に数えないでください。

これまでの議論、直した経緯、ほかの評価の結論は渡していません。今の内容だけを根拠に判断してください。
```
