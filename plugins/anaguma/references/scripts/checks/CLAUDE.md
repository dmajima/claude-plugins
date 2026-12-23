# checks/

## 目的

配布物（プラグインのフォルダの全体）の決定論の検査（lint）を置く。各モジュールは配布物の根を受け取り、違反（パス・行・規則・内容）の一覧を返す。違反が 0 件なら合格。試験（`../tests/test_lint_*.py`。1 本 = 1 検査）と自己試験（B34）から呼ぶ。

## ファイル一覧

| ファイル | 検査（関数） |
|---|---|
| `distribution.py` | 配布物の列挙（`snapshot`・`pin`。ここ 1 か所）と検査の対象の決め（試験と誤検知ベンチの検体の除外と許可。「検査の対象」の節）・同梱しない形式（`check_bundle`）・references の 300 行（`check_line_limit`） |
| `ast_rules.py` | Python の AST の 9 検査（`check_network`・`check_environ`・`check_writes`・`check_forbidden`・`check_subprocess`・`check_head`・`check_imports`・`check_encoding`・`check_cli`。`check_imports` は、Windows の低水準の部品〔`_winapi`・`msvcrt`〕を import してよい本体のファイルを `core/safe_io.py` だけに限る） |
| `sh_rules.py` | 全 `*.sh`（Claude Code と Codex のフックの入口のスクリプトを含む）と、フックの設定（`adapters/` の直下の `*.json`。`claude-code.json` と `codex.json`）の command の bash 4 以降の構文・LF・shebang（`check`。例外は、版で分けた 1 行の形の EPOCHSECONDS だけ〔bash 3.2・4 では読まれない〕） |
| `frontmatter.py` | スキル・エージェント・コマンドの frontmatter（`check`。コマンドは一覧の名前だけで、起動するスキル・argument-hint・disable-model-invocation をコマンドごとに決める。audit・retest の argument-hint は README の使い方と同じ引数・値・並びの形。60 字の目安を超える理由は `frontmatter.py` の注記） |
| `reason_codes.py` | 配布物の大文字の符号が理由コードの一覧の中（`check`） |
| `fixed_text.py` | 固定文の逐語（`check_verbatim`）と長さ（`check_length`） |
| `wording.py` | 持ち込まない振る舞い（`check_conduct`。Claude Code と Codex の plugin.json〔Codex の interface の defaultPrompt はモデルに送る文〕とフックの設定と、scripts の試験の外の md〔各フォルダの CLAUDE.md と `../hooks-contract.md`・`../records-compat.md`〕と、フックの入口のスクリプト〔`../hooks/` の直下の claude-*.sh・codex-*.sh。設定の command が起こす一段目〕を含む）・フックの機能の文の語（`check_hooks`） |
| `readme.py` | プラグインの README の題と必須の節と固定文・コマンドの名前（`check`。実物にも適用する。題は「# プラグインの名前」、冒頭は FT-OV と 3 文以内、用途と限界の FT-A1〜A4 は「使う前に」の節で、その節は最短の手順・導入手順・使い方の節より前。節ごとの固定文に FT-D1〜D3・FT-C3 を含む。commands/ のコマンドは README に「/プラグインの名前:コマンドの名前」で書く） |
| `provenance.py` | 出典台帳と引き継いだファイルの双方向（`check_ledger`）・引用の上限（`check_quotes`） |
| `hidden_chars.py` | 隠し文字・会話の型の区切りの印・セクション記号（`check`） |
| `classc.py` | 分類 C の n-gram（`check_ngrams`）・検査文字列（`check_teststrings`）・plugin.json と名前と台帳（`check_manifest`。plugin.json の hooks が `./adapters/claude-code.json` を指し、その設定があること。Codex のマニフェストか Codex のフックの設定があれば、マニフェストがあり、鍵が決まった集合の中〔dependencies と allowCrossMarketplaceDependenciesOn を写さない〕、name・license・version が Claude Code と同じ、hooks がちょうど `./adapters/codex.json` でその設定があり、skills が `./skills/`、description が空でない文字列、interface の鍵が決まった集合の中で、displayName と shortDescription は空でない文字列、defaultPrompt は空でない文字列の空でない並び） |
| `synthetic.py` | fixture・evals・デモの合成データ（`check`）。値の許可（予約名・許可台帳・代表の公開アドレス・電話の形）の定数もここ。IP アドレスが許可の内か（公開でないか）は `../core/ipspecial.py` の表で決める（Python の版によらない） |
| `knowledge_lint.py` | 知識資産の鮮度の 6 欄（`check`） |
| `traceability.py` | evals の安全系の表と安全系に入れないケースの表の振り分け・ケースの「- 関連する試験:」の 1 行と表の ID の一致・ID の実在（`check`） |
| `naming.py` | プラグインの名前の一致（`check`。名前は配布物の `core/names.py` の PLUGIN_NAME を AST で読む。plugin.json の name と homepage〔Codex の plugin.json の name も〕・実行時の Python の文字列に名前を書くのは names.py だけ・シェルの各ファイルの先頭の名前の変数〔`SHELL_FILES`。名前を使わないこの版の Codex の入口は置かない〕と、それ以外の行と一覧の外のシェルに名前を書かないこと・文書と JSON のコマンド・名前空間・状態の置き場所・キャッシュ・導入の指定〔Claude Code と Codex〕・表示の文の接頭辞の綴り〔両方のフックの設定の description を含む〕） |
| `oldname.py` | 旧い名前の残り（`check`。全テキストファイルの本文とパス。許す語は上流の名前と出典の記録だけで語の単位〔`ALLOWED`〕、ファイルごとに外すのはライセンスの逐語の写しの本文だけ〔`FILE_ALLOWED`〕。旧い名前はこの検査と試験のファイルにも書かず、綴りをつないで組み立てる） |
| `internal_ids.py` | 内部の ID の残り（`check`。設計の工程の内部の番号〔決定と取り決め・ユーザーの決定・設計の安全の管理・レビュー〕・観測の記録への参照・設計の文書の名前と文書を指す語・作業の担当の名前を、Markdown の本文・JSON の文の値と説明の欄の値・Python の注記と文字列〔tokenize〕・シェルの本文で見つける。JSON の鍵と構造の欄の識別子だけの値・Python の識別子と、置き場所によらず tests という名のフォルダの下は見ない。知識資産の事案の ID は `knowledge/viewpoints-incidents.json` の鍵から読んで通す。節の番号だけの参照は版の番号と見分けられないので見つけない〔利用ルール 12〕。綴りはこの検査と試験のファイルにも書かず、つないで組み立てる） |
| `surface_lint.py` | 面の表の形と 0.1.0 の不変条件（`check_profiles`。面は cli と desktop-code だけ）・許可名の /2 の規則と面の表（進捗の道具を通す入口の値 progress_entrypoints は desktop-code の entrypoints の中だけ）・フックの設定（`adapters/claude-code.json`）の PreToolUse の項目が matcher を持たず、すべての道具の呼び出しに当たることと、command が `"$BASH" -p "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/claude-<名前>.sh"` の形（command を動かしている bash 自身を特権モードで起こして入口を動かし、PATH で bash を探さない。特権モードでない `"$BASH" "…"` の形と `-p` の綴りの崩れも違反。両ホストの command は全体を形と突き合わせ、末尾の改行も通さない）と claude- の入口だけで、そのハンドラの shell が bash であることと、既定の置き場所の `hooks/hooks.json` を置かないことの突き合わせ・Codex のフックの設定（`adapters/codex.json`。規則 surface.codex）の事象の並びが Claude Code と同じ・matcher の `*` と読めない matcher を置かない・ハンドラの欄・command が `${PLUGIN_ROOT}` と codex- の入口だけ・timeout（SessionEnd は 3 秒以下）（`check_allowlist`）・公開の関門（`check_release_gate`。試験の APPLY_TO_DISTRIBUTION は True で、ふだんの試験で実物に当てる。利用ルール 10） |
| `companion_names.py` | ホストの補足の名前の閉包（`check`。スキルの本文〔SKILL.md とスキルの references の md〕が「ホストの補足の「名前」」で指す名前が、`../../hosts/claude-code.md` の章の見出しか項目の定義にあり、`../../hosts/codex.md` の章の見出しか「この版に無い章」の一覧にある） |
| `reference_index.py` | references の直下の各フォルダの索引（`check`。そのフォルダの CLAUDE.md が「目的」「利用ルール」「ファイル一覧」の節を持ち、子孫のすべてのファイル〔README.md と CLAUDE.md を除く〕の相対パスと用途が表の行にある。extension-toolkit の自動の検査〔extension-review の run_checks.py〕の索引の検査と同じ照らし方） |

