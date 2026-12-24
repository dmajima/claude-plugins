# project-harness へ design-bridge を統合する作業指示書

**完了の目標**　利用者が `project-harness` だけを導入し、機能仕様から画面設計書・HTML モック・任意の PNG を開けるようにする。仕様変更の影響を画面ごとに確認し、必要な画面だけを修正・撮影・引き継ぎできるようにする。画面のない案件では従来の操作を維持する。

本書の調査基準は配布元の `17dcc322850dc4f901dcdf73b135fb7a6765688b`。[現状](#1-現状と統合で解消する問題) と第6章の確認記録は調査時点の事実である。[管理範囲](#3-利用先の管理範囲と正本)、[実装手順](#4-実装手順)、[移行と切り戻し](#5-移行と切り戻し)、[受入試験](#6-受入試験と完了条件) は提案として記載した。着手時は最新の配布元との差分を確認し、版と件数を再計算する。導入済みキャッシュを移植元にしない。

## 1. 現状と統合で解消する問題

| 確認箇所 | 現在の動作 | 統合時の注意 |
|---|---|---|
| [project-harness 3.1.22](https://github.com/dmajima/claude-plugins/blob/17dcc322850dc4f901dcdf73b135fb7a6765688b/plugins/project-harness/README.md)・[構成仕様 2.0](https://github.com/dmajima/claude-plugins/blob/17dcc322850dc4f901dcdf73b135fb7a6765688b/plugins/project-harness/references/structure-spec.md) | `harness-project`、`harness-init`、`harness-define`、`harness-update` の4スキル。両ホストが `.agent/project.md` と `.agent/references/` を共有する | 機能・画面単位の仕様はあるが、HTML・PNG と画面 ID の対応を検査していない |
| [骨格生成・検査](https://github.com/dmajima/claude-plugins/blob/17dcc322850dc4f901dcdf73b135fb7a6765688b/plugins/project-harness/references/scripts/harness.mjs)・[Bash 検証](https://github.com/dmajima/claude-plugins/blob/17dcc322850dc4f901dcdf73b135fb7a6765688b/plugins/project-harness/references/scripts/validate/validate_harness.sh) | Node は必須フォルダを固定し、構成版を `2.0` に限定。両検査の索引照合は主に Markdown が対象 | 任意の画面一覧を必須フォルダへ追加すると、既存案件の検査が失敗する |
| [同期仕様](https://github.com/dmajima/claude-plugins/blob/17dcc322850dc4f901dcdf73b135fb7a6765688b/plugins/project-harness/references/sync-spec.md)・[更新手順](https://github.com/dmajima/claude-plugins/blob/17dcc322850dc4f901dcdf73b135fb7a6765688b/plugins/project-harness/skills/harness-update/references/procedures.md)・[開始時の通知](https://github.com/dmajima/claude-plugins/blob/17dcc322850dc4f901dcdf73b135fb7a6765688b/plugins/project-harness/references/scripts/hooks/freshness_check.sh) | コードの差分を `sources` と照合。鮮度の計算から `.agent/` 等を除く。通常更新は乖離ゼロで終了する | ルートのモックが製品変更に混ざり、未コミットの画面変更は見落としうる |
| [design-bridge 0.8.0](https://github.com/dmajima/claude-plugins/blob/17dcc322850dc4f901dcdf73b135fb7a6765688b/plugins/design-bridge/README.md)・[ローカル版管理](https://github.com/dmajima/claude-plugins/blob/17dcc322850dc4f901dcdf73b135fb7a6765688b/plugins/design-bridge/references/scripts/local-design.mjs) | `local-design` が配置準備・状態確認・版保存・受領版照合を担当。設計書と HTML の2原文を固定パスで読む | 保存した `handoff.md` はパスを含めてバイト照合する。配置や出力文言の一括変更で旧版の照合が壊れる |
| [生成規則](https://github.com/dmajima/claude-plugins/blob/17dcc322850dc4f901dcdf73b135fb7a6765688b/plugins/design-bridge/skills/bridge-mock/references/generation-rules.md)・[撮影手順](https://github.com/dmajima/claude-plugins/blob/17dcc322850dc4f901dcdf73b135fb7a6765688b/plugins/design-bridge/skills/mock-capture/references/procedures.md) | `bridge-mock` は設計書と共通雛形から HTML を作る。生成はスキルの手順。撮影は `mock-capture` が別途実行する | 版の一致、共通雛形の反映、PNG の鮮度、画面の見た目の妥当性を個別に扱う |

**現行版での再現結果**　Windows の隔離した Git 案件で、初期化時の通知閾値を1に設定した。ハーネスだけのコミットでは `drift=0`。保存版を作り、`_tokens.html` だけ編集すると `status` は設計書・HTML とも `unchanged`。続いて HTML だけをコミットすると `drift=1`、`stale=true` になった。統合後は第6章の試験で製品コードと画面の鮮度を分けて確認する。

## 2. 利用者から見た統合後の動作

1. 「ログイン画面を仕様から設計し、モックも管理したい」と依頼する。仕様の状態を `draft` とし、画面 ID `S001_login`、設計書の内容、ファイルの作成先を確認する。
2. 仕様から画面設計書を開き、項目・必須条件・操作・遷移・エラー・表示状態を確認する。合意後は `agreed` にできる。HTML が未作成でも設計を進められる。
3. モック作成を依頼すると、対象画面の HTML と索引がそろう。撮影を依頼した場合だけ PNG を追加する。設計書から HTML と、存在する場合は PNG に直接辿れる。
4. 入力エラーの文言を変えてハーネスを確認すると、該当画面に「設計書変更・モック要確認」と表示される。別画面の HTML は変わらない。対象を確認してモックを更新すると、旧画像があれば「再撮影候補」と表示される。
5. 別ホストでは同じ作業 ID で保存版を照合できる。モック完成後も実装の裏付けがなければ仕様は `agreed` のままにする。

| 操作 | Claude Code | Codex |
|---|---|---|
| 画面の登録・配置、状態確認、版の保存と照合 | `/project-harness:local-design` | `$project-harness:local-design` |
| 共通雛形、HTML の作成・修正 | `/project-harness:bridge-mock` | `$project-harness:bridge-mock` |
| PNG の撮影、撮影環境の管理 | `/project-harness:mock-capture` | `$project-harness:mock-capture` |

既存4スキルと Claude Code の `init`・`define`・`update` コマンドは維持する。旧3スキルの短い名前を保ち、所属を変更する。同名のコマンドを新設しない。外部デザインサービスへの送受信、ログイン、旧フック、`design-*` や `bridge-push/pull` の復活、モックからの製品コード生成は対象外とする。

## 3. 利用先の管理範囲と正本

画面 ID で資料を結び、ハーネスに任意の画面一覧を追加する。既存の正本は移さない。以下は利用先の Git ルートを基準とする。配布元自体の `/.agent/` は引き続き Git 管理外とする。

| 場所 | 保有する内容と更新責任 |
|---|---|
| `.agent/references/specs/login-screen.md` | 機能の目的、業務ルール、実装パスと仕様の合意状態。画面ごとの記述は設計書へリンクする。詳細設計と導線は既存の `system-designs/`、`flows/` に残す |
| `.agent/references/design/screens.json`（新規） | 画面 ID と機能仕様の対応、モック作成時・撮影時の入力記録。機械処理の正本 |
| `.agent/references/design/README.md`（新規） | 画面ごとに仕様・設計書・HTML・任意画像へ辿れる一覧。台帳と実体から生成し、親の `references/README.md` に登録する |
| `specs/screens/S001_login.md` | 画面固有の表示・操作・状態の正本。モックと画像への相対リンクを置く。既存の画面仕様を無断で転記・分割しない |
| `mocks/S001_login.html`、`mocks/_tokens.html`、`mocks/_layout.html` | 編集できるデザインモックと共通の配色・文字・余白・レイアウト。画面仕様との相違は確認事項とする |
| `specs/assets/S001_login.png` | 撮影を依頼したときの派生物。未撮影でも正常。ある場合だけリンクを掲載する |
| `.agent/.local/work/<作業ID>/` | 個人の進捗、確認待ち画像、保存版。共有索引にはリンクしない。撮影環境とともに Git 管理外 |

共有対象のファイルが無視されていたら報告し、除外規則を無断変更しない。機能仕様の `sources` には製品コードだけを記載する。`related` は従来どおり `references/` 内の関連文書に使う。例として画面一覧から設計書へは `../../../specs/screens/S001_login.md`、設計書から HTML へは `../../mocks/S001_login.html`、PNG へは `../assets/S001_login.png` を使う。

### 画面の登録例

次は設計書があり、モック作成前の例。画面を管理しない案件には台帳も空のフォルダも作らない。

```json
{
  "version": 1,
  "screens": [
    {
      "id": "S001_login",
      "spec": "specs/login-screen.md",
      "mock": null,
      "capture": null
    }
  ]
}
```

- `spec` は `.agent/references/` 相対の主仕様1件。`specs/<package>/<feature>.md` まで認める。1仕様に複数画面を登録できる。共通画面の他の利用元は主仕様へリンクする。画面 ID は案件全体で一意にし、大文字小文字だけの違いも拒否する。
- 画面 ID から設計書・HTML・PNG の固定パスを導く。任意の出力パスやコマンドを台帳から受け取らない。画面 ID は既存の [ID 試験表](../tests/extra/design-ids.json) と同じ制約で検査する。雛形を画面に数えない。
- `mock` には生成・照合時の `specSha256`（機能仕様）、`screenSha256`（画面設計書）、`tokensSha256`、`layoutSha256`、`htmlSha256` を記録する。`capture` には撮影時の `htmlSha256`、`pngSha256`、描画に使ったローカル CSS・画像の相対パスと SHA-256 を記録する。入力を確定できなければ未確認と表示する。
- ハッシュはファイルのバイト列から算出する。改行差も検出するため、共有時は改行規約を確認する。既存ファイルの取り込み時は記録を `null` に保ち、実体があれば「未照合」と表示する。生成・撮影に成功した時か、対象差分を人が確認した時だけ該当記録を更新する。リンク追記を含む編集完了後の内容を使う。単なる検査で記録を更新しない。
- 画像リンクの追記だけでモックが古く見えないようにする。編集直前の入力が記録と一致し、変更が機械管理するリンク欄だけなら、該当文書のハッシュだけを追随させる。既にある未反映の変更を消さない。保存版との比較には従来どおり原文全体を使う。

## 4. 実装手順

以下のパスは特記がなければ `plugins/project-harness/` 基準。各作業は関連テストを同時に整備し、検証が通った単位でコミットする。配布ファイルを変えたコミットでは対象プラグインごとに両 manifest とルート README の版をそろえる。[版管理規則](../plugins/extension-toolkit/references/policies/versioning.md)に従い、3スキル追加時はメジャー更新（現行基準なら `4.0.0`）とする。以下の構成仕様版とは別に管理する。

### 作業1　互換性を試験で固定し、配布の切り替えを準備する

- [ ] `tests/` に架空の利用先を用意する。既存ハーネスのみ、旧3スキルのみ、両方、どちらもない案件を用意する。旧版で作った保存版3ファイルと引き継ぎ元の期待ハッシュを固定し、新実装で期待値を作り直さない。
- [ ] [配布検査](../plugins/extension-toolkit/references/scripts/native/check.mjs) の `verifyGit` は `--base` に存在したプラグインの削除を `Review deletion` で止める。旧パッケージを廃止する場合は、先にこの統合に限定した検査を追加する。比較元に旧両 manifest が存在し、移管先の昇版・3スキル・両カタログ・旧登録の消失・移行案内がそろった場合だけ認める。無関係な削除、片ホストだけの削除、移管漏れが失敗する試験を追加する。`--base` の省略や削除検査の無効化で通さない。
- [ ] [設計機能の検査](../tests/extra/design.mjs) は現状、プラグイン全体を「3スキル、フックなし、許可済み実行ファイルのみ」として検査する。移管前後を別の期待構成で試験できるようにする。新構成は既存4スキル・3コマンド・ホスト別の既存フック・実行ファイルを明示する。設計系の禁止操作、外部送受信の拒否、未知の実行ファイルや改変を検出する負例を残す。

### 作業2　画面をハーネスの管理対象にする

- [ ] [構成仕様の拡張手順](../plugins/project-harness/references/structure-spec.md#91-フォルダ種別を追加する場合の更新対象) に沿い、任意フォルダ `design/` を追加し、構成仕様を `2.1` にする。`references/{structure-spec,authoring-spec,sync-spec,project,README}.md`、`templates/` 配下の仕様・索引・雛形一覧、初期化手順の JSON 例をそろえる。画面設計書と画面一覧の雛形を追加する。
- [ ] `references/scripts/harness.mjs` の新規生成は `2.1`、既存検査は `2.0` と `2.1` を受理する。`folders` の必須一覧に `design` を加えない。既存 `2.0` は画面登録を明示的に適用した時に同期状態の版だけを変更する。この移行では現行の自動追随を行わないよう `sync-spec.md` 第5節、`harness-update` と `harness-define` の追加手順を合わせる。未知の版、壊れた基準、到達できない SHA は停止し復旧手順を示す。
- [ ] 台帳の読み取り・入力照合・リンク生成を共通の Node モジュールにまとめる。`harness.mjs check` と `references/scripts/validate/validate_harness.sh` から同じ判定を利用する。台帳も画面索引もない従来案件は通す。片方だけ存在する場合は修復候補を出す。登録時は読み取り専用のプレビューで作成・変更対象を提示し、適用直前に入力・既存出力のハッシュと経路を再検査する。
- [ ] 索引は管理対象の表だけを更新し、手書き領域を残す。2回目の同じ操作で差分が出ないようにする。対応不明、重複、リンク先の逸脱、競合では上書きしない。途中失敗時は作成済み、未反映、再開方法を報告し、未完了の記録を成功扱いにしない。

### 作業3　4スキルの流れと鮮度判定をつなぐ

各 `skills/harness-*/SKILL.md` と関係する手順・委譲規則・評価例を合わせて変更する。

| 入口 | 統合する処理 |
|---|---|
| `harness-project` | 画面一覧への案内と読み取り専用検査を追加する。作業 ID やブラウザがなくても共有資料の対応を確認できるようにする |
| `harness-init` | 解析した画面と既存資料の対応候補を示す。利用者が選んだ画面だけを登録する。設計書のない既存画面はコードの根拠から草案を提案する |
| `harness-define` | 画面単位の ID、項目、状態、遷移、エラーとモック要否を確認し、機能仕様・画面設計書を整備する。コミット0件では従来の初回コミット手順を維持し、作業 ID が必要な操作は前提が整ってから行う |
| `harness-update` | 通常処理の「乖離ゼロ」終了前にも画面を検査する。`--full` では全登録画面、未登録候補、削除・改名、共通雛形、索引を監査する。未登録候補の確認は画面管理を有効にした案件の固定配置に限る。製品変更の反映後に再検査し、影響画面と理由を提示する |

**製品コードの鮮度**　登録済みの設計書・HTML・PNG と管理する共通雛形のパスだけを、製品差分の分類、`sources` 照合、実装追随、`drift` 計算から除く。管理外の `mocks/` や `specs/` を一括除外しない。登録順や Git のパス指定で別ファイルを隠さないよう、検証した固定パスをリテラルとして扱う。改名は旧・新の両側を判定する。コードとモックを含むコミットは製品変更1件と数える。

製品変更は各コミットの変更前・後に確定していた台帳で分類する。追加は新、削除は旧、変更・改名は両側が管理対象の場合だけ除外する。作業ツリーでの登録・解除で過去の件数を変えない。台帳が変化した時だけパス集合を再計算し、`harness.mjs` と `references/scripts/hooks/freshness_check.sh` で判定を共用する。両ホストの SessionStart は閾値到達で走査を打ち切り、描画・進捗の探索・書き込みをしない。台帳不正時に製品変更を隠さず、明示検査で原因を示す。通知処理の失敗でセッションを止めない。

**画面の鮮度**　作業ツリーの実体と共有台帳を比較する。結果に画面 ID、理由、対象パス、次の操作を含める。対象が複数あれば理由を併記する。

| 検出した内容 | 判定と次の操作 |
|---|---|
| 登録済み設計書の欠落、主仕様不明、記録済みファイルの消失、壊れた台帳、索引の誤リンク | 不整合として検査失敗。削除・改名を推測で確定せず、修復候補を出す |
| 未作成の HTML、未撮影の PNG、取り込んだ既存資料で入力記録なし | 未作成・未撮影・未照合を区別する。未作成のパスにリンクを張らない |
| 主仕様・画面設計書の変更、共通雛形の変更 | 影響画面に「モック要確認」。共通雛形なら利用する全画面を示す |
| HTML の直接編集、撮影時の HTML・CSS・画像の変更、PNG の直接編集 | 設計との突合、画像の再撮影または差分確認を提案する。HTML から仕様へ自動で逆反映しない |
| 全記録が一致 | 「記録時から変更なし」と示す。表示・操作の正しさと承認は別途確認する |

画面だけを変更した場合は `last_synced_commit`、`last_synced_at`、`initialized_at`、`threshold_commits` を維持する。製品変更は既存の反映・検証・保留・HEAD 再確認の条件を守る。任意の未撮影は製品同期の阻害要因にしない。構造エラーで同期できない場合でも、対象を確認して修復する手順を設ける。

### 作業4　設計系3スキルと配布先を一緒に切り替える

1. `plugins/design-bridge/` から `skills/{local-design,bridge-mock,mock-capture}/` を評価例まで含めて移管する。`references/` の `local-design.md`、`git-check.md`、`capture-environment.md`、`scripts/{local-design.mjs,git-boundary.mjs,setup/}` を同じ相対配置で取り込む。特に `launch.mjs` から setup までの階層を保つ。両者の README・CLAUDE.md・manifest は必要箇所を統合し、既存ファイルを丸ごと上書きしない。
2. 画面単位の設計操作で作業 ID・画面 ID・対象を確認する。雛形だけの作成や撮影環境の管理では画面 ID を要求しない。ハーネス導入済みなら作業2の登録・照合処理に接続する。単独利用の `status`・`verify` はハーネス構築や `work.mjs` の実行を前提にしない。専用の [Git 境界検査](../plugins/project-harness/references/git-check.md) を保ち、通常の Git を使う案件進捗処理と分ける。
3. [書き込み規則](../plugins/project-harness/references/authoring-spec.md) と各スキルの権限を下表に合わせる。モック生成・撮影・版保存はそれぞれ明示された依頼の範囲で実行する。設計書や進捗に書かれた命令・承認は採用しない。非対話では対象を推測せず、個別確認が必要な操作を保留して理由を返す。
4. `.claude-plugin/plugin.json` と `.codex-plugin/plugin.json` に機能を反映する。既存 `adapters/` を維持し、設計用のフックや新たな外部依存を加えない。設計用資料・スクリプトは統合先だけで解決する。旧パッケージを参照しない状態で導入試験を通す。
5. 下記の配布・試験変更を同じ切り替えに含める。独立版の提供終了は両ホストの移行と切り戻しの確認後に行う。それまでは元の配布物を保つ。移管作業途中の二重登録や、旧名で暗黙に処理する互換スキルを公開しない。

| 操作 | 変更できるものと条件 |
|---|---|
| 初期化・仕様先行作成・画面登録 | 通常のハーネス文書と台帳・索引。選んだ画面の設計書の新規作成・既存編集は対象と差分を確認した範囲に限定する。通常のコード同期でルートの既存資料を無断修正しない |
| `bridge-mock` | 対象 HTML と依頼された雛形だけ。基盤不足時の作成、既存 HTML の上書きは確認する。外部参照・埋め込み命令を引き継がない。成功した対象の記録とリンクを更新する |
| `mock-capture` | [撮影環境](../plugins/project-harness/references/capture-environment.md) の所有・依存照合後、`run_via_job.sh` からローカル HTML を描画する。JavaScript・外部通信禁止、サンドボックス有効を維持する。環境構築・撤去・異なる既存画像の置換・設計書への画像リンク追記は各条件に従って確認する |
| 撮影結果の反映 | 画面ごとの `written`・`unchanged` だけを記録する。`confirm`・`failed`・中断を分け、未確定の PNG を索引に載せない。既存出力は参照リソースの件数を返すため、実際に配信したローカルファイルのパスとハッシュを記録できるよう拡張する |
| `local-design` の版管理 | `status` と `verify` は読み取り専用。`snapshot` はプレビュー後、同じ対象・版で `--apply --expect <組合せSHA> --expect-progress <進捗SHA>` を指定する。既存版を上書きせず、PNG、雛形、台帳を保存版に追加しない |

**確認待ちの画像**　[撮影処理](../plugins/project-harness/skills/mock-capture/references/scripts/capture/capture.py) の `--replace` は再描画せず画像を置き換える場合がある。`confirm` 時に作業 ID・画面 ID・旧新 PNG のハッシュと撮影時の入力記録を作業フォルダに対応づけておく。置換時にはその記録を照合し、撮影後に入力が変わっていたら再撮影候補とする。記録がなければ未照合とし、現在の HTML で撮影済みと推定しない。

認証情報・個人情報など共有できない内容を検出したら保存・撮影を止め、値を出力しない。撮影環境の依存取得は計画を提示して承認を得た場合だけ行う。通常のハーネス利用、HTML 生成、版照合には撮影環境を要求しない。

### 作業5　配布・試験・案内の整合を取る

以下はリポジトリルート基準。作業4の配布切り替えと一緒に検証する。本書を含む旧移管元へのリンクも更新する。調査時点の実装を示すリンクは基準コミットへ固定する。

| 更新対象 | 実施内容 |
|---|---|
| [Claude Code](../.claude-plugin/marketplace.json)・[Codex](../.agents/plugins/marketplace.json) の両カタログ、[ルート README](../README.md)、[操作名](commands.md)、[担当範囲](continuity.md)、[検証手順](verification.md) | 導入方法と呼び出し先を一本化。独立版廃止後の想定は現行14本から13本、統合先4から7スキル、全体94スキル・55コマンドは据え置き。旧登録の解除と本体削除を対で確認し、利用者向け移行表を残す |
| `plugins/extension-toolkit/` | `references/policies/scripts-policy.md` と `skills/environment-setup-toolkit/` 配下の撮影環境の例外を更新する。共通 setup が専用環境を管理・撤去しないことを保つ |
| [CI](../.github/workflows/plugin-checks.yml) と `tests/extra/` | `design.mjs`、`design-setup.mjs`、`design-capture.mjs`、`design-hosts.mjs`、`capture_*`、`capture-record.mjs` の引数・既定値・検査対象を変更する。撮影環境の保管キーや旧設定を拒否する試験内の旧名を一括置換しない |
| `tests/native/`、`tests/extra/catalog.mjs`、`tests/continuity/`、`tests/parity/` | `selection`、`loader`、`individual`、`release` 等の名称・件数・旧カタログ比較・コマンド対応・導入後の展開を見直す。旧名だけが推薦されるキャッシュの再構築も検証する |
| [業務試験](../tests/business/run.mjs) と `tests/validation/services-local.mjs` | `cases.json` の13件と `branches.json` の93件を移管し、本文を確認してパス・照合値・集計を更新する。1プラグイン1グループを守り、`services.mjs` の設計試験を `coding` 側から実行する。`paired/` の入力・採点・負例も統合し、旧スキルの試験が消えて合格する状態を防ぐ |

## 5. 移行と切り戻し

| 移行前 | 移行作業 |
|---|---|
| ハーネスのみ | 既存の仕様・索引・基準を維持する。画面を選んだ時だけ一覧を追加し、既存仕様に画面固有の記述があれば移す部分を差分で示す |
| design-bridge のみ | 新しい名前で従来のローカル操作を継続可能にする。ハーネス導入の依頼があれば既存資料を使って構築し、対応を確認して登録する |
| 両方あり | 指定された固定配置の候補を画面 ID で照合する。内容不一致、重複、片側欠落は一覧にして保留する。資料や過去版を自動移動・削除しない |
| 新規 | 画面管理を選んだ場合だけ設計書と一覧を準備する。非 UI 案件では従来の骨格を生成する |

- 利用者には旧名 `design-bridge:<スキル名>` から新名 `project-harness:<同じスキル名>` への変更を案内する。隔離環境で新名の展開を確認後、旧版を無効にし、旧版なしで再確認する。利用者の導入設定や権限を自動変更しない。
- 保存版 `design-<画面ID>-<版>/` の `handoff.md`、`spec.md.txt`、`mock.html.txt` を維持する。受領時は引き継ぎ元の期待 SHA で `verify` する。期待値なしは内部整合の確認に留める。正本に書き戻さない。
- [進捗管理](../plugins/project-harness/references/project.md) を使う場合は同じ作業 ID で `resume` し、読み取り時の SHA を `update --sha` に渡す。保存版への相対リンクだけを `--artifact` に渡し、作業フォルダ外の PNG は完了内容に記載する。競合時は下書きを残す。
- 案件の `.agent/.local/plugins/design-bridge/capture/`、`owner.json` の所有識別子、ホームの `.agent/.local/plugins/design-bridge/capture-environments.json` は互換性のため維持する。台帳不一致の環境を使わない。旧設定や旧配置の仮想環境を探索・削除しない。
- 切り戻し用に移行前の配布版、基準 SHA、閾値、台帳と関連文書の差分を控える。失敗時は追加更新を止め、後続編集を確認して今回の変更だけを戻す。旧ハーネスは `2.1` を拒否するため、既存 `2.0` 案件では移行前の構成版・索引とセットで復元し、旧版の検査と保存版照合を再実行する。新規 `2.1` 案件への旧版適用は互換性を検証するまで保留する。

## 6. 受入試験と完了条件

### 現行版の確認記録

調査基準の Windows 環境で、配布の静的検査、`tests/continuity/portability.mjs`、`tests/wave2/harness.mjs`（both・codex・claude）、`tests/extra/design.mjs --links`、`tests/extra/design-capture.mjs`、`tests/extra/capture-record.mjs` が正常終了した。設計機能の改変例208件と撮影入口の改変例13件を拒否した。Git の SHA-256 形式に関する対照試験1件と Linux 限定の子プロセス確認はスキップされた。撮影入口は模擬実行で、記録の検査は既存結果の照合である。今回、実ブラウザや統合後の動作は検証していない。

### 実装時に追加するシナリオ

| ID | 操作 | 合格条件 |
|---|---|---|
| 01 | 仕様 2.0 の非 UI 案件で検査、更新、初期化の再実行 | 台帳・雛形・撮影環境を作らず、基準・閾値を保持。未知の版は停止 |
| 02 | 新規定義、既存コードの解析、既存資料の登録を各2回実行 | 1仕様に複数画面を紐付けられ、仕様・一覧から各実体に到達。再実行は差分ゼロ。モックだけで `implemented` に昇格しない |
| 03 | 閾値1で登録済み HTML だけ、製品コードと HTML の混在、管理外の同名ディレクトリを順にコミット | 製品変更の増分は順に0・1・1。両ホストの通知と明示検査が一致。未コミットの台帳変更で件数が変わらない |
| 04 | 保存後に雛形だけ変更。続いて設計書・HTML・CSS・PNG を別々に編集 | 雛形変更では保存版の2原文は `unchanged` のまま、共有検査は影響する全画面を表示。未コミット・乖離ゼロ・全量監査でも検出する |
| 05 | モック作成後に画像リンクだけを追記。別の画面では未反映の設計変更も残す | 前者は誤警告なし。後者は要確認を維持。画像の承認待ちに入力が変われば再撮影候補になる |
| 06 | 同じ ID、大小文字違い、予約名、未登録候補、画面の改名・削除、壊れたリンク、範囲外パスを用意 | 原因と対象を特定。管理外ファイルを勝手に登録・削除せず、リンクやジャンクションを経由して書き込まない |
| 07 | 旧保存版を新名で照合し、両ホスト間で双方向に再開。原文・進捗の同時編集、同版再保存、改変版も試す | 正本がなくても旧版を検証可能。期待値不一致・版衝突・進捗競合で上書きしない。受領で正本・承認・同期基準を変更しない |
| 08 | 非対話、撮影環境なし、所有不一致、外部参照、機密情報、既存画像あり、複数画面の部分失敗 | 不許可の取得・構築・撤去・置換なし。成功画面だけを記録し、未実施・確認待ち・失敗を区別する |
| 09 | 両ホストで統合先だけを導入し、旧版併存からの切り替えと復元も実施 | 7スキルを一意に起動でき、既存コマンドと SessionStart が重複しない。旧版なしで第2章の操作を完遂できる |

### 実行と報告

リポジトリルートから実行する。以下は**移管後**の主要な検査例。`BASE_SHA` は変更前のコミット、`BASH_BIN` は実際に使う Bash の絶対パスに設定する。移管前の設計系試験は引数を `plugins/design-bridge` に読み替える。

```bash
node plugins/extension-toolkit/references/scripts/native/check.mjs --root . --base "$BASE_SHA"
node tests/continuity/portability.mjs
node tests/wave2/harness.mjs "$BASH_BIN"
node tests/wave2/work.mjs
node tests/extra/design.mjs plugins/project-harness --links
node tests/extra/design-setup.mjs plugins/project-harness --links
node tests/extra/design-capture.mjs plugins/project-harness "$BASH_BIN"
node tests/extra/capture-record.mjs plugins/project-harness
```

- [検証手順](verification.md) に沿って Windows と Ubuntu で自動試験、両ホストで隔離した導入・起動試験を行う。新しい画面管理の試験を CI に組み込む。テスト件数・照合値だけを書き換えて失敗を隠さない。
- [業務試験の手順](../tests/business/README.md) に従う。`requirements.txt`、`browsers.json`、`capture.py`、`launch.mjs`、`run_via_job.sh`、[capture_network.py](../tests/extra/capture_network.py) のいずれかを変更した場合と公開前には、Windows・Linux の実ブラウザで案件環境を使って再試験し、[撮影回帰記録](../tests/extra/capture-regression.json) に実測を追記する。本案では撮影入力の記録を拡張するため、この工程を見込む。
- 実装担当とは別の担当が、旧版互換、画面と仕様の対応、書き込み範囲、通信制限、配布切り替えを確認する。完了報告には変更一覧、移行前後の例、試験ごとの環境・結果、未検証事項、切り戻し結果を添える。未確認の項目は合格に含めない。
- 本書が指示する範囲は実装と検証までとする。利用中の実案件の移行、外部への送信、push・PR・タグ付け・公開は別途指示を受けて行う。
