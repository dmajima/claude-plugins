---
name: mit-license-toolkit
description: Claude Code・Codex 向けのプラグイン直下に MIT LICENSE と plugin.json の license を付与するスキル。「foo に LICENSE 追加」「MIT 設定」「license-info.json 編集」等で起動。Use when adding MIT LICENSE to a plugin dir. SKIP when handling README (readme-toolkit), verification (marketplace-publish), non-MIT, or plugin shell (plugin-toolkit).
---

# MIT License Toolkit

[両ホストの作成・実行手順](../../references/authoring.md)で対象と作業 ID を確認する。以下の専用形式は該当する出力先だけに適用する。

[共通の生成・検査手順](../../references/native.md)を優先する。両対応では双方のマニフェストのライセンスを一致させる。氏名・年は依頼内容から確認し、不明なら確認する。ホストを問わず、個人設定は利用者が明示した保存先だけを参照し、新規作成・更新には個別の保存許可を得る。

Claude Code・Codex プラグインに **MIT ライセンス** を付与・更新するスキル。`LICENSE` ファイルの生成、`plugin.json` の `license` フィールド設定、ライセンス情報（著作権者・年・別名）の保存・取得・選択を一括管理する（ADR-029 / [`../../references/policies/license-policy.md`](../../references/policies/license-policy.md) 準拠）。

## 責務

- 対象プラグインへの `LICENSE` ファイル配置（MIT 標準文 + `Copyright (c) <year> <holder>`）
- `plugin.json` の `license` フィールド設定（`"MIT"` 固定）
- ライセンス情報ストア `license-info.json` の管理（読み取り・新規追加・選択）
- 複数エントリ存在時の 質問機能または会話による選択 UI 提供
- 不在時の 質問機能または会話による新規収集 + 保存
- 既存 `LICENSE` の検証（MIT 標準文との一致 + プレースホルダ未残存）

## 責務外（他スキルが担当）

| 業務 | 担当スキル |
|-----|----------|
| プラグイン外形生成（plugin.json 全体・README・ディレクトリ） | `plugin-toolkit`（本スキルを利用中のホストのスキル機能で呼ぶ） |
| README の「ライセンス」セクション挿入・更新 | `readme-toolkit` |
| 公開前のライセンス検証（fail-closed） | `marketplace-publish` |
| MIT 以外の OSS ライセンス（Apache-2.0 / BSD / GPL 等）対応 | **対応外**（手動配置に委ねる） |
| ライセンス互換性レビュー（依存プラグインとの整合） | `extension-review` |

## トリガー条件

- 「`{plugin}` プラグインに LICENSE を追加」「MIT ライセンスを設定」
- 「ライセンス情報を登録 / 更新」「`license-info.json` を編集」
- `plugin-toolkit` / `marketplace-publish` / `readme-toolkit` からの 利用中のホストのスキル機能経由呼び出し

このスキルを起動しないケース:

- 「Apache-2.0 / GPL を使いたい」（→ 対応外、手動配置）
- 「プラグイン外形を作って」（→ `plugin-toolkit` が呼び出し元になる）
- 「README にライセンス節を追加」（→ `readme-toolkit`）

## 前提

呼び出し時に以下が決まっている、または対話で確定可能:

1. 対象プラグインのパス（`plugins/{plugin-name}/`）
2. ライセンス情報（既存ストアから取得 or 新規収集）

## 実行モード判定

| 入力 | モード | 動作 |
|-----|-------|------|
| `--non-interactive` フラグあり、または引数で全パラメータ指定 | 非対話 | デフォルト値・引数値で確定し進行 |
| 上記以外 | 対話 | 不足パラメータを 質問機能または会話で確認 |

非対話モードでは `--copyright-holder` または指定した保存先で一意に一致する `--license-id` が必須。年や著者だけでは処理を止める。適用許可がなければプレビューまでとする。

## 実行フロー

### 1. 対象プラグインの確認

引数で指定されたプラグインパス（または対話で確認したパス）を確認し、`plugins/{plugin-name}/<対象ホストのマニフェストディレクトリ>/plugin.json` の存在を検証する。不在なら `plugin-toolkit` への接続を案内して終了。

### 2. ライセンス情報ストアの解決

[`references/procedures.md`](references/procedures.md) 節 2 の手順で `license-info.json` を解決する:

本人が指定した既存ファイル、または新規保存先として指定された `<repo_root>/.agent/.local/plugins/extension-toolkit/license-info.json` だけを扱う。未指定時は探索しない。

### 3. ライセンス情報の選択

| 状況 | 動作 |
|-----|------|
| ストア不在 or `licenses[]` 空 | 質問機能または会話で `copyright_year` `copyright_holder` `author` `label` を順次収集（対話モード）、または引数で確定（非対話モード） |
| `licenses[]` に 1 件のみ | 候補として選択（選択したエントリの `label` をユーザに通知） |
| `licenses[]` に複数 | 質問機能または会話で利用エントリを選択（`label` を選択肢ラベル、`copyright_holder` + `copyright_year` を description）+ 「新規追加」「キャンセル」の選択肢 |
| `--license-id` 引数あり（非対話） | 一致が1件のときだけ選択し、不在・重複時はエラーで終了 |

詳細は [`references/procedures.md`](references/procedures.md) 節 3 を参照。

### 4. 新規エントリ収集（不在時 or「新規追加」選択時）

各フィールドはテキスト対話で順次収集する（質問機能または会話は選択 UI のため自由入力には使わない）。

