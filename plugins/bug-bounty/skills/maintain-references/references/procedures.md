# 実行手順（maintain-references）

このファイルはスキル `maintain-references` の手順の細部を書く。SKILL.md の実行フローが正で、本ファイルはその補足である。命令の呼び名 C1〜C5 は SKILL.md の実行フローの 4 の表と同じ。禁止事項は [rules.md](rules.md)、エージェントの運用は [agents.md](agents.md)。

> 環境構築の手順は持たない（setup.md を置かない）。venv は bb.sh の C1（`session start`）が作業フォルダ（CLI・Code の面はホーム側の基点、Cowork は作業フォルダ W の基点）に作り、C5（`session end`）が消す（プラグインの `references/scripts/setup/`）。モデルは python と pip を直接呼ばない。
>
> 「Bash」は、その面のシェルの道具を指す（CLI・Code の面は Bash、Cowork は mcp__workspace__bash。Cowork では command の欄だけを入れ、timeout を入れない）。

## 1. 全体の流れ

```mermaid
flowchart TD
  C1["C1 session start --mode refresh（SKILL.md の命令）"] -->|"終了コード 0"| C2["C2 refresh scan（next）"]
  C1 -->|"終了コード 0 以外・封筒なし"| X1["止める"]
  C2 -->|"終了コード 0"| C3["C3 refresh fetch（next）"]
  C2 -->|"終了コード 0 以外・封筒なし"| X2["止める"]
  C3 -->|"終了コード 0（取得の失敗も 0）"| C4["C4 refresh report（next）"]
  C3 -->|"終了コード 0 以外・封筒なし"| X3["止める"]
  C4 -->|"終了コード 0"| C5["C5 session end（next）"]
  C4 -->|"終了コード 0 以外・封筒なし"| X4["止める"]
  C5 --> OUT["最終応答: C4 の display だけ（Cowork の許可先の案内の 1 行が C3 にあれば後ろに足す）"]
  X1 --> STOP["最終応答: 止めた命令の display（C1 の封筒なしは FT-SF2、ほかの封筒なしは Bash の出力の末尾）"]
  X2 --> STOP
  X3 --> STOP
  X4 --> STOP
```

## 2. 命令ごとの処理と封筒

`<ENTRY>` は C1 の封筒の `data.entry`、`<R>` は同じ封筒の `run_id`。Bash の timeout は、`next` の `timeout_ms` が整数ならその値、null なら 600000 にする（timeout を省いた Bash は 2 分で背景に回り、結果が次のターンに回る）。「取り決め」の欄は、スクリプトのコメントが使うサブコマンドの ID。

| 命令 | 取り決め | 文字列（`bash "<ENTRY>"` の後） | 処理（担当） | display | next |
|---|---|---|---|---|---|
| C1 | B01 | `session start --mode refresh`（Cowork は末尾に `--base work`。起動の部品 `${CLAUDE_SKILL_DIR}/scripts/bb-start.sh` が bb.sh に渡す） | bash: run_id・作業フォルダ・venv / python: 状態と venv の記録・期限切れの印の掃除。点検では canary を出さず、窓を開かない | 残った作業フォルダの件数（あるとき） | C2 |
| C2 | B33 | `refresh scan --run <R>` | refresh_scan: 確認日と層ごとの確認間隔から期限切れ・欄の不正を数える（止めない） | 1 行（資料の項目・期限切れ・欄の不正・最も古い確認日・取得の対象の件数） | C3 |
| C3 | B33 | `refresh fetch --run <R>` | refresh_net: 許可リストの固定の URL と robots.txt だけを GET で取得する。版・日付・件数・形を確かめた ID だけを取り出す | 1 行（対象・取得・手動確認・失敗・要求の件数）。失敗があれば `reasons` に `LOOKUP_FAILED`。Cowork で失敗があれば、最後に「Cowork では、設定（Settings > Capabilities）の外向きの許可先に api.osv.dev・api.github.com・www.cisa.gov・api.first.org が要ります（組織の管理者の設定による）」の 1 行（届かなかった対象は今のとおり失敗として数える） | C4 |
| C4 | B33 | `refresh report --run <R>` | refresh_scan: 資料の項目を要更新・要確認・異常なし・点検不能に分け、状態（完了・一部失敗・失敗）を決める | 報告の全行（40 行以内） | C5 |
| C5 | B31 | `session end --run <R>` | python: 窓の印の後始末と状態の記録 / bash: venv と作業フォルダの削除 | 点検では空 | 空 |

