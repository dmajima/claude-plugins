# readme-toolkit の評価

`readme-toolkit` の分岐ごとに、期待する動作を示す。

## ケース一覧

| ケース | 内容 | 分かれるところ |
|---|---|---|
| [case-01](case-01_plugin_readme_new.md) | 新構成のプラグインの README を書く | プラグイン。`targets.json` がある |
| [case-02](case-02_skill_readme_update.md) | スキルの README を直す | `--skill`。README が既にある |
| [case-03](case-03_remove_history.md) | 経緯の記述を取り除く | 経緯と、利用者の手当てが混ざっている |
| [case-04](case-04_non_interactive.md) | 非対話で直す | `--non-interactive` |
| [case-05](case-05_missing_required_elements.md) | Claude Code の導入手順に、足りない要素がある | A〜D のどれかが無い |
| [case-06](case-06_catalog_root.md) | ルートの README を頼まれる | 担当が違う |
| [case-07](case-07_generated_readme.md) | 配布物の README を直すよう頼まれる | `distributions/` の下 |
| [case-08](case-08_verified_version.md) | 動作を確認した版を書くよう頼まれる | 台帳とルートの README に出す内容 |
| [case-09](case-09_marker_missing.md) | 差し込み位置が無い | `README_MARKER` |
| [case-10](case-10_legacy_plugin_readme.md) | 旧構成のプラグインの README を直す | `plugins/<名前>/` だけがある |
| [case-11](case-11_codex_after_switch.md) | 切替の後に、Codex の利用者が行うことを書く | 再承認とデータ領域の変更 |
| [case-12](case-12_link_missing_in_target.md) | ある配布先に無い機能へのリンクがある | 配布先で違う公開の範囲 |

## 評価の前提

- 使い捨てのリポジトリと、合成したプラグインを使う。
- 「新構成」は `sources/<名前>/targets.json` がある状態、「旧構成」は `plugins/<名前>/` だけがある状態を指す。
- 新構成の結果は、正本だけでなく、作り直した配布物の README を配布先ごとに読んで判定する。

## 実行の確かめ方

1. ケースの「入力」にある状態を作る。
2. 起動フレーズで `readme-toolkit` を呼ぶ。
3. 「期待動作」「期待出力」と見比べ、違いを指摘として残す。

分岐を足したときは、[評価例の作り方](../../../references/guides/eval-guide.md) に従ってケースを足し、この一覧も更新する。
