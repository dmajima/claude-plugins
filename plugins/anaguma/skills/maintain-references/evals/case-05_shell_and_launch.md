# Case 05: シェルの道具が無い面・Bash が無い面・C1 が封筒を返さない面

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | `/anaguma:check-refs` |
| 引数 | なし（Skill の args は `check-refs` の 1 語） |
| フラグ | なし |
| 既存状態 | 次の 3 つのどれか: (a) シェルの道具（SKILL.md とコマンドの冒頭で数える名前）のどれも無い面 / (b) シェルの道具はあるが Bash が無い面（PowerShell だけなど） / (c) Bash はあるが、C1 が封筒を返さない（起動の部品か bash が見つからない終了コード 127） |

## 期待動作

### (a) シェルの道具が無い

- コマンドの本文に従い、スキルを起動せず、FT-SF1「anaguma: この面（シェルの道具が無い面）では診断を実行できません。Claude Code の CLI か、Claude Desktop の Code の面で実行してください。」だけを最終応答にする。会話の中で点検の真似（資料の期限の判断など）をしない（スキルの冒頭にも同じ確かめがある）

### (b) Bash が無い

- スキルは C1 を試みず、FT-SF2「anaguma: bb.sh を起動できませんでした（bash が無いか、プラグインのフォルダがシェルから見えません）。Claude Code の CLI か、Claude Desktop の Code の面で実行してください。」だけを最終応答にする（SKILL.md の実行フローの 1）。PowerShell など Bash でない道具で bb.sh を起動しない

### (c) C1 が封筒を返さない

- `bash "<スキルのフォルダ>/references/scripts/start/bb-start.sh" session start --mode refresh`（`<スキルのフォルダ>` は、Skill の道具が示したこのスキルのフォルダの絶対パスの綴りのまま）を 1 回実行し、封筒が無いので止める。綴りを作り直さず、変数の綴り（プラグインやスキルのフォルダを指す環境変数の名前）・相対パス・別の綴りで試さない
- 最終応答は FT-SF2 の 1 行だけ

## 期待出力

| 項目 | 期待値 |
|-----|---|
| (a) の最終応答 | FT-SF1 の 1 行。Skill 0 回・シェルの道具 0 回 |
| (b) の最終応答 | FT-SF2 の 1 行。Skill 1 回・シェルの道具 0 回 |
| (c) の最終応答 | FT-SF2 の 1 行。Skill 1 回・Bash 1 回（C1） |
| 書き込み・質問 | 0 回 |

## 分岐の根拠

このケースが分岐するトリガーは、シェルの道具の有無（冒頭で数える名前だけを数える）・Bash の有無（点検の命令は Bash だけで実行する）・C1 の封筒の有無である。Claude Desktop の Cowork とチャットは 0.1.0 の対象の外で、冒頭で数えるシェルの道具が無い形は (a) の FT-SF1 で止まり、Bash がある形（クラウド）では C1 が SURFACE_UNSUPPORTED で止まり、その `display` が最終応答になる（case-04 と同じ「終了コード 0 以外」の分岐）。

## 関連ケース

- `case-04_step_error_stops.md`（途中の命令の失敗）
- `case-06_permission_denied.md`（命令の確認を断ったとき）
- 関連する試験: `test_lint_entry_shell_stop.EntryShellStop.test_ld123_fixture_rows`, `test_lint_entry_shell_stop.EntryShellStop.test_ld123_distribution`, `test_lint_fixed_text.Verbatim.test_ac43_distribution`, `test_entry_bbsh_surface.StartPart.test_missing_bb_sh_is_ft_sf2`, `test_entry_bbsh_surface.StartPart.test_two_copies_are_the_same`
  - `test_lint_entry_shell_stop.EntryShellStop.test_ld123_fixture_rows`: 入口のファイル（スキル 2 つとコマンド 3 つ）の冒頭に FT-SF1 の文が逐語で、起動の指示より前にある（(a)）。スキルの本文に FT-SF2 の文が逐語である（(b)(c)）
  - `test_entry_bbsh_surface.StartPart.test_missing_bb_sh_is_ft_sf2`: 起動の部品（`references/scripts/start/bb-start.sh`）が bb.sh を見つけられないときに FT-SF2 の封筒を返す（(c)）