- C1 は SKILL.md の命令の文字列で実行する。起動の部品が見つからないと C1 は終了コード 127 で封筒なしに終わり、部品はあってプラグインの bb.sh が見つからないと、部品が FT-SF2 の封筒（終了コード 13）を出す。どちらも止め、綴りを作り直さない（bb.sh を起動してよいのは SKILL.md の C1 と封筒の `next` の形だけ）
- C2〜C5 の `command` は、実行の前に上の表の形（`bash "<ENTRY>" <文字列>`）と全体が一致することを確かめる。`<ENTRY>` と `<R>` が C1 の封筒の値と違う・余分な語がある・順が違うときは実行せずに止める
- 走査と取得の結果は作業フォルダの `tmp/` に置かれ、C5 で消える。モデルはこれらのファイルを Read しない（報告に要るものは C4 の `display` にある）

## 3. 封筒の読み方

封筒は Bash の出力のうち `{"bb":"1"` で始まる 1 行（UTF-8 の JSON）。ほかの行は人向けの標準エラーで、読まなくてよい。

| 欄 | 使い方 |
|---|---|
| `exit` | 0 なら次へ進む。0 以外なら止める（SKILL.md の実行フローの 5 の表） |
| `display` | C4 のときは最終応答。止めたときはその封筒のものを最終応答にする |
| `next` | 次の命令。`[{"tool":"Bash","command":"…","timeout_ms":null}]` の形で、1 つ目だけを使う |
| `run_id`・`data.entry` | C1 の封筒の値を控え、2 章の形の確かめに使う |
| `reasons` | 読むだけ。中身（`LOOKUP_FAILED` など）では止めない |
| `data` のほかの欄・`stop` | 読まなくてよい。値を最終応答に書き足さない |

## 4. 最終応答の作り方

- C4 の封筒の `display` の要素を、順に 1 要素 1 行で出す
- 1 行目は「鮮度点検 <日付>: <状態> / 要更新 N・要確認 N・異常なし N・点検不能 N」、最後の行は「前回の成功日: … / 次回予定日（月次の目安）: …」になる（どちらもスクリプトが作る）
- C3 の `display` に Cowork の許可先の案内の行（「Cowork では、設定（Settings > Capabilities）の外向きの許可先に」で始まる行。2 章の C3 の行）があれば、その 1 行だけを逐語で、C4 の `display` の最後の行の後に足す。C3 のほかの行は足さない

| 判定 | 最終応答 |
|---|---|
| OK | `display` の行だけ（前後に何も無い。Cowork の許可先の案内の 1 行が C3 にあれば、その 1 行だけを最後に足す） |
| NG | 「点検が完了しました。以下が報告です」などの前置き・見出し・締めの文を足す |
| NG | 行を要約・翻訳・言い換え・並べ替え・削除する（「点検不能」を「更新なし」にするなど） |
| NG | 「sources.json を更新しますか」などの質問、「更新してください」などの依頼・提案を足す |
| NG | `display` をコードフェンスや表に組み替える |
| NG | 時刻・実行の番号・作業フォルダのパスなど、`display` に無い値を足す |

## 5. 止めたときの最終応答

| 止めた場所 | 最終応答 |
|---|---|
| 封筒がある（終了コード 0 以外・`next` が空・形が違う） | その封筒の `display` の行だけ |
| C1 の封筒が無い（終了コード 127 を含む。道具の実行の不許可を除く） | FT-SF2 の固定文（SKILL.md の実行フローの 1 の逐語）だけ |
| C2〜C4 の封筒が無い（終了コード 127・時間切れ・道具の実行の不許可を含む）・C1 の時間切れと不許可 | Bash の出力の末尾 10 行までを、そのまま |

- 止めたら、残りの命令（C5 を含む）を実行しない。`next` が空の封筒の後に、命令を `data.entry` と `run_id` から組み立てない
- C2〜C4 で止めたとき、作業フォルダは基点（CLI・Code の面は `~/.claude/.local/plugins/bug-bounty/work/`、Cowork は W の `.claude/.local/plugins/bug-bounty/work/`）に残り、次回の C1 が「前回までの実行で残った作業フォルダ」として数える（自動では消さない）。C1 が終了コード 0 以外のときは、bb.sh がその実行の作業フォルダを消している。どちらの場合もモデルは消さない
- 止めた理由を推測で書き足さない。やり直し（同じ命令の再実行・停止ファイルの削除）をしない

## 6. 冪等と記録

- 同じ資産・同じ日・同じ取得の結果なら同じ報告になる（並びと件数はスクリプトが決める）。モデルは報告に値を足さない
- 点検はプラグインの資料・リポジトリに何も残さない。前回の成功日は出典一覧の `last_checked` の最新から求め、メンテナがリリースのときに更新する
