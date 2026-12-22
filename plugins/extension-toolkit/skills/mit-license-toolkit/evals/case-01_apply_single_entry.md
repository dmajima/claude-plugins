# Case 01: license-info.json に 1 件のみ存在し自動適用

## シナリオ

`dev-toolkit` プラグインに MIT ライセンスを追加するシーン。`license-info.json` には 1 件のみエントリが登録されている。

## 入力

保存先は明示された合成データに限定し、設定保存と対象への適用は個別に許可を得た条件で検証する。両ホストを対象とする場合は双方のマニフェストを照合する。

ユーザ:
> `dev-toolkit` プラグインに LICENSE を追加して

事前状態:
- `<repo_root>/.agent/.local/plugins/extension-toolkit/license-info.json` が存在
- 内容:
  ```json
  {
    "version": 1,
    "licenses": [
      {
        "id": "personal",
        "type": "MIT",
        "copyright_year": "2026",
        "copyright_holder": "Taro Yamada",
        "author": "Taro Yamada",
        "label": "個人プロジェクト用"
      }
    ]
  }
  ```
- `plugins/dev-toolkit/.claude-plugin/plugin.json` に `license` フィールドなし
- `plugins/dev-toolkit/LICENSE` 不在

## 期待動作

1. `license-info.json` を解決し、`licenses[]` が 1 件であることを検出
2. 候補を自動選択し、既定のプレビューと承認対象の digest が一致するときだけ適用（適用したエントリの label `個人プロジェクト用` を通知）
3. `plugins/dev-toolkit/LICENSE` を生成（MIT 標準文 + `Copyright (c) 2026 Taro Yamada`）
4. `plugins/dev-toolkit/.claude-plugin/plugin.json` に `"license": "MIT"` を追加
5. 検証: `verify_license.py plugins/dev-toolkit` が PASS
6. 引き渡し: `readme-toolkit`（README にライセンスセクション追加） / `marketplace-publish` への接続案内

## 期待出力

```
個人プロジェクト用 (Taro Yamada / 2026) を自動適用しました。
- plugins/dev-toolkit/LICENSE を生成
- plugins/dev-toolkit/.claude-plugin/plugin.json の license="MIT" を設定
次のステップ: readme-toolkit で「ライセンス」セクションを追加してください。
```

## 失敗条件

- 候補が1件だけなのに選択を求める、または適用の承認を省く
- LICENSE 本文に `{year}` や `{copyright_holder}` のプレースホルダが残る
- `plugin.json.license` が `"MIT"` 以外、または不在

## 分岐の根拠

利用者が指定した保存先の一致候補が1件なので、識別子の選択は不要。

## 関連ケース

- [case-02 license-info.json に複数エントリ存在し 質問機能または会話で選択](case-02_select_among_multiple.md)
