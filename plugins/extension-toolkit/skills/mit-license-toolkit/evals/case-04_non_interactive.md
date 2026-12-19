# Case 04: 非対話モードでの直接適用

## シナリオ

CI スクリプトや `marketplace-publish` のフルオートフローから呼ばれ、対話なしで適用する。

## 入力

保存先は明示された合成データに限定し、設定保存と対象への適用は個別に許可を得た条件で検証する。両ホストを対象とする場合は双方のマニフェストを照合する。

```text
/extension license bar-toolkit --non-interactive --copyright-year 2026 --copyright-holder "Acme Corp" --author "Acme Corp" --no-save
```

事前状態:
- `plugins/bar-toolkit/` 配下に LICENSE / `plugin.json.license` なし

## 期待動作

1. `--non-interactive` を検出 → `質問機能または会話` を一切呼ばない
2. 引数値で確定:
   - `copyright_year=2026` / `copyright_holder=Acme Corp` / `author=Acme Corp`
3. `--no-save` のため `license-info.json` には書き込まない
4. プレビューの digest が事前に承認した変更内容と一致する場合だけ `plugins/bar-toolkit/LICENSE` 生成 + `plugin.json.license = "MIT"`
5. 検証 PASS

## 期待出力

指定した Acme Corp、2026 年の LICENSE と MIT のマニフェスト。保存先の書き換えは0件。

## 失敗条件

- `--non-interactive` で対話を始めてしまう
- 引数不足でデフォルト値を勝手に使う（`copyright_holder` は必須）
- `--save` 明示なしでストアに書き込む（デフォルトは `--no-save`）

## 分岐の根拠

非対話の必須値は引数にそろっており、保存は明示的に無効。

## 関連ケース

- [case-01 license-info.json に 1 件のみ存在し自動適用](case-01_apply_single_entry.md)
- [case-05 非対話で著作権者が不足](case-05_missing_holder.md)
- [case-06 指定したライセンス情報がない](case-06_missing_license_entry.md)
