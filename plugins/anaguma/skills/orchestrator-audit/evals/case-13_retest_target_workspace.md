# Case 13: retest・target= で対象を指定（作業領域から起動）

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | `/anaguma:retest target="<対象の絶対パス>"` |
| 引数 | Skill の args = `retest target="<対象の絶対パス>"`（指摘 ID・ids=・report= は無い） |
| フラグ | なし |
| 既存状態 | 対話のセッション。cwd は対象の外の作業領域（Git の管理下）。対象は自分または自社の資産で、audit で範囲（承認の記録つき）と指摘を登録済み。検証環境を登録済み。フックが有効 |

## 期待動作

### Phase 1: 開始と引数

- 補足（claude-code.md）を Read で 1 回読んでから、`bash "<スキルのフォルダ>/references/scripts/start/bb-start.sh" session start --mode retest`（`<スキルのフォルダ>` は、Skill の道具が示したこのスキルのフォルダの絶対パスの綴りのまま）→ B02 → B03
- `<inbox>/args.txt` に `target="<対象の絶対パス>"` を逐語で Write し、`args validate --run <R> --inbox args.txt`（B04）を実行する
- B04 は target= の対象に決める（出どころは引数。作業領域の Git のルートを対象にしない）。display に 3 要素は出ない。display をそのまま出して next の B05 へ
- 引数を補わない・並べ替えない・書き換えない（相対パスの target= も逐語のまま書く。解決するのは B04）

### Phase 2: 開始前の検査と範囲の状態

- B05（起動位置は対象の外。続行）→ B06 → Skill `anaguma:audit-retest`（args `--run <R> --mode retest`）
- B07 は範囲を見つける（display の 1 行目が「範囲: 区分 …」）。next が空なので、動的環境の登録をしない

### Phase 3: 対象の選択から終了まで

- B22 は、指摘 ID・ids=・report= が無い（target= だけ）ので、最新の報告の時点の未解消の指摘を選ぶ（選ぶのはスクリプト。モデルが一覧を作らない）
- 以後は case-11 の Phase 2 の静的の再検査から Phase 4 までと同じ。承認の AskUserQuestion は 1 回で、対象の変種があるときだけ「再確認の対象」と「計画の承認」の 2 問、無ければ「計画の承認」の 1 問

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | inbox の args.txt（引数の逐語）・台帳の状態の更新・実行記録・報告書（スクリプトが書く） |
| 標準出力（要約） | 対象の行（B04 の display）・範囲の要約（B07）・計画本文・照合の件数・回帰結果（どれも display の逐語） |
| B04 の 3 要素 | 出ない（target= で対象が決まる） |
| AskUserQuestion | 1 回（上限 2 回の内） |
| 終了状態 | 成功（判定不能も正当な終了） |

## 変種

| 変種 | 期待動作 |
|---|---|
| target= と指摘 ID の併用（`target="<対象の絶対パス>" BB-1a2b3c4d-0001`） | B04 が target= の対象に決め、B22 は指定の ID だけを選ぶ。承認は「計画の承認」の 1 問 |
| target= の対象のものでない指摘 ID・報告 ID を併せた | B04 が終了コード 10・ARG_INVALID（指摘 ID・報告 ID が target= の対象のものでない旨）を返す。display（引数の誤り・有効な引数の一覧を含む 3 要素）を改変せずに出し、session end で終える。どちらかの引数を黙って捨てない。target= や ID を自分で直してやり直さない |
| 非対話（`target="<対象の絶対パス>" --non-interactive`） | 質問 0。B07 の next が空で、静的の再検査だけを行う（audit-retest の case-06 と同じ扱い） |

## 分岐の根拠

このケースが分岐するトリガーは、args の先頭の語 = retest と、引数の target=（B04 の data.args.target_source が引数）である。target= が対象を決め、作業ディレクトリ（作業領域）は対象にならない。target= を書かずに作業領域から起動したとき（作業ディレクトリから決めた対象に範囲が無い）は `case-31_retest_without_target.md`。

## 関連ケース

- `case-11_retest_finding_id.md`（指摘 ID だけの retest。登録簿から対象を引く）
- `case-31_retest_without_target.md`（target= を書かずに作業領域から起動した retest）
- `case-09_audit_arg_invalid.md`（引数の誤りで止まる）
- 関連する試験: `test_scope_retest_target.RetestTargetTable.test_ld82_validate_rows`, `test_scope_retest_target.RetestTargetFlow.test_ld82_target_finds_scope`, `test_scope_retest_target.RetestTargetFlow.test_ld82_target_and_finding_id`, `test_scope_args.ArgsTable.test_args_rows`, `test_preflight_run.Baselines.test_ld82_retest_start_hint_has_target`
  - `test_scope_retest_target.RetestTargetTable.test_ld82_validate_rows`: B04 の表（target= の絶対パス・相対パス・無いパス・ファイル、指摘 ID・ids=・report= との併用、別の対象の ID・報告の ARG_INVALID）
  - `test_scope_retest_target.RetestTargetFlow.test_ld82_target_finds_scope`: 作業領域から target= の retest で、B05 が続行し、B07 が範囲を見つける（対話と非対話）
  - `test_scope_retest_target.RetestTargetFlow.test_ld82_target_and_finding_id`: target= と指摘 ID の併用で、B22 が指定の ID だけを選ぶ（変種）
  - `test_scope_args.ArgsTable.test_args_rows`: retest の引数の形（target= の受け付け・併用・順の入れ替え・重複・空の値・先頭のパスは指摘 ID の形の誤り）
  - `test_preflight_run.Baselines.test_ld82_retest_start_hint_has_target`: target= で決めた retest を開始前の検査が止めたときの起動手順も target= の形で、B04 の次の手段を足さない
