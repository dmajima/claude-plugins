# credentials-manager の移行の記録（3.1.14 → 4.0.0）

旧構成（main の `plugins/credentials-manager`）から変えたことと、旧い試験の行き先。使い方は、[正本の README](../../../sources/credentials-manager/core/README.md) にある。

## 1. 動作の差

| 項目 | 旧構成（3.1.14） | 新構成（4.0.0） | 扱い |
|---|---|---|---|
| 配布先 | Claude Code・Codex | 加えて Copilot CLI・標準版（Skill 3 件ずつ。フックは無い） | 承認待ちに記載 |
| Skill・コマンド | 3・1 | 同じ。名前・説明・引数の案内も同じ（試験で固定） | 差なし |
| Codex での、道具を使う直前の知らせ | 出力に `continue` と `suppressOutput` があり、モデルに届いていなかった | 付けない。模擬のモデルに届くことを、Linux の Codex で確かめた | 不具合の修正（頼まれたもの） |
| 検出に要るもの | Bash 4 以上と jq | Node.js 24 以上（標準機能だけ）。起動は、Bash か、Windows の Codex では PowerShell | 動作要件の変更 |
| 前提が足りないときの、開始時の知らせ | jq か Bash 4 が無いと、「検出フックが動作しない」（Codex は「手動確認する」）とモデルに知らせた | Node.js が無いと、検出フックが動いていないことと直し方を、利用者の画面に出す（モデルには知らせない）。Node.js の入った場所が、開いたフォルダの中にあるときも同じ。利用者のホームそのものを開いたときは、ホームに入れた Node.js を使う。2 つの README の制限と `detection.md` に書いた | 動作の変更 |
| Node.js が古いとき | （無い） | 開始時は、動いていないことと直し方を利用者の画面に出し、道具の前の検出は「未検査（NODE_TOO_OLD）」をモデルに知らせる。入力の検出は、標準エラー出力だけ | 動作の変更 |
| 調べられなかったとき（読めない入力、形の違う入力、部品の欠け、時間切れ） | 何も知らせずに通す | 道具の前の検出は「未検査（理由コード）」を知らせて通す。開始時と入力の検出は、標準エラー出力だけ（開始時のファイルの不足だけは、直し方を添えて、利用者の画面にも出す） | 動作の変更 |
| 部品の欠けの、開始時の知らせ | Claude Code だけ | 両ホスト。検出の処理を読み込めるかを見る | 動作の変更 |
| 知らせの標識 | `[credentials-manager]` | `[credentials-manager:<機能 ID>]`。続く文は同じ | 文面の変更 |
| Claude Code での出力の欄 | `suppressOutput: true` があった | 無い。記録の画面で標準出力を隠す指定なので、知らせの JSON が見えることがある（値やパスは入らない。実際の表示は確かめていない） | 動作の変更（表示だけ） |
| 1 回の起動の時間（Windows。中央値の参考値） | Claude Code 0.21 秒、Codex 0.43 秒 | Claude Code 0.28 秒、Codex 0.99 秒 | 動作の変更 |
| 規則のひな形の配置 | 開始時のフックと同じスクリプトを、`--apply user\|project` で動かす。手動だと `CLAUDE_PLUGIN_ROOT` が無く、何も言わずに何もしなかった | 別のスクリプト `scripts/rules/install-rule-template.mjs`。結果を文で出し、終了コードは 0・1・2。`--project <ルート>` でも指定できる。`--project` は、既にあるフォルダだけを受け、相対で書いてもよい。変数で渡された相対と `..`、リンクを通る場所には置かない。置く先と、既にあれば変えないことは同じ | 動作の変更（手動で使えるようにした） |
| 規則のひな形の中身 | 「Bash 4 以上と jq が必要」、`adapters/claude-commands/manage.md` | 「Node.js 24 以上が必要」、`commands/manage.md`。ほかは同じ | 文面の変更 |
| Python・Node.js・Git | Python 3.10、Node.js 22、Git は版の指定なし | Python 3.11、Node.js 24、Git 2.26 | 動作要件の変更 |
| Python の依存 | `keyring==25.7.0` だけを指定（下の依存は固定しない） | 同じ keyring と、それが要る 14 件を、版と SHA-256 で固定 | 動作の変更 |
| 環境の準備と整理 | プラグインの写し。未除外で止まる。表示は英語 | 共有の `scripts/_shared/venv/`。未除外は知らせて続ける。表示は日本語。作業 ID を採れない場所（Git の外、コミットの無いリポジトリ、ブランチの上にいない状態）でも止めない。リポジトリの中なら `.agent/.local/work/` の下の、作業 ID と違う名前のフォルダに、Git の外なら、利用者が指定したフォルダに `--outside-git` を付けて作る（利用者の決定） | 動作の変更（停-11） |
| 作業 ID・`progress.md` | 手順の文に従って、モデルが行う | 共有スクリプト `work.mjs` の手順を参照する | 動作の変更（ADR-108） |
| 検出の範囲の説明 | README の中 | `references/detection.md` に移した。Copilot CLI・標準版では、自分で確かめるときの目安にする | 文面の変更 |
| README | 2 ホストの説明を 1 つに書く | 配布先ごとの導入手順と制限に分けた | 文面の変更 |
| Copilot CLI 版・標準版の説明文 | （無い） | 「認証情報の有無の照会と、本人による保管・更新の手順」。動かない注意喚起を書かない | 新しい配布先の文面 |
| カタログのキーワード | Claude Code のカタログだけに `explicit-confirmation`。manifest は `manual-approval` | manifest の `manual-approval` だけ。取り込みでは、カタログだけの語は変換されていない | 切替のときに、カタログの値が替わる |

