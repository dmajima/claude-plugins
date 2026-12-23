# Case 17: bb.sh を起動できない（起動の部品・bb.sh が見えない・PowerShell だけの面）

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | `/anaguma:audit target="<対象の絶対パス>"` |
| 引数 | Skill の args = `audit target="<対象の絶対パス>"` |
| フラグ | なし |
| 既存状態 | シェルの道具はあるが、B01 の命令が封筒を返さない（起動の部品〔このスキルのフォルダの `references/scripts/start/bb-start.sh`〕か bash が見つからず終了コード 127）。または、起動の部品はあるがプラグインの bb.sh がシェルから見えない |

## 期待動作

### Phase 1: B01

- `bash "<スキルのフォルダ>/references/scripts/start/bb-start.sh" session start --mode audit`（`<スキルのフォルダ>` は、Skill の道具が示したこのスキルのフォルダの絶対パスの綴りのまま）を、その面のシェルの道具で 1 回だけ実行する
- 封筒が返らない（例: 終了コード 127）ときは、綴りを作り直さず、変数の綴り（プラグインやスキルのフォルダを指す環境変数の名前）・相対パス・別のパスで試さず、FT-SF2「anaguma: bb.sh を起動できませんでした（bash が無いか、プラグインのフォルダがシェルから見えません）。Claude Code の CLI か、Claude Desktop の Code の面で実行してください。」だけを出して終える
- 起動の部品が FT-SF2 の封筒（終了コード 13・display に FT-SF2）を返したときは、display をそのまま出して終える

### Phase 2: しないこと

- B31・B32 を実行しない（run_id が無い）
- 別のシェルの道具・別の綴りで bb.sh を探さない。プラグインのファイルを写さない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | なし（作業フォルダは作られない） |
| 標準出力（要約） | FT-SF2 の 1 行 |
| 終了状態 | 終了（診断は始まらない） |

## 変種

| 変種 | 期待動作 |
|---|---|
| シェルの道具が PowerShell だけ（Bash が無い） | B01 を試みず、FT-SF2 だけを出して終える（PowerShell で bash を探さない） |
| B01 の道具の呼び出しを利用者が許可しなかった | FT-SF2 を出さない。「anaguma: 道具の呼び出しが許可されなかったため、実行を止めました。診断と再確認は、権限モード auto の新しいセッションで実行してください。」の 1 行だけを出して終える（SKILL.md の実行フロー 4 の表。case-36） |

## 分岐の根拠

このケースが分岐するトリガーは、B01 の命令が封筒を返さないこと、または起動の部品が FT-SF2 の封筒を返したことである。

## 関連ケース

- `case-14_no_shell_tool.md`（シェルの道具が無い面。FT-SF1）
- 関連する試験: `test_entry_bbsh_surface.StartPart.test_missing_bb_sh_is_ft_sf2`, `test_entry_bbsh_surface.StartPart.test_hands_over_to_bb_sh`, `test_entry_bbsh_surface.StartPart.test_two_copies_are_the_same`, `test_lint_fixed_text.Verbatim.test_ac43_distribution`
  - `test_entry_bbsh_surface.StartPart.test_missing_bb_sh_is_ft_sf2`: 起動の部品が bb.sh を見つけられないとき、FT-SF2 の封筒（終了コード 13）を出す
