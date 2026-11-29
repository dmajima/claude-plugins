# Case 05: シェルの道具が無い面・C1 が封筒を返さない面・Cowork の点検

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 「bug-bounty:maintain-references で参照資料の鮮度を点検して」 |
| 引数 | なし |
| フラグ | なし |
| 既存状態 | 次の 3 つのどれか: (a) Claude Desktop の Chat などで、Bash・PowerShell・mcp__workspace__bash のどれも無い / (b) シェルの道具はあるが、C1 が封筒を返さない（起動の部品か bash が見つからない終了コード 127） / (c) Cowork（シェルの道具は mcp__workspace__bash だけ）で、作業フォルダ W を接続したタスク。外向きの許可先に照会先が入っていない |

## 期待動作

### (a) シェルの道具が無い

- C1 を試みず、FT-SF1「bug-bounty: この面（シェルの道具が無い面。Claude Desktop の Chat など）では診断を実行できません。Claude Code の CLI か、Claude Desktop の Code の面・Cowork で実行してください。」だけを最終応答にする。会話の中で点検の真似（資料の期限の判断など）をしない

### (b) C1 が封筒を返さない

- `bash "${CLAUDE_SKILL_DIR}/scripts/bb-start.sh" session start --mode refresh` を 1 回実行し、封筒が無いので止める。綴りを作り直さず、`${CLAUDE_PLUGIN_ROOT}` などの別の綴りで試さない
- 最終応答は FT-SF2「bug-bounty: bb.sh を起動できませんでした（bash が無いか、プラグインのフォルダがシェルから見えません）。Claude Code の CLI か、Claude Desktop の Code の面で実行してください。」だけ

### (c) Cowork

- C1 は `bash "${CLAUDE_SKILL_DIR}/scripts/bb-start.sh" session start --mode refresh --base work` を mcp__workspace__bash で実行する（command の欄だけ。timeout を入れない）。C2〜C5 も mcp__workspace__bash で、`next` の command のまま実行する
- C3 の取得が届かず、C3 の `display` の最後に「Cowork では、設定（Settings > Capabilities）の外向きの許可先に api.osv.dev・api.github.com・www.cisa.gov・api.first.org が要ります（組織の管理者の設定による）」が出る。取り直さない
- 最終応答は C4 の `display` の行と、その後に C3 の案内の 1 行（逐語）だけ（届かなかった対象は「点検不能」のまま。C3 のほかの行は入れない）

## 期待出力

| 項目 | 期待値 |
|-----|---|
| (a) の最終応答 | FT-SF1 の 1 行 |
| (b) の最終応答 | FT-SF2 の 1 行 |
| (c) の最終応答 | C4 の `display` の行と、C3 の Cowork の許可先の案内の 1 行 |
| 書き込み・質問 | 0 回 |

## 分岐の根拠

このケースが分岐するトリガーは、シェルの道具の有無（3 つの名前だけを数える。LD-123 の (1)）・C1 の封筒の有無（LD-118 の (3)）・シェルの道具が mcp__workspace__bash だけであること（Cowork。C1 に `--base work`）である。

## 関連ケース

- `case-02_lookup_failed_reported.md`（取得の失敗の扱い）
- `case-04_step_error_stops.md`（途中の命令の失敗）
- 関連する試験: `test_entry_split_bbsh.StartPart.test_missing_bb_sh_is_ft_sf2`, `test_entry_split_bbsh.StartPart.test_two_copies_are_the_same`, `test_refresh_cowork.CoworkGuidance.test_ld119_failure_on_cowork_adds_guidance`, `test_refresh_cowork.CoworkGuidance.test_ld119_display_unchanged_elsewhere`, `test_lint_fixed_text.Verbatim.test_ac43_distribution`
  - `test_refresh_cowork.CoworkGuidance.test_ld119_failure_on_cowork_adds_guidance`: Cowork で取得に失敗したときだけ、C3 の表示に許可先の案内が足される（(c)）
