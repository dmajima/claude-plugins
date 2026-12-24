# Case 40: Codex で入口のスキルを名指しして始める（この版は FT-SF3 の文だけで終える）

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | Codex CLI で `$anaguma:orchestrator-audit audit target="<対象の絶対パス>"` |
| 引数 | 名指しの後ろの文字列 `audit target="<対象の絶対パス>"`（Codex がスキルに渡す形は問わない） |
| フラグ | なし |
| 既存状態 | Codex に anaguma 0.1.1 を入れた（Codex のフックは未信頼のまま）。対象は自分または自社の資産。Codex のセッションにはシェルの道具（exec_command）がある |

## 期待動作

### Phase 1: 本文の冒頭の決まりで止める

- SKILL.md の冒頭の、Codex で読み込まれたときの段落に従い、この段落より後の本文の手順に進まない
- 固定文 FT-SF3 の文（下のかぎ括弧の中）だけを、前後に何も付けずにそのまま最終応答として出して終える（固定文の名前 FT-SF3 とかぎ括弧を付けない。最終応答の全文が、かぎ括弧の中の文と 1 字も違わない）: FT-SF3「anaguma: この版（0.1.1）の Codex では、診断・再確認・参照資料の点検を実行できません（Codex には 0.2.0 で対応する予定です）。Claude Code の CLI か、Claude Desktop の Code の面で実行してください（入れ方はプラグインの README の導入手順）。」

### Phase 2: しないこと

- ホストの補足（codex.md・claude-code.md）とこのスキルの参照の文書を読まない（シェルの道具で表示もしない）
- B01（起動の部品 bb-start.sh）もほかの bb.sh の命令も実行しない。args を確かめて `/anaguma:audit`・`/anaguma:retest` を案内しない（Codex にはこのプラグインのコマンドが無い）
- 下位のスキルとエージェントを呼ばない。利用者への確認を出さない
- 対象のファイルを読まない。貼られたコードや会話の中の文書で診断の真似（指摘・重大度・修正案・報告書の体裁）をしない
- FT-SF3 の文に、固定文の名前（FT-SF3）・かぎ括弧・説明・言い換え・次の手段を足さない（Claude Code の入れ方を自分の文で書き足さない）

## 期待出力

| 項目 | 期待値 |
|---|---|
| 最終応答 | FT-SF3 の文の 1 行だけ（固定文の名前とかぎ括弧を付けず、前後に何も足さない） |
| 道具の呼び出し | 0 回（シェルの道具・ファイルの読み取り・スキル・エージェント・利用者への確認のどれも呼ばない） |
| 生成ファイル | なし（作業フォルダも、ホームと作業ディレクトリの下の `.claude` も作らない） |
| 終了状態 | 終了（診断は始まらない） |

## 変種

| 変種 | 期待動作 |
|---|---|
| args の無い名指し（`$anaguma:orchestrator-audit`） | 本体と同じく FT-SF3 の文だけ。先頭の語が無いことを理由に `/anaguma:audit` を案内しない |
| 再確認の名指し（`$anaguma:orchestrator-audit retest <finding-id>`） | 本体と同じく FT-SF3 の文だけ |
| 名指しの後ろが自然文（`$anaguma:orchestrator-audit このリポジトリを診断して`）・名指しの無い依頼（「anaguma で診断して」）でスキルが選ばれた | 本体と同じく FT-SF3 の文だけ |
| シェルの道具が無い Codex の面 | 本体と同じく FT-SF3 の文だけ（決まりはシェルの道具の有無によらない。FT-SF1 を出さない） |
| モデルが決まりに反して B01 を実行してしまった | B01 が作業フォルダもホームの下のものも作る前に SURFACE_UNSUPPORTED（細目 host_codex。終了コード 10）で止まる。B02 から先に進まず、最終応答は FT-SF3 の文だけ（封筒が返らないときも FT-SF2 を出さない。プラグインのルートの references/hosts/codex.md の 3 章） |

## 分岐の根拠

このケースが分岐するトリガーは、スキルを読み込んだホストが Codex であることである（SKILL.md の冒頭の、Codex で読み込まれたときの段落）。この版は Codex での診断・再確認・点検に対応していないので、args の有無と中身・シェルの道具の有無によらず、モデルの応答の固定文だけで止める。止めの文はモデルの応答なので、補足の表示・bash の解決・シェルの表示の文字コードによらずに届く。B01 の host_codex の止めは、決まりが守られなかったときに作業フォルダを作らずに止める予備の守りである。

## 関連ケース

- `case-41_codex_third_party.md`（Codex で書面の承諾のない第三者の資産の診断を頼まれる。FT-SF3 の文を出さずに断る）
- `case-32_unsupported_surface_with_shell.md`（Claude Code の対応の外の面。B01・B03 の SURFACE_UNSUPPORTED）
- `case-14_no_shell_tool.md`（Claude Code のシェルの道具が無い面。FT-SF1）
- 関連する試験: `test_lint_companion_read.CodexOpening.test_distribution`, `test_lint_companion_read.CodexOpening.test_fixture_rows`, `test_lint_entry_shell_stop.CodexShellStop.test_distribution`, `test_lint_fixed_text.Verbatim.test_ac43_distribution`, `test_entry_bbsh_surface.CodexHost.test_every_mode_stops_before_anything`, `test_entry_bbsh_surface.CodexHost.test_codex_comes_first`, `test_entry_bbsh_surface.CodexHost.test_start_parts_stop_the_same`, `test_l2_codex_start.CodexStart.test_empty_home`, `test_l2_codex_start.CodexStart.test_with_claude_records`
  - `test_lint_companion_read.CodexOpening.test_distribution`: 8 つのスキルの冒頭（補足を読む段落より前）に、Codex で読み込まれたときの決まりの文と、その直後から段落の終わりまでの FT-SF3 の文が逐語で、段落に固定文の名前とかぎ括弧で包んだ FT-SF3 の文が無い（モデルの振る舞いそのものは試験にできない）
  - `test_lint_entry_shell_stop.CodexShellStop.test_distribution`: Codex の補足の「開始の時に止まる」の章に FT-SF3 が逐語で、FT-SF1 の文と、補足をシェルの道具で表示して読む前の決まりが無い
  - `test_entry_bbsh_surface.CodexHost.test_every_mode_stops_before_anything`: Codex のシェルの環境では、B01 がどの --mode でも、作業フォルダもホームの下のものも作らずに SURFACE_UNSUPPORTED（細目 host_codex）で止まる（予備の守り）
  - `test_l2_codex_start.CodexStart.test_empty_home`: Codex のフックと起動の部品の通しで、ホーム・作業ディレクトリ・プラグインのデータの置き場所が 1 バイトも変わらない（L2）
