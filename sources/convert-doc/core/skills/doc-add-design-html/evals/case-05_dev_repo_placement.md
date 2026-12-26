# Case 05: 開発モード配置

## 入力

- convert-doc のソースリポジトリで配布資産としての追加を依頼
- 検証 PASS 済みデザイン `warm-paper.css`

## 期待動作

1. 開発対象と配布資産としての追加依頼を確認し **開発モード** と判定する
2. 配置先 `<repo_root>/sources/convert-doc/core/assets/css/warm-paper.css` を提示する
3. 承認後に配置する（HTML ペアがあれば `assets/html/warm-paper.html` も）
4. 配布物を生成し直す。`distributions/` の中には直接置かない

## 期待出力

- リポジトリの `sources/convert-doc/core/assets/css/warm-paper.css`（正本として git 管理対象になる位置）と、そこから生成し直した配布物

## 分岐の根拠

`references/design-locations.md` 節 4:
> 開発モード: 開発対象と配布資産としての追加依頼を確認した → `<repo_root>/sources/convert-doc/core/assets/...`

## 関連ケース

- [case-06_user_env_placement.md](case-06_user_env_placement.md): 利用者モード