### 機能ごとの表

| 機能 ID | 種類 | イベントと matcher | 秒数（自分で終える上限） | 宛先 | 失敗したとき | 要るランタイム |
|---|---|---|---|---|---|---|
| `start-notice` | `context` | `SessionStart`。matcher なし | 10（Claude Code 7、Codex 5） | モデル | 何も足さず 0 で通す。理由コードを標準エラー出力に残す。フックを起こせないとき（Node.js が無い・古い、ファイルの不足）だけ、そのことと直し方を、利用者の画面に出す | Node.js 24。起動に Bash か PowerShell |
| `prompt-check` | `context` | `UserPromptSubmit`。matcher なし | 10（Claude Code 7、Codex 5） | モデル | 同上 | 同上 |
| `tool-check` | `advice` | `PreToolUse`。Claude Code は `WebFetch\|WebSearch\|Bash\|PowerShell\|Read\|Write\|Edit\|MultiEdit\|NotebookEdit\|Grep\|Glob\|mcp__.*`、Codex は `Bash\|apply_patch\|mcp__.*\|WebFetch\|WebSearch` | 10（Claude Code 7、Codex 5） | モデル | 「未検査（理由コード）」をモデルに知らせて、0 で通す | 同上 |

イベント・matcher・秒数は、移行前の基準（`static.json`）と同じ。Codex の上限を短くしたのは、Windows では起動だけで数秒かかることがあるため（11 節の 8）。どれも `onFailure: continue`。Claude Code と Codex で必須、Copilot CLI と標準版は未対応（理由は `targets.json`）。

### 文面と判定の違い（基準と比べて）

| 違い | 内容 |
|---|---|
| 文面 | 標識に機能 ID が付く。`continue`・`suppressOutput` が無い。基準の全場面で、ほかの文字は同じ |
| 英字の範囲 | 旧は端末のロケールに左右された（`ja_JP`・`en_US` では、`[A-Z]` が小文字に、`[A-Za-z0-9]` が `é` にも合う）。新はいつも ASCII だけ。Linux の `C.UTF-8` での旧の動きと同じ。日本語ロケールの Windows では、旧が拾っていた形の一部を知らせなくなる |
| Windows の `apply_patch` の、CRLF の差分 | 旧は、Windows の jq が改行を足すため、編集するファイルの行を見落とした。新は見つける。Linux での旧の動きと同じ |
| 4 MB の上限 | 旧は入力の全体、新は道具の入力か利用者の入力を JSON にした長さで数える。差は数百文字 |
| 32 MiB を超える入力 | 共有の入口が受け付けない。道具を使う直前の検出は「未検査」を知らせる。**利用者の入力の検出は、何も知らせない**（旧は「4 MB を超え、全体を照合できない」と知らせた）。`detection.md` の 6 節に書いた |
| 知らせなくなったもの（実害は無い） | `[[.v.]]`・`[[=v=]]` を使う検索パターン（`.en[[.v.]]` など）、`file_path` が `false` で `notebook_path` がある入力、文字列でない `prompt` |
| 知らせるようになったもの | U+00A0・U+2007・U+202F・U+FEFF を空白とみなす形。256 KB を超える本文では、全角などの Unicode の空白も |
| 複数の行の検索パターン | 旧に上限は無かった。合計で 64 KB を超えたら「候補が多い」と知らせる。1 秒以内に終えるため |
| 256 KB を超える本文 | `Bearer` の後に空白が 5,000 個続く場面で、知らせる語句だけが「認証情報パターン」から「Bearer トークン」に変わる |

上の表のうち、「32 MiB を超える入力」「知らせなくなったもの」「知らせるようになったもの」の 3 行は、下の比較では見つけられず、レビューで見つかった。旧い実装をもう一度動かして、自分でも確かめた。ほかに分かっている違いは無い。

比べ方は次のとおり。どれも、旧い Bash の実装を実際に動かした結果と比べた。

