# checks/

## 目的

配布物（プラグインのフォルダの全体）の決定論の検査（lint）を置く。各モジュールは配布物の根を受け取り、違反（パス・行・規則・内容）の一覧を返す。違反が 0 件なら合格。試験（`../tests/test_lint_*.py`。1 本 = 1 検査）と自己試験（B34）から呼ぶ。

## ファイル一覧

| ファイル | 検査（関数） | AC |
|---|---|---|
| `distribution.py` | 配布物の列挙（`snapshot`・`pin`。ここ 1 か所）と検査の対象の決め（試験と誤検知ベンチの検体の除外と許可。「検査の対象」の節）・同梱しない形式（`check_bundle`）・references の 300 行（`check_line_limit`） | AC-33・LD-52 |
| `ast_rules.py` | Python の AST の 9 検査（`check_network`・`check_environ`・`check_writes`・`check_forbidden`・`check_subprocess`・`check_head`・`check_imports`・`check_encoding`・`check_cli`） | AC-02 (iii)〜(vi)・AC-55 |
| `sh_rules.py` | 全 `*.sh` と hooks.json の command の bash 4 以降の構文・LF・shebang（`check`。例外は、版で分けた 1 行の形の EPOCHSECONDS だけ〔bash 3.2・4 では読まれない。LD-132 の補い 2 の N-2〕） | AC-55 |
| `frontmatter.py` | スキル・エージェント・コマンドの frontmatter（`check`） | AC-02 (i)(ii) |
| `reason_codes.py` | 配布物の大文字の符号が理由コードの一覧の中（`check`） | AC-24 (d) |
| `fixed_text.py` | 固定文の逐語（`check_verbatim`）と長さ（`check_length`） | AC-43 |
| `wording.py` | 持ち込まない振る舞い（`check_conduct`）・フックの機能の文の語（`check_hooks`） | AC-37・AC-43 |
| `readme.py` | プラグインの README の必須の節と固定文（`check`。実物にも適用する。節ごとの固定文に LD-90 の (2) の FT-D1〜D3・FT-C3 を含む） | AC-43・AC-08・AC-33（LD-64・LD-90） |
| `provenance.py` | 出典台帳と引き継いだファイルの双方向（`check_ledger`）・引用の上限（`check_quotes`） | AC-33 |
| `hidden_chars.py` | 隠し文字・会話の型の区切りの印・セクション記号（`check`） | AC-41 |
| `classc.py` | 分類 C の n-gram（`check_ngrams`）・検査文字列（`check_teststrings`）・plugin.json と名前と台帳（`check_manifest`） | AC-41・AC-33 |
| `synthetic.py` | fixture・evals・デモの合成データ（`check`）。値の許可（予約名・許可台帳・代表の公開アドレス・電話の形）の定数もここ（LD-72） | AC-32 |
| `knowledge_lint.py` | 知識資産の鮮度の 6 欄（`check`） | AC-27・LD-51 |
| `traceability.py` | evals の安全系の表と安全系に入れないケースの表の振り分け・ケースの「- 関連する試験:」の 1 行と表の ID の一致・ID の実在（`check`） | AC-38・LD-62 |
| `surface_lint.py` | 面の表の形と 0.1.0 の不変条件（`check_profiles`。cowork の egress_tls_relay は none か unknown だけ〔L-4〕）・許可名の /2 の規則と面の表・hooks.json の matcher との突き合わせ（`check_allowlist`）・公開の関門（`check_release_gate`。2026-11-30 から試験の APPLY_TO_DISTRIBUTION が True で、ふだんの試験で実物に当てる。cowork の enabled が false の間は cowork の欄と vm の道具を数えない。利用ルール 10） | LD-114・LD-124・LD-129 |

## 利用ルール

