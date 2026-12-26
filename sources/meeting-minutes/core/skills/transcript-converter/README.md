# transcript-converter

汎用の文字起こしテキスト・ファイル（VTT / SRT / Teams コピペ / プレーンテキスト等）をプラグイン共通の標準構造に変換するスキル。

## このドキュメントについて

本ファイルは人間向けリファレンスであり、スキルの動作では使用されない。

[プラグインの導入方法](../../README.md) で利用するホストの手順と、起動の書き方を確認してください。

## 使い方

文字起こしテキストを貼り付けるか、VTT/SRT ファイルのパスを提示して整形を依頼します。議事録まで作る場合は [Markdown の通し手順](../local-minutes/SKILL.md) または [Word 出力を含む通し手順](../minutes-composer/SKILL.md)を使います。

```
この文字起こしを整形して
（テキスト貼り付け）
```

```
作業フォルダの inputs/meeting.vtt を発話テキストに変換して
```

## 対応入力形式

| 形式 | 拡張子 / パターン | 自動判定 |
|------|-----------------|---------|
| WebVTT | `.vtt` | Yes |
| SRT | `.srt` | Yes |
| Teams コピペ | `名前 HH:MM` + 発言行 | Yes |
| ailead transcript.txt | `[HH:MM:SS - HH:MM:SS] 名前: テキスト` | Yes |
| プレーンテキスト | `.txt` / 直接入力 | Fallback |

出力は connector:ailead と共通の2ファイル（transcript.txt + metadata.json）に正規化される。

## ファイル構成

```
transcript-converter/
├── SKILL.md
├── README.md
├── references/
│   ├── procedures.md          # 変換手順
│   ├── setup.md               # 実行環境
│   └── format-detection.md    # 形式判定ロジック
└── scripts/
    └── convert/
        └── convert_transcript.py  # 変換スクリプト
```
