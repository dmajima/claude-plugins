# Case 02: 4 名のレビューチームを編成する

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`dev-toolkit` に、コードレビューのチームを編成して。実装の品質・試験・安全・設計の 4 つの観点で」 |
| 引数 | `--team code-review --members "implementation-engineer,test-engineer,security-engineer,architect" --lead architect` |
| フラグ | `--team` |
| 既存状態 | 新構成。4 つの役割のうち、同梱の役割定義があるのは `architect` だけ |

## 期待動作

### Phase 1: 人数と観点を確かめる

リードを含めて 4 名、観点が 4 つで、専門が重ならないことを、[チームの設計](../references/team-design.md) の「コードレビュー」と照らして確かめる。

| 観点 | 担当 |
|---|---|
| 設計 | `architect`（リード） |
| 実装の品質 | `implementation-engineer` |
| 試験 | `test-engineer` |
| 安全 | `security-engineer` |

### Phase 2: 無い担当の代わりを決める

同梱されていない 3 つの役割は、対象のホストに無いことがある。無いときに、専門と観点を書いて独立した担当に頼む形を、チーム定義に書く。

### Phase 3: 雛形を埋める

目的、起動の条件、議論の回数（最低 3、上限 5）、合意できないときの扱い、頼むときの文を埋める。頼む文に、以前のレビューの結論を入れる欄を作らない。

### Phase 4: 確かめる

合成した対象で、各担当を 1 回以上動かす。動かせなかった担当は未確認と書く。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 作られるファイル | `sources/dev-toolkit/core/references/teams/code-review.md` |
| 報告 | 構成、頼む文、動かした担当と未確認の担当 |
| 終了状態 | 利用者の承認を得て成功 |

## 分岐の根拠

`--team` があり、リードを含めて 3 名以上がそろっている。

## 関連ケース

- [case-05](case-05_team_size_warning.md)（人数が足りない場合）
