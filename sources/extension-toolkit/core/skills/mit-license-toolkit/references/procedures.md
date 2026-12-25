# 実行手順詳細

`mit-license-toolkit` の各フェーズの詳細手順。SKILL.md 本体から参照される。

## 1. 対象プラグイン確認

引数または対話で取得した `plugin-name` から以下を確認:

| 確認項目 | 動作 |
|---------|------|
| `plugins/{plugin-name}/<対象ホストのマニフェストディレクトリ>/plugin.json` 存在 | 不在なら `plugin-toolkit` への接続を案内して終了 |
| `plugin.json` が valid JSON | パース失敗ならエラー終了 |
| `plugin.json.name` がディレクトリ名と一致 | 不一致は警告のみ（修正は `plugin-toolkit` 担当） |

## 2. license-info.json 解決

### 2.1 指定された保存先の確認

未指定時はファイルを探さず、引数または対話で情報を取得する。指定時はその1か所に限定する。既存なら本人が指定した `license-info.json`、新規なら明示された `<repo_root>/.agent/.local/plugins/extension-toolkit/license-info.json` を使う。

リポジトリルートの判定は `git rev-parse --show-toplevel` を使用（git 不在時はカレントディレクトリから上方向に `.git` を探索）。

### 2.2 ファイル状態

| 状態 | 動作 |
|-----|------|
| 不在 | 新規収集フロー（節 4）へ |
| 存在・valid JSON・`licenses[]` 空 | 新規収集フロー（節 4）へ |
| 存在・valid JSON・`licenses[]` 1 件 | プレビュー（節 5）へ。適用したエントリの `label` をユーザに通知 |
| 存在・valid JSON・`licenses[]` 複数 | 選択フロー（節 3）へ |
| 存在・JSON パース失敗 | エラー終了（バックアップを案内、利用者に修正を委ねる） |

### 2.3 ディレクトリ作成

プロジェクトへの保存前に Git 除外・未追跡・リンクがないことを確認する。保存先を指定されていない場合は利用者の設定を探索せず、情報を引数または対話で受け取る。明示された新規保存時に親ディレクトリ `.agent/.local/plugins/extension-toolkit/` が不在なら自動作成する。

## 3. 選択フロー（複数エントリ存在時）

質問機能または会話で利用するエントリを選択する。キャンセル時は保存・適用せずに終了する。

```text
質問機能({
  questions: [{
    question: "どのライセンス情報を適用しますか？",
    header: "ライセンス選択",
    options: [
      // licenses[] の各エントリを展開
      { label: "<licenses[i].label>", description: "<copyright_holder> / <copyright_year>" },
      ...
      { label: "新規追加", description: "新しいライセンス情報を入力します" },
      { label: "キャンセル", description: "変更せずに中止します" }
    ],
    multiSelect: false
  }]
})
```

### 選択肢生成ルール

| 元エントリ | label | description |
|----------|-------|-------------|
| `licenses[i]` | `licenses[i].label`（不在時は `licenses[i].copyright_holder`） | `Copyright (c) <copyright_year> <copyright_holder>` |
| 新規 | `新規追加` | 新規エントリ収集フローへ遷移 |
| 中止 | `キャンセル` | 変更せずに終了 |

「新規追加」が選択された場合、節 4 の新規収集フローへ遷移し、収集完了後にプレビューへ進む。

`--license-id` 引数あり（非対話モード）の場合は、質問機能を呼ばず、保存先で `licenses[].id` が一意に一致する場合だけプレビューへ進む。保存先未指定、不一致、重複時はエラー終了。

## 4. 新規収集フロー

### 4.1 収集項目

| 項目 | 必須 | 取得方法 | デフォルト |
|-----|------|---------|-----------|
| `copyright_holder` | 必須 | テキスト対話（フリーテキスト） | なし |
| `copyright_year` | 必須 | テキスト対話 | 現在年（システム日付の年部分） |
| `author` | 任意 | テキスト対話 | `copyright_holder` と同値 |
| `label` | 推奨 | テキスト対話 | `<copyright_holder>用` |
| `id` | 必須 | 自動生成 | `copyright_holder` の kebab-case 化、衝突時は `-2` `-3` を付与 |

`質問機能` は **選択 UI** であり、自由入力には適さない。新規収集はテキスト対話で行うが、収集完了後の「保存可否」「保存先選択」は `質問機能` を使う（重要選択のため）。

### 4.2 保存可否確認

```text
質問機能({
  questions: [{
    question: "このライセンス情報を保存しますか？",
    header: "保存確認",
    options: [
      { label: "保存する", description: "<解決した license-info.json のパス> に保存し、次回以降も再利用できるようにします" },
      { label: "一時利用のみ", description: "今回のみ適用し、ストアには保存しません" }
    ],
    multiSelect: false
  }]
})
```

「保存する」選択時のみ `license-info.json` の `licenses[]` に追記する。既存ファイルがあれば追記、不在なら新規作成（`version: 1`、`licenses: [新規エントリ]`）。

### 4.3 非対話モード

`--non-interactive` で `--license-id` を使わない場合は、`--copyright-year` `--copyright-holder` `--author` `--save` 引数で確定する。`--copyright-holder` 不足時はエラー終了。`--save` のデフォルトは `--no-save`（誤書き込み防止）。

## 5. 更新前の確認

対象ディレクトリにある両ホストのマニフェストと既存の LICENSE を読み、配布先・現在のライセンス・置換案を示す。片側だけの配布物はそのマニフェストだけを扱う。作業用 venv の Python で [適用スクリプト](../scripts/license/apply_license.py) に対象パスと `--year`、`--holder`、必要なら `--author` を指定する。既定のプレビューで対象と digest を確認する。未指定の配布先を新設しない。

## 6. 承認した変更の適用

LICENSE と全マニフェストの変更をまとめて確認する。承認後だけ同じ引数に `--apply <digest>` を加える。取消・変更競合時は適用せず、再開時も承認を取り直す。プラグインの版と掲載済み README の更新は別途確認する。

## 7. 検証

完了前に以下を確認（[`../../../references/checklists/completion-checklist.md`](../../../references/checklists/completion-checklist.md) の自己検証フォーマットに従って報告）:

- [ ] `plugins/{name}/LICENSE` 存在
- [ ] `LICENSE` 本文が MIT 標準文（[`template/LICENSE`](template/LICENSE)）と一致
- [ ] `Copyright (c) <year> <holder>` の `<year>` `<holder>` 空でなく、プレースホルダ未残存
- [ ] `plugin.json.license == "MIT"`
- [ ] `license-info.json`（保存した場合）が valid JSON、`version: 1`、`licenses[]` 1 件以上
- [ ] パスポータビリティ合格（[`../../../references/policies/path-portability.md`](../../../references/policies/path-portability.md)）
- [ ] エンコーディング UTF-8 / 改行 LF

## 8. エラーハンドリング

| エラー | 対応 |
|-------|------|
| 対象プラグイン不在 | `plugin-toolkit` への接続を案内して終了 |
| `license-info.json` JSON パース失敗 | 利用者にバックアップ + 手動修正を案内、新規収集は実施しない |
| `--license-id` 不一致（非対話） | エラーで終了、利用可能 ID 一覧を提示 |
| 既存 LICENSE が他ライセンス、利用者がキャンセル | 警告のみ、LICENSE は変更しない（責務外として記録） |
| `plugin.json` 書き込み失敗 | エラーで終了。LICENSE は配置済みのまま `plugin.json` 未更新で停止する（**partial-commit**、再実行で収束可能。真のロールバックは行わず、利用者の手動修正または再実行に委ねる）|
