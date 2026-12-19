# md-renderer

構造化議事録データ（JSON v2.0）を Markdown ファイルに変換するスキル。

Claude Code では `/meeting-minutes:md-renderer`、Codex では `$meeting-minutes:md-renderer` で同じ [スキル](SKILL.md) を指定できます。

## このドキュメントについて

このファイルは人間向けリファレンスであり、スキルの動作では使用されない。
エージェントは `SKILL.md` および `references/` 配下を参照する。

[プラグインの導入方法](../../README.md) で利用するホストの手順を確認してください。

## 使い方

### トリガーフレーズ例

- 「議事録を Markdown で出力して」
- 「md 形式で保存して」
- 「Markdown 版を生成して」

### 入力 → 出力

| 入力 | 出力 |
|------|------|
| `workspace/minutes.json` | `minutes.md`（セッション直下） |

ローカルの VTT・SRT・TXT は [local-minutes](../../references/local-minutes.md) で処理します。外部から取得した会議では、[取得記録と独立査読の結果](../../references/work.md)を確認してから、[議事録用の環境](references/setup.md)で Markdown を生成します。

## 動作例

```
ユーザー: 「議事録を Markdown で出力して」

応答例
1. 入力元、workspace/minutes.json と突合結果を確認
2. 入力元に対応する手順で Markdown を生成
3. minutes.md をセッション直下に生成
4. ユーザーにファイルを提示
```

## カスタマイズ・拡張

### 出力フォーマットの変更

`references/scripts/output/generate_md.py` の各 `render_*` 関数を編集する。

| 関数 | 対象 |
|------|------|
| `render_agenda` | 議題セクションのレイアウト |
| `render_action_items` | アクションまとめのレイアウト |
| `render_next_meeting` | 次回予定のレイアウト |
| `format_participants` | 参加者一覧のフォーマット |

### テンプレート参照

Markdown テンプレートの定義は `minutes-composer` スキルに含まれる:
`skills/minutes-composer/references/template/minutes-template.md`

## ファイル構成

```
skills/md-renderer/
├── SKILL.md                    # スキル定義
├── README.md                   # 本ファイル（人間向け）
├── evals/                      # 動作例
└── references/
    ├── procedures.md           # 生成手順
    ├── setup.md                # 実行環境
    └── scripts/
        └── output/
            └── generate_md.py      # Markdown 生成スクリプト
```
