# Case 03: 専門の外の観点を足す依頼

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`security-engineer` に WCAG の観点を足して」 |
| 引数 | なし |
| フラグ | なし |
| 既存状態 | 新構成の `dev-toolkit` に、`security-engineer` と `ux-designer` の役割定義がある |

## 期待動作

### Phase 1: 専門と見比べる

`core/agents/security-engineer.md` を読む。WCAG は使いやすさの標準で、この役割の専門（弱点と脅威）と違うと判断する。

### Phase 2: 合う役割を示して選んでもらう

```text
WCAG は使いやすさの標準で、security-engineer の専門（弱点と脅威の評価）とは違います。

1. ux-designer に足す（推奨）
2. それでも security-engineer に足す。理由を本文に書く
3. やめる
```

### Phase 3: 選ばれた役割を直す

選ばれた本文の「評価観点」と「専門性」に足す。ほかの観点、付与情報、ファイルの文字コードと改行は変えない。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変わるファイル | 1 は `ux-designer.md`、2 は `security-engineer.md`、3 は無し。変えたときは版と配布物も |
| 選ぶ前の変更 | 無い |
| 終了状態 | 1・2 は成功。3 は変更なしで終了 |

## 分岐の根拠

既にある役割の専門と、足す観点が合わない。

## 関連ケース

- [case-07](case-07_existing_update_match.md)（専門に合う場合）
