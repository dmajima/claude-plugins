# references/ ディレクトリ（人間向けインデックス）

この README は[導入ガイド](../README.md)を補う人間向けの索引です。エージェントは実行時にこの README を参照せず、各スキルの手順と同梱資料を使います。

## 構成

| パス | 内容 |
|------|------|
| [design-principles.md](design-principles.md) | 設計観点・リスクヘッジ・データフローの言語横断ルール（SSOT） |
| [conventions-resolution.md](conventions-resolution.md) | コーディング規約の優先順位解決（プロジェクト独自規約 > デファクト） |
| [scripts/conventions/read.mjs](../scripts/conventions/read.mjs) | 共通索引と規約の読取 |
| [work.md](work.md) | 対象リポジトリ内での進捗記録と再開、作業 ID を採れないときの進め方、機密情報の確認 |
| [host.md](host.md) | ホストごとに違う、質問・スキル・担当の扱い（配布先ごとに内容が違う） |
| [language-detection.md](language-detection.md) | 言語・フレームワーク検出手順 |
| [skill-index.md](skill-index.md) | 検出マーカーと言語スキルの対応表（SSOT） |
| [frameworks/](frameworks/) | 言語横断フレームワークプロファイル（React / Vue / Node / frontend-tooling / ORM） |
| [template/](template/) | ワークフロー成果物テンプレート 7 種 |
| [language-skill-template.md](language-skill-template.md) | 言語スキル追加ガイド |

## SSOT と言語スキルの分担

| 知識 | 置き場所 |
|------|---------|
| 設計観点・リスク・データフロー / 規約解決 / 検出手順 / テンプレート | 本ディレクトリ（SSOT） |
| 言語固有の規約・コード構造・ツールチェーン | `skills/coding-{lang}/references/` |
| 単一言語専用 FW（.NET / Python Web / PHP Web） | 該当言語スキル内の `references/frameworks/` |
| 言語横断 FW（React / Vue / Node / frontend-tooling / ORM） | 本ディレクトリの `frameworks/` |

## 言語スキル一覧（デファクト規約）

| 言語スキル | 準拠するデファクト規約 |
|-----------|---------------------|
| `coding-csharp` | Microsoft C# Coding Conventions / .NET Naming Guidelines |
| `coding-python` | PEP 8 / PEP 257 |
| `coding-javascript` | Prettier デフォルト + 広く採用される慣習 |
| `coding-typescript` | TypeScript 公式 + typescript-eslint 慣習 |
| `coding-html` / `coding-css` | Google HTML/CSS Style Guide |
| `coding-php` | PSR-1 / PSR-12 / PER Coding Style |
| `coding-sql` | 広く受け入れられた慣習 + 各 DBMS 公式仕様（MySQL / SQL Server / PostgreSQL） |

## 拡張方法

1. [language-skill-template.md](language-skill-template.md) に従い `skills/coding-{lang}/` を作成する
2. [skill-index.md](skill-index.md) に検出マーカーを登録する
3. 複数言語で共有する FW は `frameworks/` に、単一言語専用 FW は言語スキル内に配置する