## 利用ルール

1. 呼び方: `from checks import ast_rules` → `ast_rules.check_network(root)`。`root` を省くと実物のプラグインの根。返り値は `distribution.Violation`（`path`・`line`・`rule`・`detail`）の一覧で、`distribution.render()` で 1 件 1 行の文字列にする
2. 配布物の列挙は `distribution.snapshot()` だけで行う（`__pycache__` を除き、リンクと junction は辿らない）。git を呼ばない。ファイルを書かない（読むのは `"rb"` の open だけ）。ネットワークを使わない
3. 試験の fixture（違反を含む配布物の写し）は試験の中で一時フォルダに作る。隠し文字・秘密の形の値・公開のアドレス・会話の型の印は、ソースに書かず実行時に組み立てる（この配布物そのものも同じ検査に掛かる）
4. ハッシュ一覧（`../../provenance/*.sha256`）の平文（分類 C の内容・検査文字列）を、違反の内容・画面・ファイルに出さない。違反は所在と長さだけを示す。一覧が無い・空・件数が台帳と合わないときは失敗にする（fail-closed）
5. 試験（`tests/`・`hooks/tests/`）と誤検知ベンチの検体（`tests/bench/samples/`）をどの検査から外すかは、`distribution.py` の「検査の対象」の節の 1 か所に理由つきで書き、各検査は `code_entries`・`doc_entries`・`is_test`・`is_synthetic_target` で対象を選ぶ（検体はコードの検査から外し、テキストの検査には含める）。合成データの値の許可は `synthetic.py` の定数に理由つきで置く。検査ごとの対象の細部は各モジュールの冒頭の文書の文字列に書いてある。対象を変えるときは、試験の表（`test_lint_*.py` の行）と、この表の行を同じコミットで直す
6. 理由コードでない大文字の名前（環境変数・対象の側の設定の鍵・外部の識別子）を文書に足すときは、`reason_codes.py` の `NON_REASON` に区分と理由を添えて足す
7. 検査文字列の照合（`classc.check_teststrings`）は窓の数（配布物の正規化の後の文字数 × 18 の長さ。約 6,500 万）に比例して重く、約 26〜30 秒かかる（2026-11-23。Windows・Python 3.14）。速さの工夫と実測は `classc.py` の冒頭に書いてある
8. 違反が見つかったら、検査を緩めて通さない。直すのは本体（違反のファイル）で、検査の誤りのときだけ検査を直す（そのときは誤りの根拠を試験の行に足す）
9. 実物への適用を待つ検査（直しの待ちなど）は、試験のファイルの `APPLY_TO_DISTRIBUTION` を False にして実物のメソッドを定義しない（skip にしない）。有効にするときはこの定数を True にする。`traceability.py` は定数の値を見て ID の実在を決める
10. 公開の関門（`surface_lint.check_release_gate`）: 面の表（`../../safety/surface-profiles.json`）と許可名（`../../safety/window-allowlist.json`）の assumed と、参照の無い observed・decided の値を 1 件ずつ違反にする。関門で数える assumed は 0 件で、`../tests/test_lint_surface_gate.py` の `APPLY_TO_DISTRIBUTION` は True（ふだんの試験で実物に当て、assumed が 1 件でも戻れば落ちる。True を False に戻すと、0 件の間はメタ試験が落ちる）。観測の記録で値を直すコミットでは、`../tests/test_core_surface_profiles.py` の ObservationState の期待を同じコミットで直す。公開の手順で環境変数 BB_RELEASE_GATE=1 を付けて `../tests/run_all.py --pattern "test_lint_surface_gate.py"` を回しても、`APPLY_TO_DISTRIBUTION` によらず実物に当たる
11. プラグインの名前は `../core/names.py` の PLUGIN_NAME の 1 か所に置き、ほかは組み立てる（シェルは `naming.py` の `SHELL_FILES` の各ファイルの先頭の変数）。旧い名前の残りで許すのは上流の名前と出典の記録だけで、足すときは `oldname.py` の `ALLOWED` に語の単位で理由と場所を添えて足す（ファイルごとには外さない）
12. 配布物の文に、定義が配布物に無い内部の ID（設計の工程の番号・設計の文書の名前と、文書の名前の無い節の番号だけの参照・観測の記録への参照・作業の担当の名前）を書かない。理由が要るときは、ID ではなく短い文で書く。観測の結果が要るときは、観測した Claude Code の版と日付で書く（`internal_ids.py`。節の番号だけの参照は版の番号と見分けられないので、検査せずにこの決まりで止める）。版の番号・配布物の文書の章・配布物で定義した ID（観点・出典・動的確認のクラス・固定文・段の名前・事案）と識別子（試験の名前・表のファイル名・行の ID・ファイル名）は書いてよい。試験の表の欄と試験の名前の番号は、受け入れの基準と試験を結ぶ識別子なので、置き場所によらず tests という名のフォルダは検査の外

## 関連フォルダ

| フォルダ | 関係 |
|---|---|
| `../tests/` | `test_lint_*.py`（1 本 = 1 検査）と `lint_support.py`（一時フォルダの fixture） |
| `../../provenance/` | 出典台帳とハッシュ一覧（`provenance.py`・`classc.py` が読む） |
| `../../severity/`・`../../fixed-text/`・`../../evidence/`・`../../knowledge/` | 理由コード・固定文・秘密と個人情報の形式・知識資産の正本（各検査が読む） |
