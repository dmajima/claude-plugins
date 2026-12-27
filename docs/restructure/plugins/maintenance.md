# maintenance の移行の記録（1.2.15 → 2.0.0）

旧構成（main の `plugins/maintenance`）から変えたことと、旧い試験の行き先。使い方は、[正本の README](../../../sources/maintenance/core/README.md) にある。

## 1. 動作の差

| 項目 | 1.2.15（旧構成） | 2.0.0（新構成） | 扱い |
|---|---|---|---|
| 配布先 | Claude Code・Codex（Skill 3 件ずつ） | 加えて Copilot CLI・標準版。この 2 つは `cleanup-workspace` と `sync-settings` の 2 件ずつ | 承認待ちに記載 |
| Claude Code 版と Codex 版の Skill とコマンド | Skill 3、コマンド 8（Claude Code だけ） | 同じ。実機に導入したときの一覧も、移行前の基準と一致 | 差なし |
| 整理の候補（`cleanup-preview.mjs`） | 最後の状態が「完了」で、古いものだけを候補にする | 同じ。状態の読み方は、進捗を書く共有スクリプトと同じ部品に替えた。無作為に作った 30 万通りの本文で、旧と同じ判定 | 差なし |
| 整理の閾値（`cleanup-config.mjs`）で、`.agent/.local/` が未除外 | 表示も変更も止まる | 続ける。結果に `ignored`（置くフォルダと、閾値のファイルの両方が除外されているか）が付く。変更のときは、`.gitignore` に足すかを尋ね、答えを `--gitignore add` か `skip` で渡す。足す行は `gitignoreAppend` に出る | 動作の変更 |
| 同じく、止まったときの知らせ | どの失敗も同じ英文 | 追跡済み・リンク・入れ子のリポジトリ・ルートでない場所は、理由コードの付いた日本語の文。値の誤りなどは英文のまま | 動作の変更 |
| 同じく、途中に入れ子の Git リポジトリがある | 見ない | 止まる（作業 ID の手順と同じ条件） | 動作の変更 |
| Codex の `update`（案件だけの更新） | スクリプトが見るのは、設定フォルダの場所とリンクだけ。除外と追跡済みは、手順の文章で確かめる | 未除外・追跡済み・リンク・入れ子のリポジトリ・Git の外のどれでも、CLI を起こす前に、スクリプトが理由コードを出して止まる | 動作の変更（止まる条件が増える） |
| Codex の `update-all`（全体の更新）で、`CODEX_HOME` が Git の案件の `.agent/.local/` の中を指している | 何も確かめない | `update` と同じ条件で止まる。通常の設定フォルダと、Git の外では変わらない | 動作の変更（止まる条件が増える） |
| 新旧の配布の形のプラグインの更新 | 置き場と manifest の形を見ていない | 同じ。カタログの参照先が `./plugins/<名前>` から `./distributions/<対象>/<名前>` に変わっても、同じ操作で新しい版になる（5 章の実機の試験） | 差なし |
| 開いたプロジェクトに置かれた `git.exe`・`codex.exe`（Windows） | 動かし得る | 動かさない | 安全のための変更（`scripts-policy.md` 8 節） |
| `GIT_` で始まる環境変数、案件の設定が決める取得先 | 影響を受ける | 外す。信頼するリポジトリの指定（`safe.directory`）だけは残す。Git への問い合わせで通信しない | 安全のための変更 |
| 設定の同期から、名前で外すもの | `.npmrc`・`.netrc`・`.pgpass`・`.dockercfg`、`.ssh`・`.gnupg`・`.aws`・`.docker`・`.kube`、`*.p12`・`*.jks`・`*.keystore`・`*.crt`・`*.cer`・`*.der`・`*.asc`・`*.gpg`、`id_dsa`・`id_ecdsa`・`id_xmss` と公開鍵・写し、クラウドの鍵の JSON は、外れずに転記の対象になる | 外す。差分にも出ず、`--prune` でも消さない | 不具合の修正（手順書は「秘密ファイルを同期しない」。旧スクリプトの一覧にはあった名前） |
| 設定の適用と閾値の変更が、残ったロックで止まったとき | どの失敗とも同じ文だけ。直し方の記述も無い | 理由コード `LOCKED` と、ロックの場所を出す。動いている処理が無いことを確かめて外す手順を、手順書に書いた | 不具合の修正 |
| 設定の同期で、複製を検査する git の時間の上限 | 10 秒 | 30 秒 | 動作の変更 |
| 設定の複製の置き場が未除外 | 除外されていることが前提 | 作業 ID の手順に従い、確かめて続ける | 動作の変更 |
| Git の外での設定の同期 | 決まりが無い | 複製を取得しない。利用者が用意した複製だけを使う | 動作の変更 |
| 進捗の更新 | 手順書の文章に従って、手で行う | 共有スクリプト（`work.mjs`） | 動作の変更 |
| 旧 Claude Code 専用のスクリプト 5 本と、その説明 3 本 | 同梱。今の手順は使わないが、直接起こせば動く | 消した（4 章） | 動作の変更（直接起こしていた人だけに影響） |
| 旧配置の整理設定（`cleanup-config.sh`。利用者の設定の場所にある、旧い版の日数など） | 名指しされたときだけ、両ホストで表示・変更できる。この値を使うのは、直接起こした `cleanup.sh` だけ | 消した。名指しされたら、今の判定に使わないことを伝え、頼まれれば今の案件の閾値として設定し直す。利用者の手元のファイルは残る | 機能の撤去 |
| Copilot CLI 版・標準版の `plugin-updater` | — | 入れない。使えないことと理由は、その配布先の README に出る | 未対応 |
| Copilot CLI 版・標準版の `sync-settings` | — | 利用者が Claude Code か Codex を名指ししたときだけ、その設定を扱う | 新しい配布先の動作 |
| Node.js・Git の下限 | 22 以上・指定なし | 24 以上・2.26 以上 | 動作要件の変更 |
| Bash・jq | 旧配置の整理設定に要るが、書いていない | 要らない | 動作要件の変更 |
| 導入の記録（`installed_plugins.json`）の項目の表 | 7 項目 | 今の Claude Code が書く `entryDeclarations` を足した。置き場を対象の判定に使わないことも書いた | 文面の変更 |
| 更新の手順（Phase A-0〜G）の表記 | ホストの道具の名前と `~/.claude/` | 道具の名前を使わない言い方と、`<config>`・`<案件の設定>` の記号 | 文面の変更 |
| 「ロールバック手順」への参照 | 指した先の節が README に無い | README の「知っておくこと」に、前の版への戻し方を書き、そこを指す | 文面の変更 |
| 更新の後に、内容を確かめてもらう命令 | `claude plugin show`（Claude Code 2.1.358 に無い） | `claude plugin details` | 誤りの修正 |
| README | 両ホストの並記 | 配布先ごとの導入手順・コマンド・制限と、動作要件の表。プラグインの更新の説明は、更新のできる Claude Code 版と Codex 版だけに入る | 文面の変更 |
| Skill の `compatibility`、manifest の `homepage` | 無い、`plugins/maintenance` の場所 | 要るランタイムと最低版、リポジトリのルート | 文面の変更 |

