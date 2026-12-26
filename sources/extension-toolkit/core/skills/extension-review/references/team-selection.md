# チームの選び方

対象の種類から、評価を頼む担当と観点を決める。人数の決まりは [役割の分担](../../../references/guides/agent-utilization.md) の 6 節。

## 1. 対象ごとの担当

| 対象 | 基本の担当 | 人数 |
|---|---|---|
| プラグイン | [plugin-review-team](../../../references/teams/plugin-review-team.md) と、チームに入れない `description-trigger-reviewer` | 5〜6 人と 1 人 |
| スキル | [skill-review-team](../../../references/teams/skill-review-team.md) と、チームに入れない `description-trigger-reviewer` | 3 人と 1 人 |
| フック | [hook-security-team](../../../references/teams/hook-security-team.md) | 3 人 |
| コマンド | `plugin-structure-reviewer`・`description-trigger-reviewer`・`implementation-engineer`・`security-engineer` を個別に | 4 人。外部の命令や戻しにくい操作が無ければ `security-engineer` を省いて 3 人 |
| 役割定義 | `plugin-structure-reviewer`・`description-trigger-reviewer`・`architect` を個別に | 3 人 |
| チーム | 役割定義の 3 人と `project-leader` を個別に | 4 人 |
| README | `plugin-structure-reviewer`（書き方と節の順）・`marketplace-fit-reviewer`（導入のコマンドと制限）・`ux-designer`（初めて使う人が読めるか）を個別に | 3 人 |
| カタログ | `marketplace-fit-reviewer`（まとめ役）・`plugin-structure-reviewer`・`architect` を個別に | 3 人 |

「個別に」の対象にはチームを作らず、それぞれが独立して評価する。フックを含むかどうかは、新構成では `core/features.json` と `targets.json`、旧構成では manifest が指す設定と `hooks/hooks.json` で見る。`run_checks.py` の `counts` にも数が出る。

## 2. 加える担当

| 当てはまるとき | 加える担当 |
|---|---|
| フック・MCP サーバー・外部への通信がある | `security-engineer`（チームに含まれていれば重ねない） |
| スキルが 5 つ以上ある | `project-leader`（全体の整合） |
| 第三者の資料を含む、公開の条件や規約に関わる | `legal-advisor` |
| 利用者と対話する（3 節） | `ux-designer` |

チームの定義に無い担当は、チームの外で独立して評価し、結果をまとめるときに合わせる。

## 3. 使いやすさを見る場合

次のどれかに当たるスキル・コマンド・プラグインでは、`ux-designer` を必ず加える。

- 利用者に、選択や入力を求める
- 失敗や中止を、利用者に文で伝える
- 引数を受け取る
- 表などの整えた出力が、成果物になる
- 対話と非対話で動きが変わる

役割定義・チーム・カタログには要らない。フックでは、利用者の画面に知らせを出すときだけ加える。

見ること: 尋ねる回数と順番（[質問のまとめ方](../../../references/guides/askquestion-strategy.md)）、引数の少なさ（[引数の方針](../../../references/policies/argument-policy.md)）、失敗したときに原因と次の行動が分かるか、出力の読みやすさ（大事なことが先にあるか、色だけで区別していないか、狭い画面で崩れないか）、ほかのスキルとの言葉の統一。

## 4. 役割の用意

| 役割 | 本文 |
|---|---|
| `plugin-structure-reviewer`・`evals-coverage-reviewer`・`description-trigger-reviewer`・`marketplace-fit-reviewer` | 同梱の [agents/](../../../agents/) の定義を渡す |
| `architect`・`implementation-engineer`・`security-engineer`・`infrastructure-engineer` | ホストに登録があれば使う。無ければ、チームの定義にある「同梱していない役割」の観点を渡す |
| `project-leader`・`legal-advisor`・`ux-designer` | ホストに登録があれば使う。無ければ、下の観点を渡す |

- `project-leader`: スキルの間で責務が重なったり抜けたりしていないか。依頼の範囲に収まっているか。利用者が最初に使うものが分かるか
- `legal-advisor`: 第三者の資料の条件と表示。取り扱うデータと、外部へ送る内容の説明
- `ux-designer`: 3 節の「見ること」

利用者の設定の中を探して、担当を見つけようとしない。

## 5. 頼み方

1. 対象のチェックリストを、担当の観点に合わせて分ける。どの項目も、誰か 1 人が受け持つ。
2. [渡すもの](../../../references/checklists/review-freshness.md) をそろえ、担当ごとに新しく起こす。起こし方は [ホスト別の補足](../../../references/host.md) に従う。
3. 同時に動かせる人数を超えたら、組に分ける。前の組の結論は、次の組に伝えない。
4. 機械検査（[手順](automated-checks.md)）は、担当の評価と並行して動かしてよい。結果が先に出たら、渡す。

### 5.1 チームを作れないとき

チームの機能が無いホストでは、定義の「頼む文」から担当ごとの観点を取り出し、独立した担当に個別に頼む。議論の代わりに、起動元が反例と補足を取り次ぐ（[役割の分担](../../../references/guides/agent-utilization.md) の 6.1）。
個別の委譲もできないときは、独立性の要らない機械検査と項目の確認だけを行い、担当の評価を「未実施」とする。合格にはしない。

報告には、使わなかった機能と理由、代わりの方法、役割と担当の対応、実施できなかった観点を書く。