| 比べたもの | 件数 | 結果 |
|---|---|---|
| 同梱の回帰試験から取り出した場面 | 597 | 596 件が同じ。1 件は上の「256 KB を超える本文」 |
| 乱数で作った入力（Debian、`C.UTF-8`） | 44,000 | 全て同じ |
| 境目の総当たり（使える文字、前後の文字、名前の一覧、上限ちょうどの長さ） | 5,928 | 全て同じ。途中で 1 件の違い（パスに挟んだ NUL の扱い）が見つかり、新しい側を直した |
| 乱数で作った入力（Windows の Git Bash、`ja_JP.UTF-8`） | 3,000 | 2,990 件が同じ。10 件は、上の「CRLF の差分」9 件と「英字の範囲」1 件 |

### 残した別言語と理由

- Python（`scripts/local_vault.py`）: OS の保管先を keyring で扱う。利用者が自分の端末で動かすもので、フックではない。中身は変えていない。
- フックの処理に、Bash と jq は残っていない。`.sh` は、共有の起動部品と、共有の環境の準備だけ。

## 2. 未除外の箇所

| 番号 | 直し方 |
|---|---|
| 停-11（環境の準備と整理） | プラグインの写し 3 本を消し、共有の `scripts/_shared/venv/` を使う。未除外は知らせて続ける。環境に秘密値は入らないことを `references/local-vault.md` に書いた |
| 停-12〜20（既存の JSON の保管先） | **止めるまま。** `operations.md`・`claude-store.md`・`security.md` の止める条件の行は、移行前と同じ。残りの 4 文書（README 2 つ、完了前の点検、規則のひな形）にも同じ決まりがある。文が消えると落ちる試験を足した |

## 3. 保存先の変化

無い。既存の JSON の 2 か所、規則のひな形を置く 2 か所、OS の保管先の項目名（`dmajima.credentials.v1.<ホスト>.<別名>`）は同じ。設定ディレクトリの求め方（`CLAUDE_CONFIG_DIR` → `USERPROFILE` → `HOME`。H-1）も変えていない。

## 4. 消したファイルと理由

| ファイル（旧構成の `references/` から見た場所） | 理由 |
|---|---|
| `scripts/hooks/` の `preempt_credentials_check.sh`・`detect_credentials_in_prompt.sh`・`codex_start.sh`・`lib/` の 2 本 | `scripts/hooks/*.mjs` に移した |
| `scripts/hooks/install_rule_template.sh` | 開始時の注意（`start-notice.mjs`）と、手動の配置（`scripts/rules/install-rule-template.mjs`）に分けた |
| `scripts/hooks/tests/test_hooks.sh`（1,122 行） | 全ての場面を `tests/v100/plugins/credentials-manager/` へ移した |
| `scripts/setup/` の `check-workspace.mjs`・`setup_venv.sh`・`teardown_venv.sh` | 共有の `scripts/_shared/venv/` に替えた |
| `scripts/requirements-vault.txt` | `scripts/setup/requirements.txt` に、固定した依存としてまとめた |
| 評価例 8 件（case-14・15・16・25・42・50・51・52 の旧い名前） | 同じ番号で、新しい動き（配置のスクリプト、部品の欠け、Node.js が無いとき）の例に作り直した。ほかに 6 件を足した |

## 5. 旧い試験の行き先

止めてよい旧い試験: `tests/wave4/credentials.mjs`、`tests/validation/services-hooks.mjs`、`tests/extra/vault.py`、B1（`tests/repair/setup.mjs`）・B7（`tests/parity/hooks.mjs`）・B14（`tests/business/paired/hook-privacy.mjs`）の credentials-manager の分。移さなかったものは無い。

## 6. 確かめていないこと

手元で確かめていないこと。試験は、CI の Ubuntu と Windows でも、固定した依存を PyPI から入れた環境（Python は 3.12）で動かしている（実機の CLI や Playwright Test の本体が要る数件を除く）。

- デスクトップアプリと、実際のモデルでの到達。確かめたのは、Windows と Linux の CLI（隔離した設定）と、模擬のモデルだけ。
- OS の保管先の実際の操作（登録・更新・削除・確認）。決まりにより、偽の保管先だけで試した。Secret Service も同じ。
- 依存を PyPI から取得して入れること。固定した一覧の形だけを確かめた。
- Copilot CLI・標準版への導入。
- 動作要件の下限ちょうどの版（Node.js 24.0、Git 2.26、Bash 4.0、Python 3.11）。
- README の頼み方から、規則のひな形を置く手順まで進むこと（11 節の 4）。実際のモデルが要る。
- Windows の Codex で、レビューの測定ほど混んだときに「未検査」が届くこと（11 節の 8）。
- 起動の時間は、ほかの試験が並行して動いている端末での 15 回の測定。
