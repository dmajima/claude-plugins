# 実行手順（projectboard スキル）

環境構築は [setup.md](setup.md) を先に参照すること（venv 構築・依存なしの明記・後始末）。
API 仕様の詳細は [api-spec.md](api-spec.md)（読み取り）/ [api-write.md](api-write.md)（書き込み）を参照。

## 0. スクリプト共通規約

すべての `scripts/**/*.sh` / `*.py` が従う規約:

| 規約 | 内容 |
|---|---|
| 作業先 | [環境構築手順](setup.md) で取得回を作成する。ログイン、取得、送信スクリプトの第 1 引数には専用の `$PB_DIR` を指定する。共有の `$WORK_DIR` は venv と取得回の管理に使う |
| Cookie | `$PB_DIR/cookies.txt` を同じ取得回でのみ共有。相対パス `cookies.txt` 禁止 |
| 認証値 | [認証の事前確認](../../../references/credentials-precheck.md) に従い、本人の非公開端末で `PB_EMAIL` / `PB_PASSWORD` / `PB_PASSWORD_HOST` を設定してもらう。`PB_TENANT` は、確かめた対象から設定する。`PB_PASSWORD_HOST` は、処理を動かす側では設定も上書きもしない。スクリプトから保管先を自動探索せず、引数、ログ、チャットに値を残さない。 |
| 機密マスク | ログ / 標準出力に Cookie 値・パスワード・トークンを出さない |
| Python | venv の python を明示指定し、`-B` を付ける。先頭で `sys.stdout.reconfigure(encoding='utf-8')`。`open()` は `encoding='utf-8'` 明示 |

## 1. 共通: 入力解決と認証

### 1.1 入力の 2 系統（ADR-6: tenant 第一級）

| 系統 | 構成 | 例 |
|---|---|---|
| A. URL | tenant / urlKey / sheetCode を URL から抽出 | `https://{tenant}.pm.apps.worksap.com/wbs/project/{urlKey}/issue/{sheetCode}?lyt=1` |
| B. 明示指定 | tenant + projectId(UUID) + sheetCode（任意） | tenant=`example-tenant`, projectId=`0bc4978b-...` |

URL 入力時の urlKey → UUID 変換:

```bash
PY="$WORK_DIR/.venv/Scripts/python.exe"   # Unix は .venv/bin/python
UUID=$("$PY" -B "${SKILL_DIR}/scripts/resolve/urlkey.py" "$URLKEY")
```

### 1.2 認証情報の取得とログイン

