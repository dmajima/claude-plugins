# HUE ProjectBoard API 仕様（書き込み系 SSOT）

タスク（WBS ノード）の追加・更新・削除 API の仕様。**本ファイルが書き込み API 仕様の
Single Source of Truth**（ADR-9）。読み取り系・認証は [api-spec.md](api-spec.md) を参照。

> **確証度（2026-06-12 実機検証で確定済み）**: テナント `example-tenant` / シート「外部WBS」(code=B) に対し、
> タスクの type 変換・追加・先行設定・パッケージ追加を**実際に成功**させ、レスポンスとシート再取得で
> 反映を確認した。以下はすべて実証済み仕様（推定ではない）。

## 1. 書き込みの基本（確証度: 実証済み）

### 1.1 エンドポイント

書き込みは **REST POST**。ベースパスは読み取り（getWbsNodes）と**同一の `/wbs/wbs/node/`**。

| メソッド | パス | 用途 |
|---|---|---|
| POST | `/wbs/wbs/node/updateNodeContent` | ノードの更新・追加（フィールド更新も新規追加も本 API） |
| POST | `/wbs/wbs/node/addNode` | ノード追加（grid 操作では updateNodeContent の addNodes を使うため通常不要） |
| POST | `/wbs/wbs/node/moveNode` / `moveNodeUpOrDown` | 移動 |
| POST | `/wbs/wbs/node/deleteNode` | 削除 |
| POST | `/wbs/wbs/node/reverseWbsNodeActivity` | Undo |

getWbsNodes（GET）と updateNodeContent（POST）の baseURL はどちらも `/wbs/wbs`。対象の接続先と操作を実行前に照合する。

### 1.2 WebSocket+STOMP 接続が前提

書き込みボディの `connectionId` は **SockJS の session_id** であり、サーバはこの connectionId が
**生きた WebSocket+STOMP 接続として登録済みか**を検証する。ランダム値だけでは 500 になる。
したがって**書き込み前に WebSocket を張り STOMP CONNECT で connectionId を登録し、その接続を保持したまま
REST 書き込みを行う**必要がある。

- WS URL: `wss://{tenant}.pm.apps.worksap.com/portal/worktie-ws/{server3桁}/{connectionId8桁}/websocket`
- STOMP CONNECT フレーム（SockJS は JSON 配列文字列で送る）:
  `["CONNECT\nconnectionId:{ID}\naccept-version:1.2\nheart-beat:20000,20000\n\n\0"]`
- CONNECTED 受信後、接続を保持したまま REST 書き込みを実行する
- `scripts/write/stomp_session.py` がこの接続確立・保持・子コマンド実行を Python 標準ライブラリ
  （socket/ssl）で実装している。`connectionId` を生成し `PB_CONNECTION_ID` 環境変数で
  書き込みコマンドへ渡す

### 1.3 必須ヘッダ

```
Accept: application/json
Content-Type: application/json
X-Requested-With: XMLHttpRequest
X-XSRF-TOKEN: {Cookie の XSRF-TOKEN 値}
```

## 2. 共通ボディ構造（確証度: 実証済み）

すべての書き込み（更新・追加）は updateNodeContent に以下の形で送る:

```jsonc
{
  "connectionId": "{生きた WebSocket セッションの connectionId}",
  "operationId":  "{connectionId + 単調増加カウンタ}",   // 例: "uELgNg3N1781253939675"
  "projectId":    "{プロジェクト UUID}",
  "wbsId":        "{シートの sourceId}",
  "activityType": "UPDATE_PROPERTY | CREATE | CONVERT_TYPE | DELETE | ...",
  "updateNodes":  [ /* 既存ノードの更新。無ければ [] */ ],
  "addNodes":     [ /* 新規ノードの追加。無ければ [] */ ]
}
```

- **operationId は `connectionId` + 単調増加値**（epoch ミリ秒で可）。先頭が connectionId であることが必須。
  `scripts/write/post_node_api.sh` が `PB_CONNECTION_ID` から自動生成する
