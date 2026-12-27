# session-usage の移行の記録（3.1.10 → 4.0.0）

旧構成（main の `plugins/session-usage`）から変えたことと、旧い試験の行き先。使い方は、[正本の README](../../../sources/session-usage/core/README.md) にある。

## 1. 動作の差

| 項目 | 旧構成（3.1.10） | 新構成（4.0.0） | 扱い |
|---|---|---|---|
| 配布先 | Claude Code・Codex | 加えて Copilot CLI・標準版（Skill 2 件ずつ）。集計できるのは Claude Code と Codex の記録だけなので、この 2 つの配布先では、記録のホストとセッション ID を指定して使う | 承認待ちに記載 |
| Skill とコマンド | 2・1（コマンドは Claude Code だけ） | 同じ | 差なし |
| 集計のスクリプト（`usage-report.mjs`・`local-usage.mjs`） | — | 1 バイトも違わない | 差なし |
| Claude Code 用の古い集計（`aggregate.sh`・`aggregate.py`） | README が「既存利用者用」と案内。手順からは呼ばれない。最新のセッションの自動の選択、モデルごとの呼び出し回数、所要時間と端末の時刻での表示、題名を常に出すことは、こちらだけができる | 無い | 機能の削除 |
| 作業フォルダが未除外のとき（匿名の数値を渡す場合） | 除外を確認する | 確かめて続ける | 動作の変更（ADR-108） |
| 進捗の更新 | 手順の文に従って手で行う | 共有スクリプト（`work.mjs`） | 動作の変更（ADR-108） |
| Node.js の下限 | 22 | 24 | 動作要件の変更 |
| 今のセッションの選び方、コマンドの入口、起動の書き方 | 本文に 2 ホスト分を並記 | 4 つの `host.md` と導入手順 | 文面の変更 |

## 2. 未除外の箇所

確-26（`usage-report` の手順書）: 作業 ID と進捗の共有の手順への参照に替えた。スクリプトで止めている箇所は無い。

## 3. 保存先の変化

無い。

## 4. 消したファイルと理由

| ファイル | 理由 |
|---|---|
| `skills/usage-report/scripts/aggregate/aggregate.py`・`aggregate.sh` | 今の手順のどこからも呼ばれない。同じ記録の集計は `usage-report.mjs` が行う |

## 5. 旧い試験の行き先

`tests/v100/plugins/session-usage.test.mjs`。

| 旧い試験 | 移した先 | 止めてよいか |
|---|---|---|
| `tests/wave4/usage.mjs`、`tests/validation/usage.mjs` | 全部を移した | 止めてよい |
| `tests/parity/operations.mjs` の自分の分 | モデル別の内訳、Web の検索の回数、重なった累計、題名 | 自分の分は止めてよい |
| `tests/repair/portable-scripts.sh` の自分の分 | 移していない。消した Python 版の起動だけを見ている | 自分の分は止めてよい |

## 6. 確かめていないこと

手元で確かめていないこと。試験は、CI の Ubuntu と Windows でも、固定した依存を PyPI から入れた環境（Python は 3.12）で動かしている（実機の CLI や Playwright Test の本体が要る数件を除く）。

- 実機のホストと実際のモデルでの起動、実際の記録の集計（試験は合成の記録だけ）
- クリップボードへのコピー（渡す所を差し替えて確かめた）