1. 作業先に専用の取得回 `$PB_DIR` を作り、除外の設定に入っていなければ警告する（[取得回の作成](setup.md#取得回の作成)）。利用中のホストで [認証の事前確認](../../../references/credentials-precheck.md) を行う。本人の非公開端末で必要な処理にだけ環境変数を注入し、引数や会話に値を載せない。
2. テナント `{tenant}.pm.apps.worksap.com` と `PB_TENANT` が本人の明示した対象に一致することを確認する。照合できない場合は停止する。このホストが `PB_PASSWORD_HOST` と違えば、`login.sh` は何も送らずに終了コード 2 で止まる。
3. ログイン実行:

```bash
bash "${SKILL_DIR}/scripts/auth/login.sh" "$PB_DIR"
```

以降も `PB_TENANT` は必要。`PB_EMAIL` と `PB_PASSWORD` は、本人が 401 時の再ログインを許可した読み取り GET に限り引き継げる。書き込みには渡さない。

## 2. 読み取り: シート特定とタスク取得

1. シート一覧を `$PB_DIR/pb_sheets.json` に取得する。

```bash
bash "${SKILL_DIR}/scripts/fetch/list_sheets.sh" "$PB_DIR" "$UUID"
```

2. 一覧から `pageType=ISSUE` の候補を抽出する。

```bash
jq -r '.[] | select(.pageType == "ISSUE") | "\(.title)\t\(.id)\t\(.sourceId)"' "$PB_DIR/pb_sheets.json"
```

3. sheetCode の照合や列定義・statusSet が必要な場合だけ候補の詳細を取得し、`optionalData.code` と照合する。

```bash
bash "${SKILL_DIR}/scripts/fetch/sheet_detail.sh" "$PB_DIR" "$UUID" "$PAGE_ID"
```

4. 一意に決まらない場合は選択 UI または会話で候補の title を提示し、回答を待つ。選択したシートの sourceId を wbsId としてタスクツリーを取得する。

```bash
bash "${SKILL_DIR}/scripts/fetch/get_tasks.sh" "$PB_DIR" "$SOURCE_ID"
```

### 2.1 特定タスクの読み取り

タスクツリー JSON から jq で抽出する（taskId / title で検索）:

```bash
jq -r --arg key "SAMPLE-67" \
  '.displayRoot | recurse(.children[]?) | .data | select(.taskId == $key)' \
  "$PB_DIR/pb_wbsnodes.json"
```

ノード id が必要な場合（書き込みの対象指定）は data と同階層の id を拾う:

```bash
jq -r --arg key "SAMPLE-67" \
  '.displayRoot | recurse(.children[]?) | select(.data.taskId == $key) | {id, data}' \
  "$PB_DIR/pb_wbsnodes.json"
```

### 2.2 タスク一覧の CSV 化

```bash
# 標準 10 列
"$PY" -B "${SKILL_DIR}/scripts/format/tasks_to_csv.py" \
  "$PB_DIR/pb_wbsnodes.json" "$PB_DIR/pb_tasks.csv"

# 全列（シートの列定義から動的生成 — ADR-8。pb_pagedetail.json が必要）
"$PY" -B "${SKILL_DIR}/scripts/format/tasks_to_csv.py" \
  "$PB_DIR/pb_wbsnodes.json" "$PB_DIR/pb_tasks.csv" \
  --mode all --page-detail "$PB_DIR/pb_pagedetail.json"
```

## 3. シート全体の構造解析（クリティカルパス含む）

```bash
"$PY" -B "${SKILL_DIR}/scripts/format/analyze_schedule.py" \
  "$PB_DIR/pb_wbsnodes.json" \
  --out-json "$PB_DIR/pb_analysis.json" > "$PB_DIR/pb_analysis.md"
```

出力内容: サマリ（type/status 内訳・期間・依存件数・総工期）/ WBS ツリー / 依存関係一覧 /
クリティカルパス分析（CPM: ES・EF・LS・LF・total float・float=0 経路）/ 警告（循環依存・
未解決参照・duration 推定根拠）。

- ツリーが大きい場合は `--max-depth N` で表示階層を制限できる（全データは --out-json 側に保持）
- 依存が未定義のシートでは CPM 経路は出ず、duration 上位タスクが参考表示される
- レポート（pb_analysis.md）を成果物として残す場合はセッションフォルダ直下へ移動してから後始末する

## 4. 書き込み: タスクの追加・更新

> 書き込みは必ず SKILL.md の書き込みゲート（変更内容の提示 + ユーザー承認）を通過してから実行する。
> ボディ仕様の詳細は [api-write.md](api-write.md) を参照（2026-06-12 実機検証で確定済み）。

### 4.1 共通: WebSocket 接続経由で書き込む

すべての書き込みは `stomp_session.py` で WebSocket+STOMP 接続を張り、その接続を保持したまま
`post_node_api.sh` を実行する（connectionId が生きた接続でないと 500 — [api-write.md](api-write.md) セクション 1.2）。
ボディの `connectionId` / `operationId` は `"__INJECT__"` プレースホルダにし、post_node_api.sh が
`PB_CONNECTION_ID` から注入・生成する（operationId = connectionId + epochms）。

対象シートを `get_tasks.sh` で再取得し、対象ノード、親、既存値を照合する。`umask 077` を設定し、4.2、4.3 または [型変換](api-write.md) の手順でローカル JSON を作る。承認された宛先と内容に一致することを確かめた後に一度だけ次を実行する。

```bash
unset PB_EMAIL PB_PASSWORD
"$PY" -B "$SKILL_DIR/scripts/write/stomp_session.py" \
  "$PB_DIR" "$PB_TENANT" "$UUID" "$SOURCE_ID" \
  -- bash "$SKILL_DIR/scripts/write/post_node_api.sh" \
  "$PB_DIR" updateNodeContent "$PB_DIR/pb_body.json"
```

### 4.2 タスク追加（updateNodeContent の addNodes 経由）

`NODE_ID` は新規の UUID v4 を使用する。先頭に追加するときは `PRE_SIBLING_ID` を空、`PRE_SIBLING_INDEX` を 0 にする。それ以外は再取得した親の `children` で直前の兄弟の ID と 0 始まりの位置を確認し、両方を指定する。ID に `0` は使えない。次は [追加用ボディ](../scripts/write/build-node.jq) の作成まで行う。送信には 4.1 を使う。

```bash
jq -n --arg activity CREATE --arg pid "$UUID" --arg wbsId "$SOURCE_ID" \
  --arg nodeId "$NODE_ID" --arg parentId "$PARENT_ID" --arg pre "$PRE_SIBLING_ID" --argjson preIndex "$PRE_SIBLING_INDEX" \
  --arg title "$NEW_TITLE" -f "$SKILL_DIR/scripts/write/build-node.jq" \
  > "$PB_DIR/pb_body.json"
```

- **複数ノードの追加は 1 件ずつ**（前ノードの id を次の preSiblingId にする。同時追加は illegalArgs）
- 新規パッケージ + 子は、先にパッケージを追加してその id を親に、子を 1 件ずつ追加する

### 4.3 タスク更新（updateNodeContent）

`STATUS_ID` はシートの定義で解決した ID、`PROGRESS` は確認済みの数値とする。変更しない項目は引数から省き、承認された項目だけを指定する。空の更新や他の項目は送信しない。次は [更新用ボディ](../scripts/write/build-node.jq) の作成まで行う。送信には 4.1 を使う。

```bash
jq -n --arg activity UPDATE_PROPERTY --arg pid "$UUID" --arg wbsId "$SOURCE_ID" \
  --arg nodeId "$TARGET_NODE_ID" --arg status "$STATUS_ID" --argjson progress "$PROGRESS" \
  -f "$SKILL_DIR/scripts/write/build-node.jq" > "$PB_DIR/pb_body.json"
```

- updateNodes のキーは **`newFieldValueMap`**（`fieldValueMap` ではない）
- ステータス名 → id の解決は pb_pagedetail.json の `statusSet.statuses[]`（`extraData.ja` / `name` → `id`）
- 型変更では `CONVERT_TYPE` を使用する。TASK → MILESTONE は `plannedDuration: 0`、MILESTONE → TASK は承認された正の分数を `build-node.jq` に `--argjson plannedDuration 1440` のように渡す。省略時は 0 なので逆変換では省略しない。
- 先行タスク（predecessor）は `{type:"FS", entityId(自分), dependentEntityId(先行), dependentEntityNumber(先行taskId数値)}` の配列。配列全体置換のため既存値とマージ（[api-write.md](api-write.md) セクション 3.2）

### 4.4 結果検証（MANDATORY — api-write.md セクション 7）

[結果検証とエラー早見表](api-write.md) に従い、応答本文を出力せず、正常終了時にエラーの有無と `wbsVersion` の増加を確認する。
401/403 では本人の認証・権限確認まで停止する。読み取りが可能になったらセクション 2 の `get_tasks.sh` で再取得し、送信したノード ID と変更項目を照合する。
失敗・部分反映・結果不明時は後続の書き込みを止める。自動再送しない。未処理を確定できた操作だけ対象と内容を再提示し、本人の再承認を得る。

## 5. 後始末（必須）

```bash
bash "${SKILL_DIR}/scripts/cleanup/cleanup_sensitive.sh" "$WORK_DIR" "$PB_RUN"
bash "${PACKAGE_DIR}/scripts/_shared/venv/teardown_venv.sh" -WorkDir "$WORK_DIR"   # 後続タスクで使わない場合。対象の確認だけ。作業 ID を採れないときは --outside-git も付ける
```

成果物（CSV / 解析レポート）を残す場合は cleanup 前にセッションフォルダ直下へ移動する。
