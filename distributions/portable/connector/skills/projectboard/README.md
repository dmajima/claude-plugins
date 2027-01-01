# projectboard スキル

HUE ProjectBoard（Works Applications のプロジェクト管理 SaaS / `*.pm.apps.worksap.com`）の
WBS タスクを操作するスキル。タスクの読み取り・追加・更新と、スケジュールシート全体の構造解析
（WBS ツリー・依存関係・クリティカルパス分析）に対応する。

起動の書き方はホストによって違います。[プラグインの README](../../README.md) の導入手順を確認してください。

## このドキュメントについて

この README は人間向けのリファレンスです。エージェントは実行時にこの README を参照せず、[スキル定義](SKILL.md) と参照資料に従います。

## 責務（要約）

| 機能 | 内容 |
|------|------|
| タスク読み取り | シート特定 → タスクツリー取得 → 特定タスク参照 / 一覧 CSV 化（標準 10 列 / シート列定義からの全列動的生成） |
| シート構造解析 | WBS ツリー・依存関係（先行 → 後続）・クリティカルパス（CPM: total float）・サマリのレポート生成 |
| タスク追加 | updateNodeContent の addNodes による新規タスク / パッケージ / マイルストーン作成（親・挿入位置指定可） |
| タスク更新 | updateNodeContent によるフィールド単位更新（タイトル・ステータス・進捗・日付・担当者・先行タスク等） |

## 導入手順

[プラグインの導入方法](../../README.md) で利用するホストの手順を確認してください。

### 前提

- Bash 4 以上（Windows では Git Bash） / curl 7.55 以上 / jq 1.6 以上 / Python 3.11 以上 / Node.js 24 以上。Git のリポジトリの中では Git 2.26 以上も使います
- credentials-manager プラグイン（認証情報の一元管理。**オプション** — 未導入でも 明示指定したストアまたは本人の非公開端末で設定可能）

### 事前準備（認証情報・任意）

環境変数 `PB_EMAIL` と `PB_PASSWORD` に対象テナントのログインメールとパスワードを、`PB_PASSWORD_HOST` にテナントのホスト（`<テナント>.pm.apps.worksap.com`）を設定してから、ホストを起動します（[設定のしかた](../../README.md#認証の準備)）。会話ではログインメールやパスワードを求めません。既存ストアを明示指定する場合は、対象と保存先を確認したうえで次の `hue-projectboard` エントリを設定します。ストアは登録の有無の確かめに使い、値は取り出しません。

```json
{
  "credentials": {
    "hue-projectboard": {
      "type": "password",
      "username": "<ログインメールアドレス>",
      "value": "<パスワード>",
      "auth_method": "form:email:password",
      "domains": ["<tenant>.pm.apps.worksap.com", "pm.apps.worksap.com"]
    }
  }
}
```

## 使い方

### 操作の指定

操作を明示するときは、スキルに `operation=<操作 ID>` と、対象・依頼内容を渡します。

| 操作 ID と引数 | 操作 |
|---------|------|
| `projectboard-read <URL or タスク指定>` | タスクの読み取り（読み取り専用） |
| `projectboard-sheet <URL or シート指定>` | シート全体の構造解析・クリティカルパス（読み取り専用） |
| `projectboard-post <シート + タスク内容>` | タスクの追加 |
| `projectboard-update <タスク + 変更内容>` | タスクの更新 |

### 自然言語

- 「ProjectBoard の外部WBS シートのタスクを CSV にして」
- 「https://example-tenant.pm.apps.worksap.com/wbs/project/abcD...//issue/xYzW のクリティカルパスを分析して」
- 「SAMPLE-67 のステータスを実行中に変更して」

## 動作例

入力: 「このシートのスケジュール構造を解析して <シートURL>」

1. 本人が指定した `credentials.json` の `hue-projectboard` を確認 → フォームログイン
2. URL から tenant / urlKey / sheetCode を抽出 → urlKey を UUID に変換
3. シート一覧からシートを特定 → タスクツリー取得（187 タスク等）
4. `analyze_schedule.py` が Markdown レポートを生成:
   - サマリ（type / status 内訳・期間・依存件数・推定総工期）
   - WBS ツリー（階層 + クリティカルノードに ★CP マーク）
   - 依存関係一覧・クリティカルパス（CPM の float=0 経路）
   - 警告（循環依存・duration 単位の自動判定結果等)

