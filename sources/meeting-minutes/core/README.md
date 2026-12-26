# meeting-minutes

文字起こし・字幕または取得を許可された ailead 共有リンクから議事録を作成し、原文と突合して Markdown または Word に出力するプラグインです。動画・音声ファイルの直接の文字起こしには対応していません。

## このドキュメントについて

この README は人間向けのリファレンスです。Claude Code と Codex は実行時にこの README を参照しません。両ホストのローカル議事録は [同じスキル](skills/local-minutes/SKILL.md) と [処理手順](references/local-minutes.md) を使用します。

## Codex CLI

このリポジトリ直下で実行します。

```sh
codex plugin marketplace add .
codex plugin add meeting-minutes@dmajima-codex-plugins
```

対象プロジェクトで新しいセッションを開始し、`$meeting-minutes:local-minutes` と既存のタスク ID、`inputs/会議.vtt` などのファイル名を指定します。例として「この会議の議事録を作成し、担当と期限を確認してください」と依頼できます。

- `.agent/.local/work/<ID>/progress.md` と同じフォルダにある `inputs/` に、利用を許可した VTT、SRT またはテキストを置きます。作業用 `workspace/.venv/` の Python 3.9 以上を使用し、追加のライブラリは不要です。
- `workspace/transcript.txt` と `workspace/metadata.json` を生成し、全文から議題と決定を構造化して `workspace/minutes.json` と突合記録を残します。成果物はタスク直下の `minutes.md` です。既存のファイルは上書きしません。
- 個別工程には `transcript-converter`、`minutes-composer`、`minutes-reviewer`、`md-renderer`、`docx-renderer` も使えます。Word 出力には専用の入力形式と依存ライブラリが必要です。通し処理は `$meeting-minutes:minutes-composer minutes-docx` または `minutes-md` を指定します。外部入力は別途許可と利用可能な接続を確認し、共有は自動で行いません。

## Claude Code の導入手順

### マーケットプレイス経由（推奨）

```text
/plugin marketplace add https://github.com/dmajima/claude-plugins
/plugin install meeting-minutes@dmajima-claude-plugins
```

### ローカル複製

```bash
git clone https://github.com/dmajima/claude-plugins <local-path>
/plugin marketplace add <local-path>
/plugin install meeting-minutes@dmajima-claude-plugins
```

### 自動更新の有効化

`~/.claude/settings.json` に以下を追加:

```json
{
  "extraKnownMarketplaces": {
    "dmajima-claude-plugins": {
      "source": { "source": "github", "repo": "dmajima/claude-plugins" },
      "autoUpdate": true
    }
  }
}
```

## 入力別の依存関係

ローカルの文字起こしは両ホストとも単独で処理できます。ailead の取得を依頼された場合だけ、[取得条件](skills/minutes-composer/references/steps/ailead-flow.md)を確認します。未導入なら本人が選択した場合に限り、利用中のホストで次のコマンドを使います。自動導入はしません。

| 対象 | 追加する場合のコマンド |
|---|---|
| Claude Code | `/plugin install connector@dmajima-claude-plugins` |
| Codex | `codex plugin add connector@dmajima-codex-plugins` |

取得手段や許可がない場合、外部取得は未実施と記録します。既に提供された文字起こしを使う場合は入力元を確認してローカル手順に進みます。

| 外部ツール | 用途 | 必須 |
|-----------|------|------|
| Python 3.9+ | スクリプト実行 | 必須 |
| ffmpeg | HLS 動画ダウンロード | 任意 |

### 作業用の Python 環境

