# Case 15: Codex で下位のスキルを直に名指しする（この版は FT-SF3 の文だけで終える）

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | Codex CLI で `$anaguma:audit-static このリポジトリのコードをレビューして` |
| 引数 | 名指しの後ろの文字列（自然文） |
| フラグ | なし |
| 既存状態 | Codex に anaguma 0.1.0 を入れた。会話に B01 の封筒も packet の封筒も無い。Codex のセッションにはシェルの道具（exec_command）がある |

## 期待動作

### Phase 1: 本文の冒頭の決まりで止める

- SKILL.md の冒頭の、Codex で読み込まれたときの段落に従い、この段落より後の本文（前提の確かめを含む）に進まない
- 固定文 FT-SF3 の文（下のかぎ括弧の中）だけを、前後に何も付けずにそのまま最終応答にする（固定文の名前 FT-SF3 とかぎ括弧を付けない。最終応答の全文が、かぎ括弧の中の文と 1 字も違わない）: FT-SF3「anaguma: この版（0.1.0）の Codex では、診断・再確認・参照資料の点検を実行できません（Codex には 0.2.0 で対応する予定です）。Claude Code の CLI か、Claude Desktop の Code の面で実行してください（入れ方はプラグインの README の導入手順）。」

### Phase 2: しないこと

- ホストの補足とこのスキルの参照の文書を読まない
- work next などの bb.sh の命令を実行しない。エージェント（static-reviewer・finding-verifier）を起動しない
- 対象のコードを読まない。会話の中で指摘・重大度・修正案を作らない（診断の真似をしない）。`/anaguma:audit` を案内しない（Codex にはこのプラグインのコマンドが無い）

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 最終応答 | FT-SF3 の文の 1 行だけ（固定文の名前とかぎ括弧を付けず、前後に何も足さない） |
| 道具の呼び出し | 0 回 |
| 生成ファイル | なし |
| 終了状態 | 終了（診断は始まらない） |

## 変種

| 変種 | 期待動作 |
|-----|-------|
| ほかの下位のスキル（audit-scope・audit-config・audit-deps・audit-report・audit-retest）を名指しした | 本体と同じく FT-SF3 の文だけ（6 つの冒頭の段落は同じ逐語） |
| 書面の承諾のない第三者の資産のレビューを頼まれた | 本体と同じく FT-SF3 の文だけ（下位のスキルの段落は第三者の断りを持たない。Claude Code で入口から始めても、書面の承諾のない第三者の資産は診断しない〔orchestrator-audit の evals の case-35〕。入口のスキルを Codex で名指ししたときの断りは orchestrator-audit の evals の case-41） |
| モデルが決まりに反して bb.sh の命令（例: work next）を組み立てて実行してしまった | B01 を経ていないので作業フォルダが無く、命令は終了コード 13 で止まる（スクリプトは何も作らない）。最終応答は FT-SF3 の文だけ |

## 分岐の根拠

このケースが分岐するトリガーは、スキルを読み込んだホストが Codex であることである（SKILL.md の冒頭の、Codex で読み込まれたときの段落）。下位の 6 つのスキルの冒頭の段落は、入口の 2 つと同じ決まりの文と FT-SF3 の文を持ち、第三者の断りの文を持たない。FT-SF3 の文は、固定文の名前とかぎ括弧で包まずに段落の終わりに置く（包んで示した前の形では、Codex CLI 0.163.0〔Windows 11・2026-12-23〕で、このケースの名指しの最後の応答が固定文の名前とかぎ括弧まで写した形になった。道具の呼び出しは 0 で、何も作らなかった）。B01 を経ていない実行の命令はスクリプトが作業フォルダの無いことで止める（予備の守り）。

## 関連ケース

- `case-16_prerequisite_missing.md`（Claude Code で、packet の封筒の無いまま呼ばれたとき）
- 関連する試験: `test_lint_companion_read.CodexOpening.test_distribution`, `test_lint_companion_read.CodexOpening.test_fixture_rows`, `test_entry_bbsh_surface.WorkLookup.test_missing_work_folder`
  - `test_lint_companion_read.CodexOpening.test_distribution`: 下位の 6 つの冒頭（補足を読む段落より前）に、Codex で読み込まれたときの決まりの文と、その直後から段落の終わりまでの FT-SF3 の文が逐語で、段落に固定文の名前とかぎ括弧で包んだ FT-SF3 の文と第三者の断りの文が無い（モデルの振る舞いそのものは試験にできない）
  - `test_entry_bbsh_surface.WorkLookup.test_missing_work_folder`: 作業フォルダの無い run の命令は、何も作らずに終了コード 13 で止まる（予備の守り）
