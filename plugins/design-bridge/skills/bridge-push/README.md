# bridge-push

指定した設計書とモックを一つの版として保存します。外部サービスを使う場合は接続先と操作を個別に指定してください。

## このドキュメントについて

これは人間向けのリファレンスです。Claude Code と Codex は実行時にこの README を参照せず、[スキル定義](SKILL.md) と参照資料に従います。

## 共通の利用方法

Claude Code では `/design-bridge:bridge-push`、Codex では `$design-bridge:bridge-push` に同じ Git 作業ツリーと作業 ID を指定します。「S001_login の第 2 版を保存」と依頼すると、新規保存をプレビューし、依頼された版を保存・検証します。[ローカル操作](../../references/local-design.md) には Node.js 22 以上と Git が必要です。ログインや外部送信は行いません。

## 外部連携を指定した場合の例

外部連携を明示したときだけ、[接続先と操作権限](../../references/connection.md)を確認します。Claude Code では利用可能な DesignSync、Codex では接続済みの MCP、アプリ、または許可されたブラウザを使います。認証は本人が連携先で行います。接続先の機能や権限が足りない場合は未実施として停止します。旧設定 `.claude/design-bridge.json` だけを使う既存案件では、旧設定と未反映記録を維持します。新しい共通設定を作成する前に別途移行を検討します。

## なぜこのスキルがあるか

design-bridge の設計上の前提と、それが bridge-push の形に落ちる理由は次のとおりです。

| 前提 | 帰結 |
|-----|------|
| 正本は常にローカル。claude.ai/design は表示・承認用の鏡として扱う | 反映は「ローカル → Claude Design」の一方向が既定になる |
| `DesignSync` にリモート変更の通知機構（watch）が無い | 双方向の自動同期は原理的に成立しない。送信と取得は操作ごとに対象と許可を確認する |
| 未反映の変更が残っていると Stop フックが応答の終了をブロックする | bridge-push は、そのブロックを解除する唯一の正規手段 |
| `DesignSync` の `write_files` は `localPath` 指定でローカルファイルを直接アップロードする | モック HTML の内容がコンテキストを消費しない。画面数が多くても会話が圧迫されない |

「設計書を直したが Claude Design に反映し忘れた」状態を運用ルールではなくフック機構で防ぐのが design-bridge の中心的な仕組みであり、bridge-push はその出口にあたります。

## 責務（要約）

- 対象モック HTML のスクリーンショットを再生成する
- Markdown 設計書の「画面イメージ」セクション（画像 + モックへのリンク）を最新化する
- push 対象をバンドルディレクトリへ集約し、`DesignSync` で design-system プロジェクトへ送る
- push マニフェスト（`last-push.json`）を更新し、ドリフト判定の基準点を残す
- push に成功した対象に限って、未反映記録を `clear_pending.sh` で解除する（対象外のエントリは残す）

モック HTML の新規生成（`bridge-mock`）、導入・設定生成（`bridge-init`）、Claude Design 側を正とする取り込み（`bridge-pull`）、読み取りのみの状態確認（`bridge-status`）は責務外です。

## 導入手順

[プラグインの導入方法](../../README.md) で利用するホストの手順を確認してください。

### 前提

- Claude Code または Codex がインストール済み
- `design-bridge` プラグインがインストール済み
- 対象リポジトリに `.agent/design-bridge.json` が存在すること（無ければ `bridge-init` を先に実行）
- 外部連携を選んだ場合のみ、本人が連携先の design-system で対象操作を認可済みであること
- スクリーンショット用 venv が構築済みであること（未構築の場合は `bridge-init` の手順 6 を案内されます）

### 起動方法

外部の対象と操作を明示します。曖昧な場合は接続前に確認します。

- 「Claude Design に反映して」
- 「モックを Claude Design に送信して」

Claude Code では `/design-push [画面ID] [--all]` も使えます。Stop フックで未反映を通知された場合、送信と検証に成功した対象だけを未反映リストから外します。

## 利用方法（最小例）

ユーザ:
> ログイン画面のモックを直したので Claude Design に反映して

Claude（要約）:
> `pending.tsv` の対象を確認し、`S001_login` のスクリーンショットを再生成。設計書の画面イメージセクションを更新したうえで push 計画（更新 1 件・追加 0 件・削除 0 件）を提示。承認後に `DesignSync` で送信し、`last-push.json` を更新。`clear_pending.sh --expected <送信前のハッシュ> --path` で当該 2 件だけ記録を解除し、反映結果と残存件数を報告。