- activityType の値（JS enum より）: `CREATE` / `UPDATE_PROPERTY` / `CONVERT_TYPE` / `DELETE` /
  `CHANGE_PARENT` / `MOVE_UP_OR_DOWN` / `DRAG_TO_MOVE` / `COPY_AND_PASTE` / `CREATE_BY_TEMPLATE` / `IMPORT`

## 3. ノード更新（updateNodes）

```jsonc
"updateNodes": [
  {
    "id": "{対象ノード id}",
    "newFieldValueMap": { "{fieldName}": value }   // キーは newFieldValueMap（fieldValueMap ではない）
  }
]
```

- `newFieldValueMap` のキーは getPageDetail.linkedNodeFields の field id
  （`title` / `status` / `assignee` / `progress` / `plannedStart` / `plannedEnd` / `plannedDuration` /
  `predecessor` / `description` 等）
- 値の型: SINGLE_SELECT は id 文字列（status は statusSet の id）/ MULTI_SELECT は配列 /
  DATE は epoch ミリ秒 / NUMBER は数値 / PERCENT は 0–100
- 複数ノードを 1 リクエストで一括更新可（updateNodes に複数要素）。activityType=`UPDATE_PROPERTY`

### 3.1 type 変更（TASK ⇄ MILESTONE）— 実証済み

type は直接フィールドではなく **`plannedDuration` の値で表現**する。`type` や `milestone` という
API フィールドは存在しない（送ると 500）。

```jsonc
// TASK → MILESTONE
{ "activityType": "CONVERT_TYPE",
  "updateNodes": [{ "id": "{nodeId}", "newFieldValueMap": { "plannedDuration": 0 } }],
  "addNodes": [] }

// MILESTONE → TASK は plannedDuration を 0 以外（例: 1440 = 1 日）に戻す
```

レスポンスの `fieldChanges` に `{"id":"plannedDuration","oldValue":"TASK","newValue":"MILESTONE"}` が返る。

### 3.2 predecessor（先行タスク）— 実証済み

```jsonc
{ "activityType": "UPDATE_PROPERTY",
  "updateNodes": [{
    "id": "{後続タスク id}",
    "newFieldValueMap": {
      "predecessor": [{
        "type": "FS",                          // FS（Finish-to-Start）。SS/FF/SF は未検証
        "entityId": "{後続タスク id（自分）}",
        "dependentEntityId": "{先行タスク id}",
        "dependentEntityNumber": 73             // 先行タスクの taskId 数値部（SAMPLE-73 → 73）
      }]
    }
  }] }
```

- 配列全体が置換される。既存依存を保持する場合は読み取り値とマージして送る
- 複数タスクの依存を 1 リクエストで一括設定可（updateNodes に複数要素）

## 4. ノード追加（addNodes）— 実証済み

```jsonc
{ "activityType": "CREATE",
  "updateNodes": [],
  "addNodes": [{
    "id": "{クライアント生成 UUID}",
    "data": {
      "id": "{同じ UUID}",
      "title": "新規タスク名",
      "type": "TASK",                          // TASK | PACKAGE | MILESTONE
      "plannedDuration": 7200,                  // 任意。設定する場合は fields にも含める
      "preference": { "expanded": false }       // PACKAGE は true 推奨
    },
    "parentId": "{親ノード id}",
    "preSiblingId": null,                        // ★先頭なら null（"0" は不可・illegalArgs）
    "preSiblingIndex": 0,                        // 親 children 内の preSiblingId の index（先頭=0）
    "addNodesBelowBlankLine": false,
    "fields": ["title", "plannedDuration"]       // data で設定したフィールド名のリスト
  }] }
```

重要な実証事項:

- **`preSiblingId` は先頭追加では `null`**（`"0"` は `01010401 illegalArgs` になる）。
  先頭以外は直前の兄弟ノードの id を指定し、`preSiblingIndex` をその index にする
