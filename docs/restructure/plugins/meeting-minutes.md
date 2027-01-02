# meeting-minutes の移行の記録（2.0.27 → 3.0.0）

旧構成（main の `plugins/meeting-minutes`）から変えたことと、旧い試験の行き先。使い方は、[正本の README](../../../sources/meeting-minutes/core/README.md) にある。

## 1. 動作の差

| 項目 | 2.0.27（旧構成） | 3.0.0（新構成） | 扱い |
|---|---|---|---|
| 配布先 | Claude Code・Codex | 加えて Copilot CLI・標準版（Skill 6 件ずつ） | 承認待ちに記載 |
| Skill とコマンド | Skill 6、コマンド 2（Claude Code だけ） | 同じ | 差なし |
| `.agent/.local/` が未除外 | 止まる | 利用者に確かめて続ける。会議の文字起こしと議事録が入ることを、確認の文に添える | 動作の変更 |
| 追跡済みのファイル、経路のリンク | 止まる | 止まる。綴りの違う名前（`.AGENT/.Local/…`）と短い名前（`AGENT~1/…`）で追跡したものも、作業 ID の共有スクリプトと同じく数える | 安全のための変更 |
| `local_minutes.py` の結果 | `preview`・`task`・`outputs` | 加えて `ignored`（`true`・`false`、Git の外は `null`） | 動作の変更 |
| 除外されているとみなす範囲（`local_minutes.py`） | 利用者とシステムの Git の設定は数えない。`/.agent/.local/*` の書き方は未除外 | 利用者の全体の設定も、`/.agent/.local/*` も、除外とみなす。作業フォルダと、その工程で読み書きするファイルを全て尋ね、1 つでも除外されていなければ `false` | 動作の変更 |
| 作業 ID の採番・再開・進捗の更新 | 手順書の文章に従って手で行う。日付は端末の時刻 | 共有スクリプト（`work.mjs`）。日付はプロジェクトの指定か、日本時間 | 動作の変更 |
| 作業 ID を採れない場所（Git の外、コミットの無いリポジトリ、ブランチの上にいない状態） | 作業 ID と `progress.md` を手で作る。Git の外では、基準の欄を「非 Git」にする | 採番と進捗の記録をせずに続ける。引き継ぎと再開ができないことを始めに伝える。リポジトリの中では、尋ねずに `.agent/.local/work/no-id-<8 桁>/` を作って置く。Git の外では、利用者が指定した、Git の管理下にないフォルダに置き、指定が無ければ尋ねる。尋ねられなければ、議事録を会話で返す | 動作の変更（利用者の決定） |
| Node.js を使えない環境 | 環境を準備できず、止まる（22 以上が要る） | 記録をせずに続ける。リポジトリの中のフォルダは、手で作る。整形と Markdown の出力は、端末の Python 3.11 以上で行う。Word の出力と、ailead からの取得は行えない | 動作の変更（利用者の決定） |
| 作業 ID を採れない場所での、ローカルの Markdown | `local_minutes.py` が動いた（作業フォルダと `progress.md` があれば） | 整形・構造化・突合・出力を個別の処理で行う。出力の直前の版の照合は、スクリプトでなく担当が行う。`local_minutes.py` の経路は消していない | 動作の変更 |
| 出力先に `minutes.md` か `minutes.docx` が既にあるとき | Git の外の、ローカルの Markdown は `local_minutes.py render` が止まる。Word と、外部取得の Markdown は、スクリプトが上書きする（手順にあるのは「無断で上書きしない」という全体の決まりだけ） | Git の中の、ローカルの Markdown はスクリプトが止まる。ほかは、出力の直前に手順で確かめて止まる。出力のスクリプト（`generate_md.py`・`generate_docx.py`）は、確かめずに上書きする | 動作の変更 |
| `.git` があるのに読めないとき（壊れている、所有者が違う） | `local_minutes.py` が止まる | 作業 ID を採れない場所と同じに続ける。リポジトリの中のフォルダも作れないので、一時フォルダに作り、全文を会話でも返す。返された `message` と、直せば採番できることを伝える（共有の `guide.md` の 5・6 節） | 動作の変更（利用者の決定） |
| Python の環境の準備 | プラグインの中の写し。最低版 3.9 | 共有スクリプト。最低版 3.11。印と置き場は同じ | 動作要件の変更 |
| 依存 | `requests>=2.31.0`・`python-docx>=1.1.0` | `python-docx` 1.2.0 と、それが要る 2 つを、版と SHA-256 で固定。`requests` は、どのスクリプトも使っていないので外した | 動作の変更 |
| ローカルの Markdown だけのときの環境 | 追加の依存を入れない（作り方の指示は無い） | 依存を入れないことは同じ。共有スクリプトに `--no-packages` を付けて作り、取得先へ接続しない。続けて Word を作るときは、`--install-existing` で依存を足す | 手順の明記 |
| 独立査読が必要なことの記録 | `progress.md` に `- 独立査読　必須` の行を手で足す | 同じ行を足したうえで、`update` の `--decision "独立査読　必須"` でも残す。`local_minutes.py` は、どちらの書き方も必須と読む。2.0.27 は、単独の行だけを読む | 記録を足した |
| 第三者の資料の表記 | 無い | 同梱の Word のひな形（python-docx の既定のひな形から作ったもの）について、`THIRD_PARTY_NOTICES.md` と `licenses/MIT-python-docx.txt` を足し、README に 1 行書いた。manifest の `license` は MIT のまま | 追加 |
| Node.js・Git・Bash の下限 | 22 以上・指定なし・指定なし | 24 以上・2.26 以上・4 以上。無いときに続けられる範囲は、README にある | 動作要件の変更 |
| 開いたリポジトリに置かれた `git` | `local_minutes.py` が動かし得る（Windows では作業ディレクトリから先に探される。PATH に「.」があれば、どの OS でも） | 動かさない | 安全のための変更（`scripts-policy.md` 8 節） |
| 受け取ったリポジトリの設定が決める取得先（`core.sshCommand` など） | 足りないものがあると、`local_minutes.py` が起こし得る | 起こさない。足りないものがあって一覧を読み切れなければ、止まる | 安全のための変更 |
| Word の起動（Windows） | PATH で `System32` の `timeout.exe` が Git の `timeout` より先にあると、失敗する | GNU の `timeout` だけを使う。無ければ、時間切れを付けずに起こす | 不具合の修正 |
| ホストで違うこと（呼び方、入口、質問、独立した担当、シェル） | 本文に短く書く | 4 つの `host.md` に分ける | 文面の変更 |
| 例に使う会社名・個人名・例文 | 実在し得る名前と、実際の会議に見える例文 | 架空の名前（資料 4、評価例 2）と、架空の図書館の会議（`minutes-schema.md`）。録音の bot の例も、実在の製品名から架空の名前に替えた | 文面の変更 |
| README | ホスト別の節が本文にある。ffmpeg を任意の道具に挙げる | 3 節の順に整えた。ffmpeg は、どの Skill も使わないので外した | 文面の変更 |

