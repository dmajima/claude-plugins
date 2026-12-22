# mit-license-toolkit

Claude Code・Codex の単独配布と併用に対応。既存マニフェストをすべて確認し、初回はプレビューだけを行います。更新は変更範囲を承認した後に同じ引数と `--apply <digest>` を指定します。

Claude Code と Codex 向けのプラグインに MIT ライセンス（`LICENSE` ファイル + `plugin.json` の `license` フィールド）を付与・更新するスキル。プロジェクトごとのライセンス情報（著作権者・年・別名）を `license-info.json` で管理し、複数ある場合は質問機能または会話で選択します。

## このドキュメントについて

この README は人間向けのリファレンスです。Claude Code と Codex は実行時にこの README を参照せず、[スキル定義](SKILL.md) と参照資料に従います。

## 導入手順

[プラグインの導入方法](../../README.md) で利用するホストの手順を確認してください。

### 前提

- Claude Code または Codex がインストール済み
- `extension-toolkit` プラグインがインストール済み（本スキルは同プラグイン同梱）

### 起動方法

以下のフレーズで自動起動します:

- 「`{plugin}` プラグインに LICENSE を追加」
- 「MIT ライセンスを設定」
- 「`license-info.json` を編集」

Claude Code では `/extension-toolkit:mit-license-toolkit`、Codex では `$extension-toolkit:mit-license-toolkit` を指定します。Claude Code では `/extension-toolkit:extension license {plugin-name}` も使えます。`plugin-toolkit` / `marketplace-publish` / `readme-toolkit` から利用中のホストのスキル機能経由で自動的に呼び出されます。

## 利用方法

### 最小例

ユーザ:
> `dev-toolkit` プラグインに MIT ライセンスを追加して

応答の要約
> 指定した情報を確認し、複数あれば利用する登録を選択します。`plugins/dev-toolkit/LICENSE` と対象マニフェストの変更案を表示します。承認した場合のみ同じ引数と `--apply <digest>` を指定して適用します。

### 応用例

| 目的 | フレーズ | 動作 |
|-----|---------|------|
| 既存プラグインへの LICENSE 追加 | "`foo` に MIT ライセンスを追加" | `LICENSE` 配置 + `plugin.json.license` 設定 |
| ライセンス情報の新規登録 | "ライセンス情報を登録" | `license-info.json` に新規エントリ追加 |
| 複数登録から選択 | "`foo` に LICENSE を追加" | 質問機能または会話で利用エントリを選択 |
| 既存 LICENSE の検証・修正 | "`foo` の LICENSE を確認" | MIT 標準文との照合、不一致なら修正提案 |

### 非対話モード

```text
/extension license <plugin-name> --non-interactive --license-id <id>
/extension license <plugin-name> --non-interactive --copyright-year 2026 --copyright-holder "Acme Corp"
```

| フラグ | 内容 |
|-------|------|
| `--non-interactive` | 対話を抑制、引数で全パラメータ確定 |
| `--license-id <id>` | `license-info.json` の特定エントリを直接適用 |
| `--copyright-year <year>` | 著作年を指定 |
| `--copyright-holder <name>` | 著作権者を指定 |
| `--author <name>` | プラグイン作者名を指定（省略時 holder と同値） |
| `--save` / `--no-save` | 新規収集時にストアへ保存するか |

## ライセンス情報の保持

| 優先 | パス |
|-----|------|
| 1（リポジトリ配下） | `<repo_root>/.agent/.local/plugins/extension-toolkit/license-info.json` |
| 2（リポジトリ外） | 本人が明示した既存の `license-info.json` |

リポジトリ内では `.agent/.local/` の Git 除外と未追跡を確認し、リンクがある場合は停止します。保存先の指定がなければ利用者の設定を探索せず、引数または対話で確認します。

### ファイル形式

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

## カスタマイズ・拡張

| やりたいこと | 編集対象 |
|------------|---------|
| LICENSE 本文の調整 | `references/template/LICENSE`（MIT 標準文と一致必須） |
| 適用ロジックの変更 | `references/scripts/license/apply_license.py` |
| 実行手順の追加・改修 | `references/procedures.md` |
| 動作例の追加 | `evals/` |

MIT 以外のライセンス対応は本スキルの責務外です。利用者が `LICENSE` を手動で差し替え、`plugin.json` の `license` を更新してください。

## ファイル構成

[評価一覧](evals/README.md) に入力例と期待結果をまとめています。

```text
plugins/extension-toolkit/skills/mit-license-toolkit/
├── SKILL.md
├── README.md
├── references/
│   ├── procedures.md                       # 実行手順詳細
│   ├── scripts/
│   │   └── license/
│   │       ├── apply_license.py            # LICENSE 配置 + plugin.json 更新
│   │       └── verify_license.py           # LICENSE 検証（公開前 fail-closed 用）
│   └── template/
│       └── LICENSE                         # MIT 標準文テンプレート（SSOT）
└── evals/                                  # 動作例と期待結果
```

## 関連スキル

| スキル | 関係 |
|-------|------|
| `plugin-toolkit` | プラグイン外形作成時に本スキルを呼び出す |
| `marketplace-publish` | 公開前に LICENSE / `plugin.json.license` を fail-closed 検証、不備時に本スキルへ接続 |
| `readme-toolkit` | プラグイン README に「ライセンス」セクションを挿入 |
| `extension-review` | レビュー対象プラグインの LICENSE 整備状況を確認 |

## 関連リンク

- ADR-029: [`../../references/architecture/decisions-001-010.md`](../../references/architecture/decisions-001-010.md)
- ライセンスポリシー: [`../../references/policies/license-policy.md`](../../references/policies/license-policy.md)
- MIT 標準文の出典: https://opensource.org/licenses/MIT / https://spdx.org/licenses/MIT.html

## ライセンス

[MIT License](../../LICENSE) の下で配布されています。