- **新規ノード id はクライアント生成 UUID**。サーバはこの id を保持し、taskId（`SAMPLE-xxx`）を別途採番する
- **複数の新規兄弟を 1 リクエストで同時追加するのは不可**。preSiblingId が同一リクエスト内の未確定 id を
  参照すると `01010401 illegalArgs` になる。**1 ノードずつ追加し、前ノードの id を次の preSiblingId にする**
- 新規パッケージとその子も同様に分割する（先にパッケージを追加 → その id を親として子を 1 件ずつ追加）
- `plannedDuration` はサーバが `60 × workingHoursPerDay` の倍数に丸める（例: 1 → 1440 に正規化）

## 5. レスポンス構造

```jsonc
{
  "activity": { "activityType": "...", "fieldChanges": [...], "node": {...} },
  "addedNodeForest": [ /* 追加されたノード（taskId 採番済み）*/ ],
  "updatedNodes":    [ /* 更新後のノード全体 */ ],
  "deletedNodes": [], "movedNodes": [],
  "wbsVersion": 2700                              // 書き込みごとに増加
}
```

書き込み後は `wbsVersion` の増加と、`get_tasks.sh` での再取得で反映を確認する。

## 6. 実行手順（stomp_session + post_node_api）

`CONVERT_TYPE` の場合は [ボディ生成フィルター](../scripts/write/build-node.jq) で予定期間 0 の JSON を作る。セッションの専用ディレクトリで `umask 077` を設定し、既存の作業と混在させない。

```bash
jq -n --arg activity CONVERT_TYPE --arg pid "$UUID" --arg wbsId "$SOURCE_ID" \
  --arg nodeId "$NODE_ID" -f "$SKILL_DIR/scripts/write/build-node.jq" \
  > "$PB_DIR/pb_body.json"
```

作成したボディと宛先を確認して承認を得たら [共通の書き込み手順](procedures.md) の 4.1 を適用する。

- `stomp_session.py` が connectionId を生成 → WebSocket+STOMP CONNECT → `PB_CONNECTION_ID` で
  子コマンドに渡す → 子完了後に切断
- `post_node_api.sh` が `PB_CONNECTION_ID` をボディの connectionId に注入し、operationId を
  `connectionId + epochms` で生成する。XSRF を付与し、`/wbs/wbs/node/${API_NAME}` へ 1 回だけ POST する

## 7. 書き込み後の結果検証（MANDATORY）

1. 送信スクリプトが正常終了した場合は `pb_write_response.json` にエラーコード（`01010401` / `00000099`）が無いこと、`wbsVersion` の増加を確認する。応答本文をログや会話に出さない。
2. 401/403 の場合は本人が認証と権限を確認した後、読み取りを再開する。`get_tasks.sh` で対象シートを再取得し、送信したノード ID、親、変更項目を照合する。追加ではクライアントが生成した UUID で照合する。
3. 失敗、部分反映、結果不明の場合は後続の書き込みを止める。自動再送しない。反映済み・判定不能なら再実行しない。未処理を確定できた操作だけ、対象と内容を改めて提示し本人の再承認を得てから実行する。

## 8. エラー早見表

| HTTP / code | 意味 | 対処 |
|---|---|---|
| 401 | 未認証・セッション切れ等 | 停止して本人が認証を確認し、セクション 7 で照合 |
| 403 | 権限不足・XSRF-TOKEN 不整合等 | 停止して本人が権限を確認し、セクション 7 で照合 |
| 500 `00000099` System Error | ボディ構造・**エンドポイント誤り**（/wbs/project/node 等）、connectionId が無効な接続 | エンドポイント `/wbs/wbs/node`、WebSocket 接続、ボディ構造を確認 |
| 500 `01010401` illegalArgs | パラメータ不正（**preSiblingId="0"**・複数新規兄弟の同時追加・未確定 id 参照） | preSiblingId は先頭 null、追加は 1 件ずつ |