## 引数と対象範囲

| 引数 | 対象 | モード |
|-----|------|-------|
| なし | `.agent/.local/plugins/design-bridge/pending.tsv` の全件 | 対話 |
| 画面 ID | その画面の設計書・モックのみ | 非対話 |
| `--all` | `mocksDir` 配下の全モック | 非対話 |
| `--non-interactive` | 対象は上記の規則に従う | 非対話 |

引数なしで `pending.tsv` も空の場合は、「反映すべき変更はありません」と報告して正常終了します（空振りの push を行いません）。

**非対話モードでも push 計画の提示は省略されません。** リモートを上書きする操作のためです。

## 処理の流れ

| 手順 | 内容 |
|-----|------|
| 1 | 導入確認（`.agent/design-bridge.json`）と対象決定 |
| 2 | スクリーンショットの再生成（`capture.py`） |
| 3 | Markdown の画面イメージセクション更新 |
| 4 | バンドル（`foundations/` `screens/`）の作成と `@dsCard` マーカー付与 |
| 5 | `DesignSync` による push（`get_project` → `list_files` → 計画提示 → `finalize_plan` → `write_files`） |
| 6 | push マニフェスト（`last-push.json`）の更新 |
| 7 | `clear_pending.sh` による未反映記録の解除（push に成功した対象のみ） |
| 8 | 反映結果と残存件数の報告 |

手順 5 の呼び出し順序は `DesignSync` の仕様で固定されています。`finalize_plan` を経ずに `write_files` を呼ぶと拒否されます。

## 安全性の要点

| 要点 | 理由 |
|-----|------|
| push が成功しなかった場合、未反映記録を解除しない | 中途半端な解除は「反映済みのつもりで未反映」という最悪の状態を生む。未反映のまま Stop フックに再度ブロックさせる |
| 対象が一部のときは該当分だけ解除する | 画面 ID 指定の push で他画面の記録まで消えると、その画面の未反映が検知対象から外れる。解除は `clear_pending.sh --expected <送信前のハッシュ> --path` で明示的に行う |
| 認可エラー時は中断し、本人に連携先での再認証を案内する | 認可なしでは送信できず、記録だけ消えると未反映が見えなくなる |
| 削除対象がある場合は必ずユーザーに確認する | ローカルで意図的に消したのか、Claude Design 側で誰かが追加したのかを区別できない |
| `localDir` の外にあるファイルを `localPath` に指定しない | `DesignSync` の仕様上、バンドルディレクトリ配下しか送れない |
| 設計書の画面イメージセクション以外を書き換えない | 設計書本文の正本性を壊さない |
| リモート先行の疑いがあれば `bridge-pull` での確認を提案する | push は常にローカル内容での上書きになるため |

## トリガー例

- 「Claude Design に反映して」
- 「デザインを同期して」
- 「push して」
- 「設計書を更新したので反映もお願い」
- Stop フックが未反映を理由にブロックしたとき

## 関連スキル

| スキル | 関係 |
|-------|------|
| `bridge-init` | 前段。`.agent/design-bridge.json` の生成とスクショ用 venv の構築を行う |
| `bridge-mock` | 前段。設計書からモック HTML を生成する。生成後は bridge-push で反映する |
| `bridge-pull` | 逆方向。Claude Design 側を正としてローカルを更新する（明示指示時のみ） |
| `bridge-status` | 事前確認。反映せずに未反映一覧とドリフト状況だけを表示する |

## 主要参照ファイル

| ファイル | 内容 |
|---------|------|
| [`SKILL.md`](SKILL.md) | スキル定義・トリガー条件・実行フロー |
| [`references/procedures.md`](references/procedures.md) | 各手順の具体的な実行方法、`DesignSync` の呼び出し順序、失敗時の扱い |
| [capture.py](references/scripts/screenshot/capture.py) | スクリーンショット生成スクリプト |
| [`../bridge-init/references/config-schema.md`](../bridge-init/references/config-schema.md) | `design-bridge.json` のスキーマと状態ファイルの一覧 |
| [`evals/`](evals/) | 動作分岐の期待挙動 |

## ファイル構成

[評価一覧](evals/README.md) に入力例と期待結果をまとめています。

```text
skills/bridge-push/
├── SKILL.md                              # スキル定義
├── README.md                             # 人間向けリファレンス（本ファイル）
├── references/
│   ├── procedures.md                     # 実行手順の詳細
│   └── scripts/screenshot/capture.py     # スクリーンショット生成
└── evals/                                # 動作例と期待結果
```