## 2. 未除外の箇所

| 番号 | 直し方 |
|---|---|
| 停-30（`check-workspace.mjs`） | 写しを消し、共有の `scripts/_shared/venv/` を使う。未除外は `ignored: false` の知らせになる |
| 停-31（`local_minutes.py`） | 止めずに `ignored` で返す。尋ねるのは、作業フォルダと、その工程で読み書きするファイルの全て。追跡済み・リンク・確かめられない場合は止まる。書く直前にも確かめ直す |
| 停-32（`references/work.md`） | 「入力と進捗」の 3 に、確かめて続けること、伝える内容（会議の文字起こしと議事録、外部取得では共有キーを含む URL）、追跡済みなら止まることを書いた |
| 確-19（`references/local-minutes.md`） | 上と同じ扱いに直した。答えの記録があれば尋ね直さない |
| 参照だけの 9 か所 | 「Git 境界を確認する」を、作業フォルダの確認と、作業 ID の手順への参照に替えた |

## 3. 保存先の変化

作業 ID を採れる場所では無い。採れない場所では、リポジトリの中なら `.agent/.local/work/<ID>/` でなく `.agent/.local/work/no-id-<8 桁>/` に書く（利用者の決定）。Git の外では、利用者が指定したフォルダに書くか、会話で返す（利用者の決定）。

## 4. 消したファイルと理由

| ファイル | 理由 |
|---|---|
| `scripts/setup/check-workspace.mjs`・`setup_venv.sh`・`teardown_venv.sh` | 7 プラグイン共通の写し。共有の `scripts/_shared/venv/` に替えた |

手順が呼ばない古いスクリプトは無かった。

## 5. 旧い試験の行き先

移したもの:

| 旧い試験 | 内容 | 期待を変えた所 |
|---|---|---|
| `tests/wave3/minutes.mjs` | 整形と出力、版の照合、独立査読の結果、範囲の外、リンク、追跡済み（整形と出力の両方）、上書きしないこと、単独の変換からの再開 | 未除外は止まらず `ignored` で返る |
| `tests/validation/services_subtitles.py` | 空の入力、数字だけの発言 | なし |
| `tests/parity/documents.mjs` の Word の部分 | Word の生成 | なし |
| `tests/repair/setup.mjs` の自分の分 | 印の無い環境とほかの担当の環境を使わず消さないこと、環境の撤去 | 知らせの文面 |
| `tests/business/documents-cases.py` の議事録の分 | 入力の 9 形式、Markdown と Word の中身、年末会議の独立査読 | なし |
| `tests/business/live/render_edges.py` | 不明な時刻・場所・次回予定の表示、出席者の並び | なし |

移さなかったもの:

| 試験 | 理由 |
|---|---|
| `tests/business/live/` の `compose.mjs`・`review.mjs`・`exchange.mjs`・`year.mjs`・`boundary.mjs`・`measure.mjs`・`outputs.mjs` | 実際のモデルを使う手動の試験。認証と費用が要る |
| `tests/wave3/hosts.mjs` | ホストへの導入の試験。V100-03・09 が受け持つ |
| `tests/repair/setup.mjs` の引数の誤りと、無い依存の一覧 | 共有スクリプトの試験（`tests/v100/setup/`）にある |

旧い試験のうち止めてよいもの: `tests/wave3/minutes.mjs`、`tests/validation/services_subtitles.py`、`tests/business/live/render_edges.py`。`tests/repair/setup.mjs`・`tests/parity/documents.mjs`・`tests/business/` は、議事録の分だけ。

## 6. 確かめていないこと

手元で確かめていないこと。試験は、CI の Ubuntu と Windows でも、固定した依存を PyPI から入れた環境（Python は 3.12）で動かしている（実機の CLI や Playwright Test の本体が要る数件を除く）。

- Linux での Word の出力（手元の Linux に python-docx が無い）
- PyPI から依存を入れるところ（外部に接続していない）。固定した版と同じ版が入った環境では、Word の試験に合格している
- Python 3.11〜3.13。試したのは 3.14.4 だけ
- 4 つのホストでの読み込みと、実際のモデルでの起動から成果物まで。実際のモデルで試したのは、会話で返すときの査読の 1 回だけ
- `connector` の `ailead` からの実際の受け取り。作業 ID を採れない場所での頼み方は、connector の `subagent-protocol.md` 5.4 節と、文書どうしで突き合わせただけ
- Windows の PowerShell から、時間切れを付けた `Start-Job` で Python を起こす経路
