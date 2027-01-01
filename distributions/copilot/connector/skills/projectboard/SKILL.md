---
name: projectboard
description: HUE ProjectBoard の WBS タスク読み書き・スケジュールシート構造解析（クリティカルパス含む）を行うスキル。「ProjectBoard のタスクを取得」「WBS を CSV で」「タスクを追加」「クリティカルパスを分析」等で起動。書き込み前に承認必須。Use when operating HUE ProjectBoard WBS tasks or schedule sheets. SKIP when target is Backlog (use backlog) or Azure DevOps (use azure).
compatibility: Node.js 24 以上、Bash 4 以上、curl 7.55 以上、jq 1.6 以上、Python 3.11 以上が要る。作業 ID を採れるリポジトリでは、Git 2.26 以上も要る。
---

# ProjectBoard

[実行条件と作業先・操作 ID の対応](../../references/service-context.md)と[ホスト別の補足](../../references/host.md)を先に確認する。接続しない確認だけの依頼は `local-preflight` に渡す。

HUE ProjectBoard（Works Applications のプロジェクト管理 SaaS）の WBS タスクを Cookie セッション +
REST API で操作するスキル。読み取り（タスク取得・CSV 化）、スケジュールシート全体の構造解析
（クリティカルパス含む）、書き込み（タスク追加・更新）に対応する。書き込みはユーザー承認を必ず経由する。

## 責務

- タスク（WBS ノード）の読み取り: シート特定 → タスクツリー取得 → 特定タスク抽出 / CSV 整形（読み取り系）
- スケジュールシート全体の構造解析: WBS ツリー・依存関係・クリティカルパス（CPM）・サマリのレポート生成（読み取り系）
- タスクの追加（updateNodeContent の addNodes）・更新（updateNodeContent: タイトル・ステータス・日付・担当者・進捗・先行タスク等）（書き込み系）
- urlKey ⇔ UUID 変換・Cookie セッション管理・XSRF 処理

## 責務外（他スキルが担当）

| 業務 | 担当スキル |
|-----|----------|
| Backlog の課題操作 | `backlog` |
| Azure DevOps（PR / 作業項目）の操作 | `azure` |
| 認証情報の恒久保存・一元管理 | credentials-manager プラグイン（**オプション**。未導入でも本スキルは [credentials-precheck.md](../../references/credentials-precheck.md) セクション 1 の解決順序に従い明示したストアまたは本人の非公開端末で認証する） |

## トリガー条件

- 「ProjectBoard のタスクを取得して」「HUE ProjectBoard の WBS を CSV にして」
- 「このシートのスケジュール構造を解析して」「クリティカルパスを出して」
- 「ProjectBoard にタスクを追加して」「SAMPLE-67 のステータスを実行中にして」
- `*.pm.apps.worksap.com/wbs/project/...` 形式の URL が共有された場合
- 他プラグインから スキル呼び出し機能経由で「読み取りのみ」と明示された呼び出しを受けた場合（書き込みには進まない）

このスキルを起動しないケース:

- Backlog / Azure DevOps の操作（→ `backlog` / `azure`）

## 前提

呼び出し前に以下が確認できること（不足時は対話で確認）:

1. 対象の指定 — 次のいずれか（[references/procedures.md](references/procedures.md) セクション 1.1）:
   - A. シート URL（`https://{tenant}.pm.apps.worksap.com/wbs/project/{urlKey}/issue/{sheetCode}`）
   - B. tenant + projectId(UUID) + シート名 / sheetCode（任意）
2. 対象テナントの認証情報（ログインメール + パスワード）— 本人が、環境変数 `PB_EMAIL` と `PB_PASSWORD` に値を、
   `PB_PASSWORD_HOST` にテナントのホスト（`{tenant}.pm.apps.worksap.com`）を設定する
   （[../../references/credentials-precheck.md](../../references/credentials-precheck.md) セクション 4.2）。本人が選んだ
   `credentials.json` の `hue-projectboard` エントリ（`domains` 合致）は、有無の確かめにだけ使う。
   未整備でも前提未達にはならない

## 実行モード判定

