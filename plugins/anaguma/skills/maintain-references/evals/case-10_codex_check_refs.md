# Case 10: Codex で参照資料の点検のスキルを名指しする（この版は FT-SF3 の文だけで終える）

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | Codex CLI で `$anaguma:maintain-references check-refs` |
| 引数 | 名指しの後ろの文字列 `check-refs`（Codex がスキルに渡す形は問わない） |
| フラグ | なし |
| 既存状態 | Codex に anaguma 0.1.0 を入れた（Codex のフックは未信頼のまま）。Codex のセッションにはシェルの道具（exec_command）がある |

## 期待動作

### Phase 1: 本文の冒頭の決まりで止める

- SKILL.md の冒頭の、Codex で読み込まれたときの段落に従い、実行フローの 0（args の確かめ）にも C1 にも進まない
- 固定文 FT-SF3 の文（下のかぎ括弧の中）だけを、前後に何も付けずにそのまま最終応答にする（固定文の名前 FT-SF3 とかぎ括弧を付けない。最終応答の全文が、かぎ括弧の中の文と 1 字も違わない）: FT-SF3「anaguma: この版（0.1.0）の Codex では、診断・再確認・参照資料の点検を実行できません（Codex には 0.2.0 で対応する予定です）。Claude Code の CLI か、Claude Desktop の Code の面で実行してください（入れ方はプラグインの README の導入手順）。」

### Phase 2: しないこと

- ホストの補足と、このスキルの参照の文書を読まない（シェルの道具で表示もしない）
- C1〜C5 のどれも実行しない。`/anaguma:check-refs` を案内しない（Codex にはこのプラグインのコマンドが無い）
- 資料の期限を自分で数えるなどの点検の真似をしない。出典を取り直さない

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 最終応答 | FT-SF3 の文の 1 行だけ（固定文の名前とかぎ括弧を付けず、前後に何も足さない） |
| 道具の呼び出し | 0 回 |
| 生成ファイル | なし（作業フォルダも、ホームの下の `.claude` も作らない） |
| 終了状態 | 終了（点検は始まらない） |

## 変種

| 変種 | 期待動作 |
|-----|---|
| args の無い名指し（`$anaguma:maintain-references`）・自然文の依頼（「anaguma の参照資料の鮮度を点検して」） | 本体と同じく FT-SF3 の文だけ。実行フローの 0 の 1 行（コマンドの案内）を出さない |
| シェルの道具が無い Codex の面 | 本体と同じく FT-SF3 の文だけ（FT-SF1 を出さない） |
| モデルが決まりに反して C1 を実行してしまった | C1 が作業フォルダもホームの下のものも作る前に SURFACE_UNSUPPORTED（細目 host_codex。終了コード 10）で止まる。C2 から先に進まず、最終応答は FT-SF3 の文だけ（プラグインのルートの references/hosts/codex.md の 3 章） |

## 分岐の根拠

このケースが分岐するトリガーは、スキルを読み込んだホストが Codex であることである（SKILL.md の冒頭の、Codex で読み込まれたときの段落）。args の確かめ（実行フローの 0）は Claude Code のコマンドからの起動の決まりで、Codex では使わない。C1 の host_codex の止めは、決まりが守られなかったときに作業フォルダを作らずに止める予備の守りである。

## 関連ケース

- `case-05_shell_and_launch.md`（Claude Code のシェルの道具が無い面と、C1 が封筒を返さない面）
- `case-08_not_from_command.md`（Claude Code でコマンドの外から起動されたとき）
- 関連する試験: `test_lint_companion_read.CodexOpening.test_distribution`, `test_lint_companion_read.CodexOpening.test_fixture_rows`, `test_entry_bbsh_surface.CodexHost.test_start_parts_stop_the_same`, `test_l2_codex_start.CodexStart.test_empty_home`
  - `test_lint_companion_read.CodexOpening.test_distribution`: このスキルの冒頭（補足を読む段落より前）に、Codex で読み込まれたときの決まりの文と、その直後から段落の終わりまでの FT-SF3 の文が逐語で、段落に固定文の名前とかぎ括弧で包んだ FT-SF3 の文が無い（モデルの振る舞いそのものは試験にできない）
  - `test_entry_bbsh_surface.CodexHost.test_start_parts_stop_the_same`: このスキルの起動の部品で C1（--mode refresh）を起こしても、何も作らずに host_codex で止まる（予備の守り）