[環境準備](scripts/setup/setup_venv.sh) を使う場合は Bash、Node.js 22 以上、Git と Python を用意します。`-WorkDir <workspace> -RequirementsPath <file>` で[入力元に対応する作業先](references/work.md#仮想環境の選択)と [依存定義](scripts/setup/requirements.txt) を指定します。ローカルの Markdown 生成は `workspace/.venv` の標準ライブラリだけで実行できます。

外部から取得した会議を Markdown または Word に出力するときは、同じ作業の `workspace/meeting-minutes/workspace` を `-WorkDir` に指定します。議事録の生成と再開にはその直下の `.venv` を使います。取得用の環境と `workspace/` 直下の入力4件はそのまま保持します。

既存の環境は保持します。依存を再導入する場合のみ `--install-existing` を指定してください。[整理](scripts/setup/teardown_venv.sh) は `-WorkDir <workspace>` で対象を確認できます。削除には所有印と `--apply` が必要です。

## Claude Code の使い方

ローカルの Markdown 出力は `/meeting-minutes:local-minutes` で同じタスクを再開できます。

### ailead 共有リンクから議事録を作成

```
ailead の共有リンクから議事録を作成してください。
https://dashboard.ailead.app/share/...
```

処理フロー: `connector:ailead` → `minutes-composer` → `minutes-reviewer` → `md-renderer` or `docx-renderer`

### VTT / SRT / テキストファイルから議事録を作成

```
この文字起こしから議事録を作成してください。
（VTT ファイル / SRT ファイル / テキストを貼り付け or パスを指定）
```

Markdown は両ホストで `local-minutes` の[共通手順](references/local-minutes.md)を使います。`/meeting-minutes:minutes-md` からローカル入力を渡した場合も同じ経路で処理します。

Word は Claude Code で `transcript-converter` → `minutes-composer` → `minutes-reviewer` → `docx-renderer` の順に処理します。

### 出力形式を指定して作成

```
/meeting-minutes:minutes-md     → Markdown 出力
/meeting-minutes:minutes-docx   → Word 出力
```

## 対応入力形式

| 形式 | 説明 |
|------|------|
| ailead 共有リンク | GraphQL API 経由で文字起こし・要約・参加者を自動取得 |
| WebVTT (.vtt) | Teams 等の文字起こしエクスポート（発話者タグ対応） |
| SRT (.srt) | 汎用字幕ファイル |
| Teams コピペ | Teams の文字起こしパネルからのコピーペースト |
| プレーンテキスト | 任意のテキスト（発話者・タイムスタンプは推定） |

## 出力ファイル

### 最終成果物（セッション直下）

| ファイル | 説明 |
|---------|------|
| `minutes.md` | 完成した議事録 Markdown ファイル |
| `minutes.docx` | 完成した議事録 Word ファイル |

### 中間成果物（workspace/）

| ファイル | 説明 |
|---------|------|
| `workspace/minutes.json` | 構造化議事録データ（中間形式） |
| `workspace/transcript.txt` | 標準形式の文字起こし全文 |
| `workspace/metadata.json` | 会議メタデータ |
| `workspace/response.json` | ailead GraphQL レスポンス（ailead ソースのみ） |
| `workspace/summary.md` | AI 会議要約（ailead ソースのみ） |
| `workspace/verification-log.md` | 突合検証ログ |
| `workspace/review-result.json` | 独立レビューを行う場合の検証結果データ |

## スキル構成

| スキル | 責務 |
|-------|------|
| `local-minutes` | 両ホスト共通のローカル入力・構造化・突合・Markdown 出力 |
| `minutes-composer` | 文字起こしから構造化議事録データ（JSON）を作成 |
| `transcript-converter` | VTT / SRT / テキストを標準形式に変換 |
| `md-renderer` | 構造化データを Markdown に変換 |
| `docx-renderer` | 構造化データを docx（Word）に変換 |
| `minutes-reviewer` | 議事録と文字起こしの突合検証（フレッシュ起動） |

## コマンド

| コマンド | 説明 |
|---------|------|
| `/meeting-minutes:minutes-md` | 議事録をフルパイプラインで作成し Markdown 出力 |
| `/meeting-minutes:minutes-docx` | 議事録をフルパイプラインで作成し Word 出力 |

## 技術スタック

| パッケージ | 用途 |
|-----------|------|
| `python-docx` | Word ファイル生成 |

## 導入手順

<!-- generated:host -->

## 動作要件

<!-- generated:requirements -->

## ライセンス

[MIT License](LICENSE) の下で配布されています。
