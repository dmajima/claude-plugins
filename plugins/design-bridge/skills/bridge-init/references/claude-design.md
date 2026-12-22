# bridge-init（外部連携）

最初に [接続と操作の確認](../../../references/connection.md) を読む。以下の `DesignSync` は選択した連携手段の同等操作、`/design-login` はその接続先への本人認可、`PLUGIN` は本スキルの2階層上の絶対パスを指す。

利用者が Claude Design の対象と操作を明示し、必要な連携機能を使える場合に限る。フック通知・編集・設定ファイルの存在だけで外部に接続しない。ローカルの作業は [共通手順](../../../references/local-design.md) を使う。

リポジトリに design-bridge を導入し、Markdown 画面設計書・モック HTML・claude.ai/design の 3 者を連動させる土台を作る。

## 案件ごとの保存先

外部接続や変更の前に、対象リポジトリで設定ファイルと状態ディレクトリを対で選ぶ。

| 案件 | 設定ファイル | 状態ディレクトリ | Git 除外・未追跡の確認範囲 |
|---|---|---|---|
| 新規・共通設定を使う案件 | `.agent/design-bridge.json` | `.agent/.local/plugins/design-bridge/` | `.agent/.local/` |
| 旧設定だけの Claude Code 案件 | `.claude/design-bridge.json` | `.claude/.local/plugins/design-bridge/` | `.claude/.local/plugins/design-bridge/` |

- 旧設定だけの場合は再初期化しない。Claude Code は既存の組を維持し、以下の手順と参照資料にある設計連携用の `.agent/` を `.claude/` に読み替える。個人の通知設定も旧配置を使う。共通の作業進捗は読み替えない。
- Codex で旧設定だけの案件を扱う場合は、設定の読み込み・変更・外部接続の前に中断する。利用者が旧配置を指定し、未反映分を照合して移行に合意し、共通設定を使える状態になってから再開する。
- 両設定がある場合は共通設定を使い、旧設定・旧状態は変更しない。移行状況や対象が不明なら停止する。どちらの設定もない場合に限り、新規導入を案内する。
- 設定と状態の経路にリンクがなく、表の範囲が Git 除外済みで追跡ファイルがないことを確認してから状態を扱う。設定や記録の自動コピー、承認の使い回しは行わない。

## 責務

- 画面設計書・モック・スクリーンショットのディレクトリ構成を作成する
- claude.ai/design の design-system プロジェクトを選択または新規作成し、紐付けを記録する
- 新規導入では共通設定を作成し、既存案件では選択した設定を確認する
- 案件ごとの Git 除外範囲を確認する
- スクリーンショット生成用の venv を構築する

## 責務外（他スキルが担当）

| 業務 | 担当スキル |
|-----|----------|
| 画面モック HTML の生成 | `bridge-mock` |
| claude.ai/design への反映 | `bridge-push` |
| claude.ai/design からの取り込み | `bridge-pull` |
| 未反映・ドリフトの確認 | `bridge-status` |

## トリガー条件

- 「design-bridge を導入して」「デザイン同期をセットアップして」
- 「画面設計書と Claude Design を連動させたい」
- 「このリポジトリで画面モックを管理したい」

このスキルを起動しないケース:

- 既に導入済みで反映したいだけ（→ `bridge-push`）
- 導入済みで状態を見たいだけ（→ `bridge-status`）

## 前提

1. 対象が git リポジトリであること（`.git` がプロジェクトルート判定に必要）
2. Python 3.9 以上が利用可能であること（スクリーンショット生成に使用）
3. `/design-login` で claude.ai の design-system 認可が済んでいること

編集通知には Bash と `jq` を用意する。`jq` がない場合は Codex のパッチ検出が動かず、Claude Code の監視は既定の `specs` 配下の `.md` と `mocks` 配下の `.html` に限られる。

## 実行モード判定

| 入力 | モード | 動作 |
|-----|-------|------|
| `--non-interactive` フラグあり / 引数で projectId まで指定 | 非対話 | 確定済みの対象と許可済みの操作だけを実施。構成の省略項目には既定値を使う |
| 上記以外 | 対話 | 対象プロジェクト・ディレクトリ構成を確認 |

## 実行フロー

### 1. 前提チェック

- プロジェクトルート（`.git` のあるディレクトリ）を特定する
- Python 3.9 以上の有無を確認する
- `jq` がない場合は編集通知の制限を伝え、手動で変更を確認する
- 設定が既にある場合は新規作成を行わない。変更を依頼された場合は既存の設定との差分を提示して承認を得る

### 2. Claude Design プロジェクトの決定

`DesignSync` の `list_projects` で書き込み可能な design-system プロジェクトを一覧する。

非対話では、指定された projectId または本人が特定した一意の対象に限って `get_project` で型・権限を確認する。対象不明、複数候補、該当なしの場合は質問も作成も行わず、不足事項を返す。次の選択表は対話時だけ使用する。

| 状況 | 動作 |
|-----|------|
| 候補が 1 件 | そのプロジェクトで良いか 質問機能または会話 で確認 |
| 候補が複数 | 質問機能または会話 で選択させる（「新規作成」も選択肢に含める） |
| 候補が 0 件 | 新規作成するか確認し、`create_project` でプロジェクト名を指定して作成 |