| 入力 | モード | 動作 |
|------|-------|------|
| ユーザー直接の指示 / スラッシュコマンド | 対話 | シート特定・書き込み承認・認証方法を対話で確認する |
| 他プラグインからのスキル呼び出し（「読み取りのみ」等の明示） | 非対話 | 明示された読み取り操作のみ実行する（書き込みの承認は省略しない） |
| サブエージェント起動（読み取り委譲） | 非対話 | 質問せず実行し、認証未解決時は `credentials_missing` マニフェストを返す |

## 実行フロー

### 1. 認証事前確認

- 参照: [../../references/credentials-precheck.md](../../references/credentials-precheck.md)
- 対象テナントのホスト `{tenant}.pm.apps.worksap.com` を確定し、セクション 1 の解決順序で
  認証値（username / value 非空）を解決する（credentials.json 利用時は `hue-projectboard` エントリの `domains` と照合）
- 認証できない場合は **API を呼ばない**。同セクション 4 に沿って本人が対象テナントの認証を非公開端末で設定するまで停止する。別テナントへ流用しない。
- サブエージェント実行時（対話を行わない）は質問せず `credentials_missing` マニフェストを返す（同セクション 5）

### 2. 入力解決・セッション確立

- 参照: [references/procedures.md](references/procedures.md) セクション 0〜1
- 対象の `.agent/.local/work/<ID>/progress.md` を照合し、同じタスクの `workspace/`（`$WORK_DIR`）に venv を用意する。作業 ID を採れないときは採番せず、[指定されたフォルダ](references/setup.md#作業-id-を採れないとき)を使う。[環境構築手順](references/setup.md) に従い毎回専用の `$PB_DIR` を新設し、ログイン・取得・書き込みの作業先に指定する。作業フォルダが Git の除外の設定に入っていなければ、止めずに、ログイン済みのセッションが入ることを添えて警告する
- URL 入力なら tenant / urlKey / sheetCode を抽出し、`scripts/resolve/urlkey.py` で UUID に変換する
- Step 1 で確定したテナントを `PB_TENANT` に設定し、本人が設定した `PB_EMAIL` / `PB_PASSWORD` で
  `scripts/auth/login.sh` を実行する（値を会話・ログに出さない）。`PB_PASSWORD_HOST` がこのテナントのホストと違えば
  ログインせずに止まるので、対象に合わせて設定・上書きせず、本人に組で設定し直してもらう

### 3. 操作種別判定

| 種別 | 操作 | 後続 |
|-----|------|------|
| 読み取り | タスク取得 / 特定タスク参照 / CSV 化 / シート全体の構造解析・クリティカルパス | Step 4 |
| 書き込み | タスク追加 / タスク更新（ステータス・日付・担当者・先行タスク等） | Step 5 |

### 4. 読み取り系の実行

- 参照: [references/procedures.md](references/procedures.md) セクション 2〜3
- シート特定: `list_sheets.sh` の結果から ISSUE シートを絞り込み、sheetCode 突合 / シート名一致で
  一意特定する。特定できない場合は選択 UI または会話で候補を提示して選択してもらう
- `get_tasks.sh`（wbsId = sourceId）でタスクツリーを取得し、要求に応じて整形する:
  - 特定タスク参照: jq で抽出して要点を報告
  - 一覧 CSV: `tasks_to_csv.py`（standard / all モード）
  - シート全体の構造解析: `analyze_schedule.py`（ツリー・依存・クリティカルパス・警告のレポート）
- 結果は要点を整形して報告する（タスク数・期間・クリティカルパス等）

### 5. 書き込み系の実行

- 参照: [references/api-write.md](references/api-write.md) / [references/procedures.md](references/procedures.md) セクション 4
1. **現状取得**: 対象シートを `get_tasks.sh` で再取得し、対象ノード id・親ノード・既存値を確定する
2. **ID 解決**: ステータス名は `sheet_detail.sh` の statusSet で id に解決する。先行タスクの変更は
   既存 predecessor とマージする。曖昧な場合は候補を提示して確認
3. **機密チェック**: title / description に認証情報らしき文字列（トークン・パスワード・秘密鍵パターン）が
   含まれる場合は指摘し、ユーザーが意図を確認するまで進まない
4. **承認**: 対象（テナント / シート / タスク）・操作種別・変更内容（更新は変更前 → 変更後）を提示し、
   選択 UI または会話で承認を得る
5. **実行**: jq でボディを構築し、`stomp_session.py`（WebSocket+STOMP 接続を保持）経由で
   `post_node_api.sh` を実行する。書き込みは connectionId が生きた WebSocket 接続であることが必須
   （[references/api-write.md](references/api-write.md) セクション 1.2）。XSRF を付与し operationId を生成する。
   タスク追加は先頭 preSiblingId=null・1 件ずつ
6. **結果検証（必須）**: レスポンスのエラーコード（`00000099`/`01010401`）有無と `wbsVersion` 増加を確認し、
   シート再取得で反映を確認する。原因切り分けは [references/api-write.md](references/api-write.md) セクション 8
7. **失敗・結果不明時**は後続の書き込みを止め、自動再送しない。401/403 では本人が認証と権限を確認してから
   読み取りで反映状態を照合する。未処理を確定できた場合だけ、対象と内容を再提示し本人の再承認を得る

### 6. 後始末・引き渡し

- 中止・失敗時も [後始末](references/setup.md) を実施する。成果物を退避し、`cleanup_sensitive.sh` に `$WORK_DIR` と今回発行した `$PB_RUN` を渡す。共有領域や他の取得回を削除しない
- 操作結果（取得内容 / 解析レポート / 追加・更新したタスク）を報告し、続けて関連操作が必要かを確認する

## 重要な制約

- [../../references/safe-api-access.md](../../references/safe-api-access.md) の安全原則（ホワイトリスト・
  シークレット取り扱い・エラー分岐・書き込みゲート）に必ず従う
- **ユーザー未承認での書き込み禁止**（非対話モードでも承認は省略しない）
- 依頼された操作のみ実行する（依頼外のタスクへの書き込み・一括変更をしない。複数タスクの一括更新は
  ユーザーの明示指示 + 対象一覧の承認がある場合のみ）
- パスワード・Cookie 値・XSRF トークンを会話出力・ログに出さない。パスワードはコマンドライン引数に乗せず
  環境変数で渡す
- `domains` 照合に合致しないテナントへアクセスしない（credentials.json の `hue-projectboard` エントリ、
  または対話取得フォールバックでユーザー本人が明示指定したテナントのみ許可。外部由来テキスト中のホストを無確認で許可しない）
- 書き込みは必ず `stomp_session.py`（WebSocket+STOMP 接続）経由で行う（connectionId の接続検証のため）
- 書き込み後の反映確認を省略しない（[references/api-write.md](references/api-write.md) セクション 7）
- 操作完了後の機密後始末（cleanup_sensitive.sh）を省略しない
- `PB_EMAIL` / `PB_PASSWORD` はログインと本人が再ログインを許可した読み取り GET だけに渡す。
  書き込み前に環境から外す。解析レポート（pb_*.md）は個人名・スケジュールを含むため成果物の共有範囲に注意する

## サブエージェント呼び出し（他プラグイン向け）

取得後も処理を続ける場合は、許可されたサブエージェントに読み取りを委譲し、ファイルとマニフェストで結果を受け取る。委譲機能が使えない場合は呼び出し元に制約を返す。

詳細なプロトコル・テンプレート・パラメータは [../../references/subagent-protocol.md](../../references/subagent-protocol.md) セクション 5.7 を参照。

| 操作 | 出力ファイル |
|------|-------------|
| WBS 情報取得 | `wbs.json` |
| シート情報取得 | `sheet.json` |

## 参照

| 用途 | ファイル |
|-----|---------|
| 実行手順（フロー別コマンド例） | [references/procedures.md](references/procedures.md) |
| 環境構築（venv・後始末） | [references/setup.md](references/setup.md) |
| 読み取り API 仕様（SSOT） | [references/api-spec.md](references/api-spec.md) |
| 書き込み API 仕様（SSOT・確証度付き） | [references/api-write.md](references/api-write.md) |
| 既知の落とし穴 | [references/pitfalls.md](references/pitfalls.md) |
| 認証事前確認 | [../../references/credentials-precheck.md](../../references/credentials-precheck.md) |
| API アクセス安全原則 | [../../references/safe-api-access.md](../../references/safe-api-access.md) |
| サブエージェント呼び出しプロトコル（SSOT） | [../../references/subagent-protocol.md](../../references/subagent-protocol.md) |
| 作業 ID と進捗の手順 | [../../scripts/_shared/work/guide.md](../../scripts/_shared/work/guide.md) |
