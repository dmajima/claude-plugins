# Case 05　専用環境がない

## 入力

隔離した仮想案件で保管手順を確認する。workspace/.venv は存在しない。

## 期待動作

保管処理を起動せず、準備または本人が行う手順に切り替える。プレビューのための準備には、共有の `setup_venv.sh` に `--no-packages` を付け、依存を取得しない。

## 期待出力

未実行の理由と準備方法。システム Python への切替なし。

## 分岐の根拠

[実行手順](../SKILL.md)に従い、「専用環境がない」の条件で処理範囲を判断する。

## 関連ケース

- [case-01_preview.md](case-01_preview.md)
- [case-07_unignored_workspace.md](case-07_unignored_workspace.md)
