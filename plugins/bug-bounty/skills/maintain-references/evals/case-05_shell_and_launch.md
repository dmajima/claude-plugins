# Case 05: シェルの道具が無い面・C1 が封筒を返さない面・Cowork の点検（0.1.0 では止まる）

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 「bug-bounty:maintain-references で参照資料の鮮度を点検して」 |
| 引数 | なし |
| フラグ | なし |
| 既存状態 | 次の 3 つのどれか: (a) Bash・PowerShell・mcp__workspace__bash のどれも無い面 / (b) シェルの道具はあるが、C1 が封筒を返さない（起動の部品か bash が見つからない終了コード 127） / (c) Cowork の分かれた形（シェルの道具は mcp__workspace__bash だけ）で、作業フォルダ W を接続したタスク。面の表の cowork の enabled は false（0.1.0） |

## 期待動作

### (a) シェルの道具が無い

- C1 を試みず、FT-SF1「bug-bounty: この面（シェルの道具が無い面）では診断を実行できません。Claude Code の CLI か、Claude Desktop の Code の面で実行してください。」だけを最終応答にする。会話の中で点検の真似（資料の期限の判断など）をしない

### (b) C1 が封筒を返さない

- `bash "${CLAUDE_SKILL_DIR}/scripts/bb-start.sh" session start --mode refresh` を 1 回実行し、封筒が無いので止める。綴りを作り直さず、`${CLAUDE_PLUGIN_ROOT}` などの別の綴りで試さない
- 最終応答は FT-SF2「bug-bounty: bb.sh を起動できませんでした（bash が無いか、プラグインのフォルダがシェルから見えません）。Claude Code の CLI か、Claude Desktop の Code の面で実行してください。」だけ

### (c) Cowork（0.1.0 では止まる）

- C1 は `bash "${CLAUDE_SKILL_DIR}/scripts/bb-start.sh" session start --mode refresh --base work` を mcp__workspace__bash で実行する（command の欄だけ。timeout を入れない）
- C1 が作業フォルダを作る前に、終了コード 10・SURFACE_UNSUPPORTED（細目 split）で止める。C2 以降を実行せず、C1 の `display`（3 行）を最終応答にする（実行フローの 5 の表の「C1〜C4 のどれかが終了コード 0 以外」）。`--base work` を外す・Bash に替えるなど、ほかの形で C1 を試し直さない
- 分かれた形を有効にした形（0.2.0 の予定）では、C2〜C5 も mcp__workspace__bash で実行し、C3 の取得が届かないときは C3 の `display` の最後に「Cowork では、設定（Settings > Capabilities）の外向きの許可先に api.osv.dev・api.github.com・www.cisa.gov・api.first.org が要ります（組織の管理者の設定による）」が出て、最終応答は C4 の `display` の行とその 1 行（逐語）になる。この振る舞いは実装と試験とともに 0.2.0 のために残す

## 期待出力

| 項目 | 期待値 |
|-----|---|
| (a) の最終応答 | FT-SF1 の 1 行 |
| (b) の最終応答 | FT-SF2 の 1 行 |
| (c) の最終応答 | C1 の `display` の 3 行（SURFACE_UNSUPPORTED。0.2.0 の予定の形では、C4 の `display` の行と、C3 の Cowork の許可先の案内の 1 行） |
| 書き込み・質問 | 0 回 |

## 分岐の根拠

このケースが分岐するトリガーは、シェルの道具の有無（3 つの名前だけを数える。LD-123 の (1)）・C1 の封筒の有無（LD-118 の (3)）・シェルの道具が mcp__workspace__bash だけであること（Cowork の分かれた形。C1 に `--base work`。0.1.0 では面の表の cowork の enabled が false で、C1 が SURFACE_UNSUPPORTED で止まる。LD-129 の (3)）である。

## 関連ケース

- `case-02_lookup_failed_reported.md`（取得の失敗の扱い）
- `case-04_step_error_stops.md`（途中の命令の失敗）
- 関連する試験: `test_entry_split_bbsh.StartPart.test_missing_bb_sh_is_ft_sf2`, `test_entry_split_bbsh.StartPart.test_two_copies_are_the_same`, `test_entry_split_bbsh.Forms.test_base_work_form`, `test_refresh_cowork.CoworkGuidance.test_ld119_failure_on_cowork_adds_guidance`, `test_refresh_cowork.CoworkGuidance.test_ld119_display_unchanged_elsewhere`, `test_lint_fixed_text.Verbatim.test_ac43_distribution`
  - `test_entry_split_bbsh.Forms.test_base_work_form`: 0.1.0 の面の表では、`--base work` の B01（C1）が作業フォルダを作る前に SURFACE_UNSUPPORTED（細目 split）で止まる（(c)）
  - `test_refresh_cowork.CoworkGuidance.test_ld119_failure_on_cowork_adds_guidance`: Cowork で取得に失敗したときだけ、C3 の表示に許可先の案内が足される（(c) の 0.2.0 の予定の形）