書き込み（追加・更新）は承認を得て一度だけ送信し、シートを再取得して反映を確認します。
401/403 や通信障害が起きても自動再送しません。401/403 の場合はご本人が認証と権限を確認した後、
読み取りで反映状態を照合します。未処理が確定した場合だけ、対象と内容を改めて提示し、再承認を得ます。

処理の間だけ、ログイン済みのセッション（Cookie）を、作業フォルダの中の専用のフォルダに平文で置きます。成功・失敗・中止の
どれでも、終わりに消します。作業フォルダが Git の除外の設定に入っていなければ、止まらずに警告します。

作業 ID を採れない場所（Git の外、コミットの無いリポジトリ、ブランチの上にいない状態）では、Git の管理下にないフォルダを指定してください。
セッションのファイルもその中に置くので、共有や同期の対象でない、自分だけが読み書きできる場所を選びます。

## カスタマイズ・拡張

| 変更したい内容 | 触る場所 |
|--------------|---------|
| API エンドポイント・データ構造の変更追従 | `references/api-spec.md`（読み取り）/ `references/api-write.md`（書き込み）— SSOT |
| CSV の列構成 | `scripts/format/tasks_to_csv.py`（--fields / --mode all で動的列） |
| クリティカルパス計算ロジック | `scripts/format/analyze_schedule.py`（duration 推定・CPM） |
| 書き込み API の仕様確定（推定 → 確実） | `references/api-write.md` セクション 8 の手順で HAR 採取 → 同ファイル更新 |

## ファイル構成

```
skills/projectboard/
├── SKILL.md                          # スキル定義（担当エージェントが実行時に読み込む）
├── README.md                         # 本ファイル（人間向け）
├── references/
│   ├── CLAUDE.md                     # references の目的・ファイル一覧・利用ルール
│   ├── setup.md                      # 環境構築、取得回の作成と後始末
│   ├── api-spec.md                   # 読み取り API 仕様（SSOT）
│   ├── api-write.md                  # 書き込み API 仕様（SSOT・確証度付き）
│   ├── pitfalls.md                   # 既知の落とし穴
│   └── procedures.md                 # 実行手順（フロー別コマンド例）
└── scripts/                          # スキル固有スクリプト
    ├── cleanup/
    │   ├── cleanup_sensitive.sh      # 取得回の作成・後始末の入口
    │   └── run-dir.mjs               # 取得回の作成、専用ディレクトリの検証と定型ファイルの削除
    ├── auth/
    │   ├── login.sh                  # フォームログイン（環境変数 PB_TENANT/PB_EMAIL/PB_PASSWORD/PB_PASSWORD_HOST）
    │   └── with_session.sh           # GET ラッパ（401 再ログイン + SPA 検知）
    ├── resolve/
    │   └── urlkey.py                 # urlKey ⇔ UUID（base62 + round-trip 自己検証）
    ├── fetch/
    │   ├── list_sheets.sh            # シート一覧（loadProjectPages）
    │   ├── sheet_detail.sh           # 列定義・statusSet（getPageDetail）
    │   └── get_tasks.sh              # タスクツリー（getWbsNodes）
    ├── write/
    │   ├── stomp_session.py          # WebSocket+STOMP 接続を保持し書き込みコマンドを実行（標準ライブラリのみ）
    │   ├── post_node_api.sh          # 書き込み POST ラッパ（XSRF・connectionId/operationId 注入、自動再送なし）
    │   └── build-node.jq             # 追加・更新・種別変更のボディの組み立て
    └── format/
        ├── tasks_to_csv.py           # ツリー → CSV（standard / all モード）
        └── analyze_schedule.py       # 構造解析 + クリティカルパス（CPM）
```

venv の構築・削除には、[プラグイン共通のスクリプト](../../scripts/_shared/venv/) を使用する。

## 主要参照ファイル

| ファイル | 内容 |
|---------|------|
| `../../references/credentials-precheck.md` | 認証情報の事前確認（プラグイン共通） |
| `../../references/safe-api-access.md` | API アクセス安全原則（プラグイン共通） |