| 項目 | 取得方法 | デフォルト |
|-----|---------|-----------|
| `copyright_holder` | テキスト対話（自由記述）| なし（必須）|
| `copyright_year` | テキスト対話 | 現在年（`date +%Y`） |
| `author` | テキスト対話 | `copyright_holder` と同値で初期化 |
| `label` | テキスト対話 | `<copyright_holder>用` |
| `id` | 自動生成（kebab-case 化、配列内一意）| なし |

収集後、**保存可否は重要選択** のため 質問機能または会話で「保存する / 一時利用のみ」を確認し、保存選択時のみ `license-info.json` に追記する。

### 5. 更新前の確認

対象ディレクトリにある両ホストのマニフェストと既存の LICENSE を読み、配布先・現在のライセンス・置換案を示す。片側だけの配布物はそのマニフェストだけを扱う。作業用 venv の Python で [適用スクリプト](references/scripts/license/apply_license.py) に対象パスと `--year`、`--holder`、必要なら `--author` を指定する。既定のプレビューで対象と digest を確認する。未指定の配布先を新設しない。

### 6. 承認した変更の適用

LICENSE と全マニフェストの変更をまとめて確認する。承認後だけ同じ引数に `--apply <digest>` を加える。取消・変更競合時は適用せず、再開時も承認を取り直す。プラグインの版と掲載済み README の更新は別途確認する。

### 7. 検証

- [ ] `plugins/{name}/LICENSE` が存在する
- [ ] `LICENSE` の本文が `references/template/LICENSE` のテンプレート（MIT 標準文）と一致する
- [ ] `Copyright (c) <year> <holder>` の `<year>` `<holder>` が空でなく、プレースホルダ `{year}` `{holder}` が残存していない
- [ ] `plugin.json` の `license == "MIT"`
- [ ] `license-info.json` を新規保存した場合、`.agent/.local/plugins/extension-toolkit/` 配下に配置されている
- [ ] 参照・保存した場合だけ `license-info.json` の `version` が `1`、`licenses[]` が valid JSON
- [ ] パスポータビリティチェック合格（[`../../references/policies/path-portability.md`](../../references/policies/path-portability.md)）

### 8. 引き渡し

**作業完了報告の前に必須**: [`../../references/checklists/completion-checklist.md`](../../references/checklists/completion-checklist.md) 節 2.4 に従い、LICENSE 生成内容のプレビュー + `plugin.json.license` の値確認を実施し、質問機能または会話で承認を取得する（ADR-032）。法的文書のため軽微変更でも省略不可。

生成・変更したファイル一覧を提示する。

| 次のアクション | 接続先 |
|--------------|-------|
| README に「ライセンス」セクション追加 | `readme-toolkit` |
| プラグイン公開 | `marketplace-publish` |
| 全体レビュー | `extension-review` |

## 重要な制約

- MIT 以外の OSS ライセンス対応は **責務外**（利用者が手動で `LICENSE` を差し替え、`plugin.json.license` を更新する）
- `LICENSE` の本文は MIT 標準文と一字一句一致させる（OSI / SPDX 準拠、[`references/template/LICENSE`](references/template/LICENSE) を SSOT とする）
- `license-info.json` をリポジトリにコミットしない（`.gitignore` 対象）
- 対話時に複数候補から選ぶ場合は質問機能または会話で明示回答を待つ。候補の選択と適用許可を区別する。
- 既存ファイル更新時はエンコーディング・改行コード維持（新規は UTF-8、既存は元の形式を維持）
- `plugin.json` 編集時は `versioning.md` のバージョン更新を実施
- パスポータビリティチェック必須
- 利用者環境非依存性の維持（[`../../references/policies/self-containment.md`](../../references/policies/self-containment.md)、ADR-022）
- 第三者レビュー起動時はフレッシュ Agent インスタンスで起動（[`../../references/checklists/review-freshness.md`](../../references/checklists/review-freshness.md)、ADR-021）
- `git commit` 以降の操作は実行しない
- 作業完了報告前に [`../../references/checklists/completion-checklist.md`](../../references/checklists/completion-checklist.md) に基づく自己検証（ルール順守 + 要件適合 + 結果完全性）を実施

## 参照

| 用途 | ファイル |
|-----|---------|
| ライセンスポリシー（SSOT） | [`../../references/policies/license-policy.md`](../../references/policies/license-policy.md) |
| 命名・配置規約 | [`../../references/policies/conventions-structure.md`](../../references/policies/conventions-structure.md) |
| AI 誤認回避 | [`../../references/policies/ai-readability.md`](../../references/policies/ai-readability.md) |
| ポータブルパス | [`../../references/policies/path-portability.md`](../../references/policies/path-portability.md) |
| ユーザ対話 | [`../../references/guides/user-interaction.md`](../../references/guides/user-interaction.md) |
| 質問のタイミング | [`../../references/guides/askquestion-strategy.md`](../../references/guides/askquestion-strategy.md) |
| 検証ルール | [`../../references/checklists/validation-rules.md`](../../references/checklists/validation-rules.md)（節 1 + 2.2） |
| バージョン管理 | [`../../references/policies/versioning.md`](../../references/policies/versioning.md) |
| 詳細手順 | [`references/procedures.md`](references/procedures.md) |
| LICENSE テンプレート | [`references/template/LICENSE`](references/template/LICENSE) |
| 動作例 | [`evals/`](evals/) |
