# case-22 /update コマンドの非対話時のプロジェクト更新

/update コマンドの範囲を判定し、確認できない場合はプレビューで停止する。

## 入力

| 項目 | 値 |
|-----|------|
| 起動フレーズ | "/update" |
| モード | 非対話 |

## 期待動作

- plugin-updater スキルが target=current-project mode=normal で起動する
- 対象の候補だけを提示する。今回の明示承認がないため変更系 CLI と再試行は実行しない。

## 期待出力

| 出力 | 内容 |
|-----|------|
| 標準出力 | 対象の候補と承認待ちの理由。実更新 0 件 |

## 分岐の根拠

SKILL.md の実行モード判定で /update コマンド経由 → target=current-project に該当。

## 関連ケース

- case-02: target=current-project の基本ケース
