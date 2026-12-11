# 重大度の決定表（案）

IPA 由来の記述は、IPA の公開資料を基に AI が要約したもので、正確でない場合があります。原典を確認してください。

自社コードの指摘の重大度を、本プラグインの基準（影響と前提条件。base_risk）・露出・扱うデータから Critical / High / Medium / Low の 4 段階に写す決定表の説明である。スクリプト（ledger/severity.py）が読む正本は同じフォルダの decision-table.json で、本書はその人向けの説明と、値を確かめるための材料である。

## 1. この表の状態

- **値は案である。** 骨子（3.2 の決め方）は決めてあり、行ごとの値は多角レビューで確かめる
- 確かめるまで decision-table.json の status は draft のままにする。確かめたら reviewed に改め、6 章を結果で置き換える
- 値を変えるときは、decision-table.json の rows と derivation、本書の 4 章の表を同時に直す

## 2. 対象と根拠

| 項目 | 内容 |
|---|---|
| 対象 | 自社コードの指摘（台帳の severity.source が decision_table） |
| 対象外 | 依存の指摘（照会元の CVSS を版・ベクトル・出典・取得日つきで示し「未検算」と表示する。値が欠けたら「未評価」とし、低く付けない）・CVSS 3.1 の自己評価（出さない） |
| 表示 | 報告書に「本プラグインの基準（影響と前提条件）による自己評価」を明記する（decision-table.json の notices） |
| 使わないもの | IPA の 10 大脅威の順位（重大度として扱わない）・IPA の危険度の区分（ウェブ健康診断仕様の危険度と能動・受動。参考のみの出典のため。LD-134 の (1)） |

## 3. 入力と決め方

### 3.1 入力（台帳の severity.basis に記録する）

| 欄 | 値 | 意味 |
|---|---|---|
| base_risk | high・mid・low・null | 本プラグインの基準（影響と前提条件）。high は前提条件なしで漏えい・改ざん・コードの実行・なりすましに至り得る、mid は影響は大きいが利用者の操作や権限などの前提が要るか影響が限られる、low は前提が重く影響も小さい。null は基準で決められない |
| exposure | public_unauth・public_auth・internal・unknown | 公開かつ認証不要・公開かつ認証あり・内部のみ・不明 |
| data_class | personal・credential・payment・other・unknown | 個人情報・認証情報・決済・その他・不明 |

値はエージェントの出力（スキーマで検査した値）から ledger が入れる。row_id は `{base_risk}.{exposure}.{data_class}`（例 `high.public_unauth.personal`）で、台帳の severity.basis.row_id に入れる。

### 3.2 決め方

1. 入力の欄が欠けていれば「未評価」（unrated）とし、低く付けない
2. base_risk が null（基準で決められない）なら「未分類」（unclassified）とし、人が決める
3. 基点は本プラグインの基準 base_risk（high → High・mid → Medium・low → Low）
4. 露出が公開かつ認証不要なら 1 段上げる。露出が不明なら上げる側に倒す
5. 個人情報・認証情報・決済を扱うなら 1 段上げる。データが不明なら上げる側に倒す
6. 上限は Critical
7. 不明を上げる側に倒した軸は、行の assumed_strict に入れ、報告書の根拠に前提として明記する

```mermaid
flowchart TD
  IN["入力: base_risk・exposure・data_class"] --> Q1{"入力の欄が欠けているか"}
  Q1 -- はい --> UR["未評価（unrated）"]
  Q1 -- いいえ --> Q2{"base_risk が null か"}
  Q2 -- はい --> UC["未分類（unclassified）。人が決める"]
  Q2 -- いいえ --> BASE["基点: 高 → High・中 → Medium・低 → Low"]
  BASE --> Q3{"露出が公開かつ認証不要、または不明か"}
  Q3 -- はい --> UP1["1 段上げる"]
  Q3 -- いいえ --> Q4{"個人情報・認証情報・決済を扱う、またはデータが不明か"}
  UP1 --> Q4
  Q4 -- はい --> UP2["1 段上げる"]
  Q4 -- いいえ --> CAP["上限 Critical で打ち切る"]
  UP2 --> CAP
  CAP --> ROW["行（row_id）の重大度"]
```

## 4. 全行（60 行）

値は重大度。「（前提）」は、不明を上げる側に倒した行（assumed_strict が空でない）。

### 4.1 base_risk = high（高。基点 High）

| exposure ＼ data_class | personal | credential | payment | other | unknown |
|---|---|---|---|---|---|
| public_unauth（公開かつ認証不要） | Critical | Critical | Critical | Critical | Critical（前提） |
| public_auth（公開かつ認証あり） | Critical | Critical | Critical | High | Critical（前提） |
| internal（内部のみ） | Critical | Critical | Critical | High | Critical（前提） |
| unknown（不明） | Critical（前提） | Critical（前提） | Critical（前提） | Critical（前提） | Critical（前提） |

### 4.2 base_risk = mid（中。基点 Medium）

| exposure ＼ data_class | personal | credential | payment | other | unknown |
|---|---|---|---|---|---|
| public_unauth（公開かつ認証不要） | Critical | Critical | Critical | High | Critical（前提） |
| public_auth（公開かつ認証あり） | High | High | High | Medium | High（前提） |
| internal（内部のみ） | High | High | High | Medium | High（前提） |
| unknown（不明） | Critical（前提） | Critical（前提） | Critical（前提） | High（前提） | Critical（前提） |

### 4.3 base_risk = low（低。基点 Low）

| exposure ＼ data_class | personal | credential | payment | other | unknown |
|---|---|---|---|---|---|
| public_unauth（公開かつ認証不要） | High | High | High | Medium | High（前提） |
| public_auth（公開かつ認証あり） | Medium | Medium | Medium | Low | Medium（前提） |
| internal（内部のみ） | Medium | Medium | Medium | Low | Medium（前提） |
| unknown（不明） | High（前提） | High（前提） | High（前提） | Medium（前提） | High（前提） |

## 5. 行の数と試験

- 行は base_risk 3 × exposure 4 × data_class 5 = 60 行。全行を L1 の表駆動の試験で確かめる
- 未評価・未分類の 2 つの扱い（fallbacks）も試験の対象にする

## 6. レビューで確かめる点

多角レビューで確かめ、結果で本章を置き換える。

1. 低（low）でも、公開かつ認証不要で個人情報・認証情報・決済のどれかを扱うと 2 段上がって High になる。上がり幅に上限を設けるか
2. base_risk の 3 段の定義（影響と前提条件）で、エージェントの判断のぶれが十分に小さいか（定義の文は decision-table.json の inputs.base_risk の definition）
3. 公開かつ認証あり（public_auth）を内部のみ（internal）と同じ段に置くこと
4. 露出とデータの両方が不明なときに 2 段上がること（厳しい側に倒す範囲）
5. 個人情報・認証情報・決済を同じ 1 段にまとめること
6. 基準で決められないもの（base_risk が null。設定の指摘に多い）が多いとき、未分類が多くなること
