# ailead Connector

ailead の外部共有リンクから会議データを取得するコネクタスキル。

Claude Code では `/connector:ailead`、Codex では `$connector:ailead` で同じ [スキル](SKILL.md) を指定できます。

## このドキュメントについて

この README は人間向けのリファレンスです。Claude Code と Codex は実行時にこの README を参照せず、[スキル定義](SKILL.md) と参照資料に従います。

## 導入手順

[プラグインの導入方法](../../README.md) で利用するホストの手順を確認してください。

### 前提

- Claude Code または Codex に connector を導入済み
- Bash、Git、Node.js 22 以上、Python 3.9 以上。`requests` は[作業用仮想環境](references/setup.md)に導入します。
- 認証情報の登録は不要（ailead の外部共有リンクは公開アクセス）

### 起動方法

認証不要の外部共有ページを指定します。操作 ID は両ホストとも `ailead-read` です。ログインやパスワードが必要な共有には対応していません。

## 使い方

### トリガーフレーズ例

```
ailead の共有リンクからデータを取得して
https://dashboard.ailead.app/share/<share-key>
```

| ホスト | 明示起動の例 |
|---|---|
| Claude Code | `/connector:ailead-read https://dashboard.ailead.app/share/<share-key>` |
| Codex | `$connector:ailead operation=ailead-read https://dashboard.ailead.app/share/<share-key>` |

### 入力 → 出力の流れ

1. ailead 共有URL を入力
2. GraphQL API 経由でデータ取得
3. 取得に成功すると、作業先の `workspace/` 直下に4ファイルが保存されます。
   - `transcript.txt` — 文字起こし全文
   - `summary.md` — AI会議要約
   - `metadata.json` — 会議メタデータ
   - `response.json` — API レスポンス全文

既存の成果物が1件でもある場合は通信前に停止します。応答やメタデータには共有キーを含む URL や会議の内容が含まれることがあります。診断や進捗には転記しません。

## 動作例

### 入力

```
ailead のこの共有リンクからデータを取得して
https://dashboard.ailead.app/share/<share-key>
```

### 出力ファイル

```
.agent/.local/work/20260616_01_ailead_fetch/
├── progress.md            # タスクの状態・次の工程
└── workspace/
    ├── response.json      # GraphQL レスポンス全文
    ├── transcript.txt     # [00:01:23 - 00:01:45] 山田: こんにちは...
    ├── summary.md         # # 会議要約 ## 概要 ...
    └── metadata.json      # {"title": "...", "duration": 3600, ...}
```

## カスタマイズ・拡張

### operationHash の更新

既知のハッシュがすべて更新対象のエラー（HTTP 400 + `BAD_REQUEST` など）になった場合、JS チャンクから再抽出します。既知の候補がなければ直接再抽出します。拒否済みの値なら再送せず停止します。通信エラーや応答サイズ超過では再抽出しません。

既知の候補を手動で更新する場合は、確認済みの値を [取得スクリプト](references/scripts/fetch/fetch_share.py) の `KNOWN_HASHES` と [API 仕様](references/api-spec.md) の確認記録に反映します。

### fetch_share.py を変更した場合

[オフライン検証](evals/README.md) で、要求回数や終了状態、成果物と診断を確認します。

### 依存パッケージの追加

`requests` は [共通の依存定義](../../references/scripts/setup/requirements.txt) に含まれています。新規作業では `setup_venv.sh -WorkDir <workspace> -RequirementsPath <file>` を使用し、既存の環境に再導入する場合に限り `--install-existing` を指定します。

## ファイル構成

[評価一覧](evals/README.md) に入力例と期待結果をまとめています。

```
skills/ailead/
├── SKILL.md                          # スキル定義（両ホスト共通）
├── README.md                         # 人間向けリファレンス（本ファイル）
├── references/
│   ├── CLAUDE.md                     # 参照資料の索引
│   ├── api-spec.md                   # ailead API 仕様
│   ├── procedures.md                 # 実行手順
│   ├── setup.md                      # 環境構築手順
│   └── scripts/
│       ├── fetch/
│       │   ├── fetch_share.py        # データ取得スクリプト
│       │   ├── receipt.mjs           # 引き継ぐ4ファイルの版を照合
│       │   └── run.sh                # Bash 用の実行ラッパー
│       └── evals/
│           └── verify_offline.py     # 外部通信なしの検証スクリプト
└── evals/
    ├── README.md                     # ケース一覧と検証方法
    ├── case-*.md                     # 14件の入力例と期待結果
    └── demo.sh                       # 読み取り専用の構造検証
```

仮想環境の作成と削除には[プラグイン共通のスクリプト](../../references/scripts/setup/)を使います。