Skill の説明文（`description`）は 3 件とも変えていない。

## 2. 未除外の箇所

| 番号 | 直し方 |
|---|---|
| 停-29（`cleanup-config.mjs`） | 止めずに、`ignored` で返す。置くフォルダと、閾値のファイルの両方が除外されているときだけ、除外済みと答える（一部だけ除外を取り消した案件で、見落とさない）。表示（`--show`）は尋ねずに続ける。変更と初期化は、変更の承認と一緒に、`.gitignore` に足すかを尋ねる。断られても変更は続ける。追跡済み・リンク・入れ子・ルートでない場所では止まる |
| 確-16（`references/cleanup-preview.md`） | 「Git 管理から除外され未追跡の」を外し、上の動作の表を足した |
| 確-17（Codex の `host.md`、`codex-update.mjs`） | **未除外でも止めるまま。** `auth.json` とセッションの記録を持ち得ることと、尋ねずに止まることを、Codex の `host.md` と README に明記した。スクリプトは未除外を見ていなかったので、見て止まる形にした（理由コード `NOT_IGNORED`）。案件だけの更新（`update`）でも、全体の更新（`update-all`）でも同じ |
| 確-18（`references/portable-settings.md`） | 複製の置き場の確かめ方を、作業 ID の手順（確かめて続ける）に合わせた |

確-17 をスクリプトで止める形にした理由: 一覧の文面は「停止のまま。未除外でも停止と明記する」で、手順の文章だけでは、モデルが読み飛ばすと認証情報を持つフォルダのまま進む。CLI を起こす前に、機械で止められる。
見るのは、設定フォルダと、まだ無いことのある認証情報・セッションの記録（`auth.json`・`.credentials.json`・`history.jsonl`・`sessions/`）と、設定フォルダの中に今あるものの全部。`git add` で入るものが 1 つでもあれば止まる（中の `.gitignore` だけは数えない）。上の階層の答えだけでは、`/.agent/.local/*` や `<設定フォルダ>/*` と書いて一部だけ取り消した案件で、見落とすため。

## 3. 保存先の変化

無い。移し替えも、していない。