1. 呼び方: `from checks import ast_rules` → `ast_rules.check_network(root)`。`root` を省くと実物のプラグインの根。返り値は `distribution.Violation`（`path`・`line`・`rule`・`detail`）の一覧で、`distribution.render()` で 1 件 1 行の文字列にする
2. 配布物の列挙は `distribution.snapshot()` だけで行う（`__pycache__` を除き、リンクと junction は辿らない）。git を呼ばない。ファイルを書かない（読むのは `"rb"` の open だけ）。ネットワークを使わない
3. 試験の fixture（違反を含む配布物の写し）は試験の中で一時フォルダに作る。隠し文字・秘密の形の値・公開のアドレス・会話の型の印は、ソースに書かず実行時に組み立てる（この配布物そのものも同じ検査に掛かる）
4. ハッシュ一覧（`../../provenance/*.sha256`）の平文（分類 C の内容・検査文字列）を、違反の内容・画面・ファイルに出さない。違反は所在と長さだけを示す。一覧が無い・空・件数が台帳と合わないときは失敗にする（fail-closed）
5. 試験（`tests/`・`hooks/tests/`）と誤検知ベンチの検体（`tests/bench/samples/`）をどの検査から外すかは、`distribution.py` の「検査の対象」の節の 1 か所に理由つきで書き、各検査は `code_entries`・`doc_entries`・`is_test`・`is_synthetic_target` で対象を選ぶ（検体はコードの検査から外し、テキストの検査には含める）。合成データの値の許可は LD-72 により `synthetic.py` の定数に理由つきで置く。検査ごとの対象の細部は各モジュールの冒頭の文書の文字列に書いてある。対象を変えるときは、試験の表（`test_lint_*.py` の行）と、この表の行を同じコミットで直す
6. 理由コードでない大文字の名前（環境変数・対象の側の設定の鍵・外部の識別子）を文書に足すときは、`reason_codes.py` の `NON_REASON` に区分と理由を添えて足す
7. 検査文字列の照合（`classc.check_teststrings`）は窓の数（配布物の正規化の後の文字数 × 18 の長さ。約 6,500 万）に比例して重く、約 26〜30 秒かかる（2026-11-23。Windows・Python 3.14）。速さの工夫と実測は `classc.py` の冒頭に書いてある
8. 違反が見つかったら、検査を緩めて通さない。直すのは本体（違反のファイル）で、検査の誤りのときだけ検査を直す（そのときは誤りの根拠を試験の行に足す）
9. 実物への適用を待つ検査（直しの待ち・タスク 10 の README など）は、試験のファイルの `APPLY_TO_DISTRIBUTION` を False にして実物のメソッドを定義しない（skip にしない）。有効にするときはこの定数を True にする。`traceability.py` は定数の値を見て ID の実在を決める
10. 公開の関門（`surface_lint.check_release_gate`）: 面の表（`../../safety/surface-profiles.json`）と許可名（`../../safety/window-allowlist.json`）の assumed と、参照の無い observed・decided の値を 1 件ずつ違反にする。2026-11-30 に関門で数える assumed が 0 件になったので、`../tests/test_lint_surface_gate.py` の `APPLY_TO_DISTRIBUTION` を True にした（ふだんの試験で実物に当て、assumed が 1 件でも戻れば落ちる。True を False に戻すと、0 件の間はメタ試験が落ちる）。cowork の enabled が false の間（0.1.0）は、対応の外の面の値（cowork の欄〔enabled を除く〕と、side が vm の command_tools〔mcp__workspace__bash〕）を数えない（LD-129 の (3)(6)）。観測の記録で値を直すコミットでは、`../tests/test_core_surface_profiles.py` の ObservationState の期待を同じコミットで直す。cowork の enabled を true にするコミット（0.2.0）では、cowork の欄と vm の道具も数えるので、それらの assumed を観測で直してからにする（`check_profiles` の enabled の規則も同じコミットで直す）。公開の手順で環境変数 BB_RELEASE_GATE=1 を付けて `../tests/run_all.py --pattern "test_lint_surface_gate.py"` を回しても、`APPLY_TO_DISTRIBUTION` によらず実物に当たる（LD-124・LD-128 の (6)）

## 関連フォルダ

| フォルダ | 関係 |
|---|---|
| `../tests/` | `test_lint_*.py`（1 本 = 1 検査）と `lint_support.py`（一時フォルダの fixture） |
| `../../provenance/` | 出典台帳とハッシュ一覧（`provenance.py`・`classc.py` が読む） |
| `../../severity/`・`../../fixed-text/`・`../../evidence/`・`../../knowledge/` | 理由コード・固定文・秘密と個人情報の形式・知識資産の正本（各検査が読む） |
