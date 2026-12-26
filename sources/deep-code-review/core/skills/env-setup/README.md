# env-setup スキル

deep-code-review プラグインが利用する 操作ごとに必要な外部ツール のインストール・確認を集約するスキル。

Claude Code では `/deep-code-review:env-setup`、Codex では `$deep-code-review:env-setup` で同じ [スキル](SKILL.md) を指定できます。

## このドキュメントについて

この README は人間向けのリファレンスです。Claude Code と Codex は実行時にこの README を参照せず、[スキル定義](SKILL.md) と参照資料に従います。

[プラグインの導入方法](../../README.md) で利用するホストの手順を確認してください。

## 提供機能

- 外部ツール（gh / az / azure-devops 拡張 / csharp-ls / typescript-language-server / Node.js / Python / .NET SDK / PowerShell 7）の存在確認・インストール
- 他スキル（pr-review / code-review-* 等）からの「ツール不足を解消して」依頼への対応
- 管理対象ツールカタログの一元管理

## 使い方

### トリガーフレーズ例

- 「環境構築して」
- 「必要なツールをインストールして」
- 「gh をインストールして」
- 「Azure DevOps のセットアップをして」
- 「PR レビューに必要なツールを揃えて」

### 実行モード判定

| モード | トリガー | 動作 |
|--------|---------|------|
| 確認モード（既定） | ツール名のみ指定 | OS に合わせて存在を確認し、不足を報告 |
| インストールモード | 「インストールして」明示 | 確認後にユーザー承認を取り、`winget` 等で実行 |

### 他スキルからの依頼

現在の接続で必要な操作が可能なら追加の CLI は不要です。別のスキルは、本人が選んだ経路で不足するツールだけを確認します。委譲は導入の承認にはなりません。

```
invoke(skill: "env-setup", args: "verify gh")
```

## ファイル構成

[評価一覧](evals/README.md) に入力例と期待結果をまとめています。

```
sources/deep-code-review/core/skills/env-setup/
├── SKILL.md                              # 担当エージェントが実行時に読むスキル定義
├── README.md                             # 本ファイル（人間向け）
├── evals/                                # 動作例と期待結果
└── references/
    ├── checklist.md                      # ルール ID 達成チェックリスト（U/E 軸）
    └── tools-catalog.md                  # 管理対象ツールの詳細カタログ
```

## カスタマイズ

### 新しいツールを管理対象に追加する

1. `references/tools-catalog.md` に用途・インストール方法・確認コマンドを追加
2. `SKILL.md` の管理対象一覧表に追記
3. 利用元スキルから「不足時は env-setup を呼ぶ」と参照

### Windows 以外への対応

macOS や Linux は `command -v` 等で確認します。[ツールカタログ](references/tools-catalog.md) に従い、現地の OS に対応した方法を確認できる場合に限り、本人の承認後に導入します。

## スコープ外

- ツールの利用方法（各スキル側で文書化）
- プロジェクト固有の依存関係（`dotnet restore` / `npm install`）
- 認証情報の管理（登録・保存は本人の非公開端末で実施。外部接続時の取得は connector が解決）
- 自動的な管理者権限昇格