`list_projects` が認可エラーを返した場合は `/design-login` の実行をユーザーに依頼し、このスキルを中断する。

選択後、`get_project` で `type` が design-system であることを必ず確認する。通常プロジェクトへは push できない（型は作成時に固定され後から変更できない）。型が違う場合は選び直す。

### 3. ディレクトリ構成の作成

既定の構成を作成する。既存ディレクトリがある場合はそれを流用し、作り直さない。

```text
specs/screens/     画面設計書（Markdown・正本）
specs/assets/      スクリーンショット（bridge-push が自動生成）
mocks/             モック HTML（正本）
```

`mocks/_tokens.html`（トンマナ）と `mocks/_layout.html`（基礎レイアウト）が未作成の場合は、雛形を作るか `bridge-mock` に任せるかをユーザーに確認する。

### 4. 設定ファイルの生成

新規導入時だけ `.agent/design-bridge.json` を作成する。更新時は既存の設定ファイルに承認された差分のみを反映する。全フィールドの意味は [config-schema.md](config-schema.md) を参照。

```json
{
  "projectId": "<design-system プロジェクトの UUID>",
  "projectName": "<表示名>",
  "specsDir": "specs/screens",
  "assetsDir": "specs/assets",
  "mocksDir": "mocks",
  "watch": [
    { "dir": "specs", "ext": "md", "kind": "spec" },
    { "dir": "mocks", "ext": "html", "kind": "mock" }
  ],
  "viewport": { "width": 1280, "height": 800 }
}
```

このファイルはコミット対象とする（チームで共有する紐付け情報のため）。

ブロックの強さ（連続通知の上限）はこのファイルには書かない。リポジトリ同梱の設定から挙動を変えられないようにしているため、調整が必要な場合はユーザースコープ設定（`~/.agent/.local/plugins/design-bridge/user-config.json`）で行う。

### 5. .gitignore の確認

表の確認範囲を `git check-ignore` と `git ls-files` で照合する。除外が必要な場合は利用者の承認後に `.gitignore` に追記し、再確認する。追跡済みの記録があれば停止し、自動で追跡を解除しない。

### 6. venv の構築

スクリーンショット生成に Playwright を使う。[案件ごとの保存先](#案件ごとの保存先) で選んだ状態ディレクトリの `.venv` に撮影環境を永続構築する。構築スクリプトは共通・旧設定ともに各配置の `.local/` 全体の Git 除外と未追跡を要求する。旧案件で設計連携用のディレクトリだけを除外している場合は、既存の環境と除外範囲を維持し、構築が必要な場合に限り利用者に相談する。

初回は Chromium のダウンロード（展開後 約 690 MB）と所要時間を事前に伝える。取得を後回しにする場合は次のコマンドに `--skip-browser` を追加し、Python の依存だけを導入する。

```bash
bash "${PLUGIN}/references/scripts/setup/setup_venv.sh" \
  --project-root "<プロジェクトルート>"
```

構築に失敗した場合は停止する。既存環境を保持した場合も、撮影や追加導入の前に次の確認を行う。

#### 撮影環境の確認

1. [案件ごとの保存先](#案件ごとの保存先) を再確認し、選んだ状態ディレクトリ直下の `.venv` が実ディレクトリであることを確認する。`.venv/.agent-venv-owner` は単一リンクの通常ファイルで、内容が `design-bridge` とこの `.venv` の絶対パスを順に並べた JSON 配列の生成文字列と一致することを確認する。所有印の欠落・不一致時は環境を変更せず停止する。
2. この `.venv` 内の `Scripts/python.exe`（Windows）または `bin/python`（Unix）の絶対パスを `PY` に設定する。実行ファイルを確認し、この Python で Playwright を読み込めることを確かめる。確認できなければ停止する。
3. Chromium の導入を保留した場合は、取得の承認後に `bridge-init` で Bash から `"$PY" -I -m playwright install chromium` を実行する。撮影前に同じ環境で Chromium の起動を確認する。`bridge-push` で未導入と分かった場合は撮影を中断し、導入手順を案内する。

### 7. 導入完了の報告

以下を提示する。

- 作成したディレクトリ・設定ファイル
- 紐付けた Claude Design プロジェクト名と ID
- venv の場所と Chromium 導入の有無
- フックが有効になる条件（Claude Code の再起動が必要）
- 次のアクション（`bridge-mock` でモック生成、`bridge-push` で反映）

## 重要な制約

- 既存の `specs/` `mocks/` の中身を書き換えない（構成の作成のみ）
- 選択した設定ファイルを無確認で上書きしない
- `projectId` に design-system 型でないプロジェクトを設定しない
- 認可エラー時に `/design-login` を代行実行しようとしない（ユーザー操作が必要）
- ブロック挙動を変える値をプロジェクト設定に書かない

## 参照

| 用途 | ファイル |
|-----|---------|
| 設定ファイルのスキーマ | [config-schema.md](config-schema.md) |
| venv 構築 | `${PLUGIN}/references/scripts/setup/setup_venv.sh` |
| 依存パッケージ | `${PLUGIN}/references/scripts/setup/requirements.txt` |
