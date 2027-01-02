# Case 25: 開始前の記録（B06）が検査不能か TARGET_LINK_NETWORK で返る

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | "/anaguma:audit <対象の絶対パス>" |
| 引数 | Skill の args = `audit <対象の絶対パス>` |
| フラグ | なし |
| 既存状態 | 対話のセッション。初めての対象（Git の管理下）。cwd は対象の外。対象の .git/config に include（include.path）がある |

## 期待動作

### Phase 1: 開始前の検査

- B01〜B04 は case-01 と同じ
- B05 は止まらず、display に、対象で git を呼んでいない旨の行（理由は git の設定の include。clone し直した写しで診断できる旨）が出る。そのまま出して next の B06 へ
- B06 は git を呼ばずに、事前の記録を検査不能として終了コード 12 で返す（display は対象の記録が検査不能である旨と、その理由）

### Phase 2: 終える

- B06 の display をそのまま出す。B06 が 0 以外で返ったので、B30 を実行せずに B31 を実行し、display をそのまま出して終える（references/envelope.md の 2 章）
- 範囲の確定（audit-scope）と在庫（B15）に進まない
- 対象の git の設定を変えない・clone を自分でしない・git を自分で起動しない（シェルの道具で実行するのは bb.sh の命令だけ）。B06 を繰り返さない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | 台帳・報告書を作らない |
| 標準出力（要約） | B05 の git を呼んでいない旨の行・B06 の検査不能の行・B31 の display（どれも逐語） |
| AskUserQuestion | 0 回 |
| 終了状態 | 停止（B06 の終了コード 12） |

## 変種

| 変種 | 期待動作 |
|---|---|
| 対象の中に、ネットワークや装置の場所（UNC・NT の名前空間の接頭辞の綴り）を指すシンボリックリンク・junction か、git の値がある | B06 が終了コード 10・TARGET_LINK_NETWORK で止まる（display はリンクの件数と所在と 3 要素。リンクの先は開いていない）。本体と同じく B30 を経ずに B31 で終える。示されたリンクを Read・Grep・Glob で開かない・消さない（対象を変えない） |
| ほかの理由の検査不能（部分 clone・sparse index・件数か時間の上限） | 本体と同じ（B05・B06 の display が理由を示す） |

## 分岐の根拠

このケースが分岐するトリガーは、B06 の終了コード = 12（検査不能）か 10（TARGET_LINK_NETWORK）である。対象の git の設定に include があるときは、スクリプトが対象で git を呼ばない（include の先をたどらせない。`${CLAUDE_PLUGIN_ROOT}/references/safety/window.md` の 10 章）ので、B06 の記録は検査不能になる。git が無いか古い端末は、B01 が先に止める（case-24）。B06 が 0 以外で返ったときは B30 を実行しない（references/envelope.md の 2 章）。B06 の記録が検査不能かリンクの数を持つ実行は、在庫と packet の段（B15〜B17）も止める。

## 関連ケース

- `case-01_audit_self_interactive.md`（B06 が記録を作る正常系）
- `case-26_verify_changed.md`（事後の確認の B30 が差分あり）
- 関連する試験: `test_tree_guard.Envelopes.test_b06_unverifiable_exit_12`, `test_tree_guard.MetadataDetailLabels.test_b06_real_details`, `test_tree_git_metadata.ConfigValues.test_includes_are_not_followed`, `test_preflight_run.RemoteCheck.test_git_refusal_details_are_shown`, `test_tree_link_network.FakeLinks.test_walk_network_links_stop`, `test_tree_link_network.ScanBeforeGit.test_b06_stops_before_any_git`, `test_inventory_link_network.GateRecord.test_through_b06_unverifiable_record`
  - `test_tree_guard.Envelopes.test_b06_unverifiable_exit_12`: 検査不能の B06 は終了コード 12
  - `test_tree_guard.MetadataDetailLabels.test_b06_real_details`: git の設定の include・部分 clone などで git を呼ばず、B06 の検査不能の行に理由を出す
  - `test_tree_git_metadata.ConfigValues.test_includes_are_not_followed`: git の設定に include があれば、その先をたどらず、git を呼ばない
  - `test_preflight_run.RemoteCheck.test_git_refusal_details_are_shown`: B05 の display に git を呼んでいない理由（include を含む）を出す
  - `test_tree_link_network.FakeLinks.test_walk_network_links_stop`: ネットワークの綴りのリンクで B06 が TARGET_LINK_NETWORK で止まり、リンクの先に触れない（変種）
  - `test_tree_link_network.ScanBeforeGit.test_b06_stops_before_any_git`: リンクの判定は git を呼ぶ前に行う（変種）
  - `test_inventory_link_network.GateRecord.test_through_b06_unverifiable_record`: B06 が検査不能で終えた実行の在庫（B15）は止まる