| 番号 | 状態 |
|---|---|
| MT-01〜07・09・10・19 | 場所も書式も同じ |
| MT-08（`progress.md` とロック） | 場所は同じ。書くのは共有スクリプト |
| MT-11〜15・17・18 | 読み書きしていたのは、消した旧スクリプトだけ。利用者の手元のデータは残り、このプラグインは触れない。MT-11〜14 の中身の見方は、Claude Code の `host.md` の表に残した |
| MT-16（`~/.claude/` の設定） | 旧スクリプトの分は無くなった。今の同期（MT-04）は同じ |

新しく書き得るのは、利用者が承認したときの `.gitignore` の 1 行だけ。

## 4. 消したファイルと理由

| ファイル | 理由 |
|---|---|
| `skills/cleanup-workspace/…/cleanup.sh` | 今の手順が呼ばない。日付だけで候補を選び、完了していない作業も消せる |
| `skills/cleanup-workspace/…/cleanup-config.sh` | 読む側の `cleanup.sh` を消したので、変えても何にも効かない |
| `skills/sync-settings/…/sync.sh`・`sync-push.sh`・`sync-mappings.sh`・`sync-common.sh` | 今の手順が呼ばない。送信と PR の作成を、別々に承認できない |
| `skills/sync-settings/references/procedures.md`・`safety.md`・`strategies.md` | 上のスクリプトの説明。旧配置のデータの一覧だけを、Claude Code の `host.md` へ移した |
| `references/hosts/` | 配布先ごとの `host.md` へ移した |

場所を移したもの: `codex-update.mjs` と `enabled-plugins.mjs` は、`plugin-updater` だけが使うので、`skills/plugin-updater/scripts/update/` に置いた。`scripts/update/` のままだと、`plugin-updater` を入れない配布先にも入るため。

## 5. 旧い試験の行き先

移したもの:

| 旧い試験 | 内容 | 期待を変えた所 |
|---|---|---|
| `tests/wave2/cleanup.mjs`、`tests/validation/services-local.mjs` の整理の分 | 候補と保護の理由、日数・件数の絞り込み、断る引数、リンク、何も変えないこと | なし |
| `tests/parity/operations.mjs` の maintenance の分（:57 から） | Codex の更新、対応の登録と解除、両方向の差分、退避、保護する項目、閾値 | 閾値の処理は、試験用に検査を差し替える引数が無くなったので、本物のリポジトリで確かめる |
| `tests/validation/services-sync.mjs` | 両ホストの対応、差分、選んだ項目、戦略、削除、退避の失敗、リンク | なし |
| `tests/validation/services-updater.mjs` | 有効なプラグインの読み取りと理由コード、範囲ごとの状態、設定の場所、Codex の一覧 | なし |

移さなかったもの:

| 試験 | 理由 |
|---|---|
| `tests/continuity/workspace.mjs` の `cleanup.sh`・`cleanup-config.sh` の 3 件 | スクリプトを消した |
| 同じファイルの環境の準備、`services-local.mjs` の後半、`operations.mjs` の前半 | ほかのプラグインの分 |
| `tests/business/`、`tests/wave0/`・`tests/wave2/hosts.mjs` | ホストへの導入と、実際のモデルを使う手動の試験 |

旧い試験のうち止めてよいもの: `tests/wave2/cleanup.mjs`、`tests/validation/services-sync.mjs`・`services-updater.mjs`。`tests/parity/operations.mjs`・`tests/continuity/workspace.mjs`・`tests/validation/services-local.mjs` は、maintenance の分だけ。

## 6. 確かめていないこと

手元で確かめていないこと。試験は、CI の Ubuntu と Windows でも、固定した依存を PyPI から入れた環境（Python は 3.12）で動かしている（実機の CLI や Playwright Test の本体が要る数件を除く）。

- 実際のモデルでの起動と、更新・同期・整理の通し
- GitHub から導入したカタログでの更新。実機で試したのは、手元のカタログと、手元の Git リポジトリを取得元にしたカタログ
- Copilot CLI と標準版のクライアントでの読み込み（読込器の試験だけ）、デスクトップアプリ、macOS
- 下限の版そのもの（Codex 0.175.0、Claude Code 2.1.295、Git 2.26）
- 設定の Git への送信と、PR の作成（どちらもスクリプトではなく、承認の後にモデルが行う手順）
- 認証情報（`auth.json`）が実際に置かれた設定フォルダ。試験では中身の無いフォルダを使い、除外の答えだけを見た
- 外への通信: Claude Code の CLI は、`claude plugin …` の命令のたびに `api.anthropic.com` へつなごうとする（この端末の中の中継先に記録させて確かめた。何のためかは調べていない）。作業の途中の確認 3 回は、中継先を閉じる前だったので、外へ出た可能性がある（隔離したプロファイルと架空の鍵を使い、案件の内容は渡していない）。その後は、中継先を閉じるか、ネットワークの無いコンテナで動かした。Codex の `plugin` の命令は、どこへもつなごうとしなかった
