# 新構成への作り替えの計画

`plugins/<名前>/` を、一組の正本から 4 つの配布先へ生成する構成に作り替える。目的は、既存の 2 ホスト（Claude Code と Codex）への配布を保ったまま、Codex 版を Agent Plugins v1.0.0 の形にし、GitHub Copilot CLI と標準版を加えること。

件数と一覧は、main の `b6e8cfa4`（2026-12-26。14 プラグイン）のカタログから数えた。3 つの一覧（保存先・未除外・検査）の本文は `56618a56` の 13 件で調べ、investigation の分を足してある。

## 段階

| 段階 | 内容 | 設計書のゲートとの対応 | 状態 |
|---|---|---|---|
| フェーズ 1 | 検証用の example と extension-toolkit の作り替え、生成器・検査器・移行の道具 | G0 の提示物。G1 のうち extension-toolkit の基準と 3 つの一覧。G2 のうち、実機の要らない試験と、ランチャー・通知の実機。G3 のうち、移行のスキルと、混在に対応した検査器 | 済み（構造変更ブランチへマージ済み。利用者の承認は、まだ受けていない） |
| フェーズ 2 | ほかの 13 プラグインの取り込みと作り直し。skill-router を新旧の両方の形に対応させる | G1 の残り（プラグインごとの基準）。G3 のうち、skill-router の対応（掲載は、一括の公開と同時）。G4 のうち、取り込みと生成 | この文書を更新した変更 |
| フェーズ 3 | 新構成の実機での試験と、カタログの切替。`plugins/` を前提にした検査を、付け替えるか止める | G2 と G4 の実機の試験。G3 のうち、走査する検査の付け替えか停止、候補のカタログでの取り下げと復旧 | 未着手 |
| 公開 | 全フェーズの後に、利用者本人が main へ一括で反映する。順序は [ADR 0003](../adr/0003-migration.md) | G4 の切替と、旧構成の撤去 | 未着手 |

ゲートを承認するのは利用者本人で、AI は承認しない。利用者の確認は、全てのフェーズが終わった後にまとめて受ける（利用者の指示。2026-12-26）。構造変更ブランチへの PR のマージは、承認ではない。

| ブランチ | 用途 |
|---|---|
| `restructure/agent-plugins-v1` | 構造変更ブランチ。各フェーズの PR の宛先。main の変更は、ここへマージで取り込む。履歴は書き換えない |
| `restructure/phase1-toolkit` | フェーズ 1 の作業 |
| `restructure/phase2-plugins` | フェーズ 2 の作業 |

フェーズ 1 から 3 の間、main では旧構成での開発が続く。`plugins/` は main の写しとして扱い、直に変えない。2 つの既存カタログは、フェーズ 3 の切替まで変えない。

## main が進んだとき

1. main を作業の枝へ取り込む（マージ。rebase はしない）。
2. 変わったプラグインと、増えたプラグインを見つける。基準を渡さないと、main との分かれ目と比べる。

   ```sh
   git fetch origin
   node tooling/toolkit.mjs check --verbose
   ```

   `FROZEN_CHANGED` と出るのは、取り込んだ後に main で変わったプラグイン。`import` で取り込み直す。「旧のみ」と出るのは、まだ取り込んでいないプラグインで、対象表・移行対応表・3 つの一覧に行を足してから取り込む。
3. 1 件ずつ、基準の採取 → `import` → 手直し → `build` → `validate` → 承認待ちの記録、の順に進める。手順は `restructure-toolkit` スキルにある。
4. PR の前に、CI と同じ基準で検査する。宛先が構造変更ブランチなら、その先頭を渡す。

   ```sh
   node tooling/toolkit.mjs check --base "$(git rev-parse origin/restructure/agent-plugins-v1)"
   ```

版は、利用者に届いている版から配布物が変わるときに上げる。main にある版と、カタログが指している版が当たる。構造変更ブランチの上だけにあって、まだ切り替えていない版は、同じ番号のまま直してよい。一度でも切り替えた版は、直すたびに上げる。
公開範囲が増える変更には、宛先の先頭から見て増えた分を、その PR で台帳の承認待ちに書く。

## フェーズ 3 の始め方

1. 上の手順で、main の旧構成の最新に合わせる。切り替えた後は取り込めないので、main の旧構成を止める時点を、利用者が先に決める。
2. 切替と同時に落ちる検査を、[一覧](inventory-checks.md)のとおり、付け替えるか止める。
3. 候補のカタログから、全てのプラグインを隔離した環境に導入し、段 (c) の試験を行う。結果を台帳に書く。
4. [切替の順](migration.md)に、構造変更ブランチの上で切り替える。anaguma は、先に `withdraw --target codex` で Codex のカタログから外す。

### フェーズ 2 から送った確かめ

| 事項 | 分かっていること |
|---|---|
| project-harness の撮影の回帰試験。本物のブラウザで、Windows と Linux の 1 回ずつ | 配布物が変わったので、旧構成の記録は使えない。1 環境で約 500 MB を取得する。動かし方は `tests/v100/plugins/project-harness/capture_network.py` の先頭にある。固定した依存の見直しの期限が 2027-01-31 なので、先に依存を上げると 1 回で済む。期限を過ぎると `capture-record.test.mjs` が落ちる |
| anaguma の、Windows の実機 | フックが、OS のアカウントのホームにある診断の記録を読み書きするので、開発機では動かさない。使い捨ての Windows が要る。プラグインを一時フォルダの下に置くと、Git Bash で `/tmp/…` の綴りになり、入口の綴りの比べが合わないことがある（旧構成も同じ）ので、別の場所に置く。Linux では、`tests/v100/hosts/anaguma.mjs` の 5 場面が合格している |
| フックの環境の PATH にだけ Node.js が無い端末での、anaguma の守り | 診断を始めた後に、全ての道具を止める。README に、起きることと直し方がある |
| Windows の Codex で、フックを持つプラグインを全部入れたときの待ち時間 | credentials-manager だけで、道具を 1 回使うたびに約 1 秒かかる。ホストが登録を同時に起こすかは、確かめていない |
| Copilot CLI が、配布物の `agents/` を担当として自動で登録しないか | 登録されない前提で書いてある。登録されるなら、`client-adapters/copilot/` の `host.md` を直す |

### 見送った提案

- アダプターに、配布先ごとの補足の資料を置くフォルダを作る。
- `work.mjs` の `update` に、複数行の塊を足す引数を作る。`unlock` を、Git の外でも動かす。
- 変換器が、正規表現の中の旧い置き場と、評価例の中の旧い保存先・道具名も知らせる。評価例の 3 桁の番号を受け付ける。
- 検査の途中でファイルが消えたときに、どのファイルかを示して止まる。
- 試験の `isolate.mjs` が使う中継先を、既定で閉じる。
- deep-code-review が、Windows で包みの git（`Git\cmd\git.exe`）を時間切れで止めても、本物の git が残る。git に渡す PATH の先頭に、本物の置き場を足す。
- 14.8〜14.13 の Node.js しか無い端末では、extension-toolkit の知らせが、Node.js を上げることでなく、プラグインを入れ直すことを案内する。入口が部品を読み込めずに終わったときも、ランチャーが Node.js の版を尋ねる。

## 提示物

| 文書 | 内容 |
|---|---|
| [targets.md](targets.md) | プラグイン × 配布先の対象表 |
| [features.md](features.md) | ホスト・面・OS・導入経路ごとの機能の目標と、実測の結果 |
| [migration.md](migration.md) | 移行対応表。取り込みの分け方、公開範囲と動作の差、コマンド 56 件、切替の順序 |
| [standards.md](standards.md) | 固定した規格と、参照したホストの資料 |
| [contracts.md](contracts.md) | 設定ファイルと台帳の Schema、共通処理の入出力、理由コードと終了コード |
| [test-plan.md](test-plan.md) | 必須の機能と、V100 の試験計画 |
| [recovery.md](recovery.md) | 復旧の手順 |
| [compatibility.md](compatibility.md) | ホストごとの事実と、実測の結果（互換表） |
| [inventory-checks.md](inventory-checks.md) | 全てのプラグインかカタログを走査する検査の一覧と、付け替えか停止の案 |
| [inventory-ignore-stops.md](inventory-ignore-stops.md) | 作業領域が未除外だと止まる箇所の一覧と、扱いの案 |
| [inventory-storage.md](inventory-storage.md) | 現行の保存先（旧配置）の一覧 |

構造と移行の決定は [docs/adr/](../adr/README.md)、toolkit の動作の決定（ADR-101〜108）は [extension-toolkit の資料](../../sources/extension-toolkit/core/references/architecture/decisions-101-108.md)にある。
移行前の動作の基準は [tests/baseline/](../../tests/baseline/README.md)、試験は [tests/v100/](../../tests/v100/README.md) にある。

## 追記した決定

| 番号 | 内容 | 置き場 |
|---|---|---|
| 0001 | 配布形式と配布先 | docs/adr |
| 0002 | 正本・アダプター・配布物の分離 | docs/adr |
| 0003 | 移行の進め方 | docs/adr |
| 0004 | 公開判定の台帳 | docs/adr |
| 0005 | 新旧の構成が混在する間の検査 | docs/adr |
| 101 | 実行スクリプトの置き場 | extension-toolkit |
| 102 | 共通の本文にホストの前提を書かない | extension-toolkit |
| 103 | 依存の宣言の正本 | extension-toolkit |
| 104 | 通知の宛先・経路・文面 | extension-toolkit |
| 105 | フックの入口とランチャー | extension-toolkit |
| 106 | 生成・検査と、版の付け方 | extension-toolkit |
| 107 | プラグイン直下の `assets/` | extension-toolkit |
| 108 | 保存先・作業 ID・進捗 | extension-toolkit |

既存の決定のうち改めたものは、[ADR-101〜108](../../sources/extension-toolkit/core/references/architecture/decisions-101-108.md) の先頭の表にまとめた。

## 決まったこと（フェーズ 2）

利用者本人が決めた（2026-12-27）。

| 事項 | 決定 |
|---|---|
| 取り込みと切替の順序 | 同じ順にする。[移行対応表](migration.md)の 6 章 |
| skill-router の、新旧の両方に対応した版 | 先に main へは出さず、一括の公開で届ける。更新するまでの影響は、README に書く |
| anaguma の配布先 | Claude Code 版だけ。Codex・標準版・Copilot CLI には出さず、切替のときに Codex のカタログから外す |
| anaguma のプラグイン直下の `assets/` | 使う Skill（`audit-report`）の `assets/` へ移す |
| 第三者の資料を含むプラグインの manifest の `license` | MIT のまま。出典台帳・README・同梱のライセンス本文で示す |
| anaguma の報告書と承諾書の写し | 今の扱いのまま（除外されていなくても置いて警告し、削除の提案の期間も変えない） |
| connector の Cookie | 短時間だけの例外とする。除外の設定に入っていなくても、止めずに警告だけにする |
| deep-test のログイン状態 | `.agent/.local/plugins/deep-test/` の下に置く。除外の設定に入っていなくても、止めずに警告だけにする |
| convert-doc・meeting-minutes の、Git の外での利用 | 使えるままにする。採番と進捗の記録は行わず、利用者が指定したフォルダを作業先にする |
| フックを持つ 4 プラグインの必須機能と、時間切れの秒数 | 今の動作のまま引き継ぐ。[対象表](targets.md)の 2 章 |
| 新構成の版 | 0.x を含めて、全てメジャーを上げる |

2026-12-28 に、残っていた事項を決めた。

| 事項 | 決定 |
|---|---|
| 共有のランチャー | 直す。フックを起こせないことを利用者に知らせる、ホームに入れた Node.js をホームを開いたときも使う、守りの止めた文にプラグインの名前と直し方を付ける、記録の置き場所をモデルに渡さない、中身の無い入口を通さない、記録を探す時間を短くする、の 6 点。目印は、登録の引数でなく、入口の隣の一覧で渡す（設計書 6.4 節の書き方と違う。[contracts.md](contracts.md) の 5 章） |
| 作業 ID を採れない場所（Git の外、コミットの無いリポジトリ、ブランチの上にいない状態、Node.js 24 以上を使えない環境） | deep-test だけ止める。ほかは止めず、採番と進捗の記録をせずに続ける。続きと引き継ぎができないことは、先に伝える。作業先を尋ねられないとき（非対話など）は、その回だけの一時フォルダを使う（設計書 7.2 節と違う。手順は[共有の説明](../../sources/_shared/work/guide.md)の 6 節） |
| investigation が、作業領域が未除外のときに置く、自分の除外の設定 | 残す（設計書 7.1 節と違う） |
| 評価例を配らないことで弱まる、skill-router の言い換えへの推薦 | 今のまま |
| connector の `--private-pipe` | やめる。認証情報は、環境変数で渡す。値を使ってよいホストも、本人が組で設定する（ファイルの `domains` が担っていた照合の代わり） |
| deep-test の、Playwright MCP の登録の `--ignore-https-errors` | いつも付ける |
| 作り直しの中で見つけた、旧構成からの不具合 | 公開中の版（main の `plugins/`）では直さない。新構成の公開で届ける |

## 決まっていないこと

利用者本人が決める。決まるまでは、時期を過ぎても、案を既定として扱わない。

| 事項 | 決める時期 |
|---|---|
| main の旧構成の開発を止める時点 | 切替の前 |
| 事故対応の代行者と、代行者にマージを認めるか。事後の実測と脆弱性対応の期限、証跡の保存期間（SECURITY.md と台帳に書く） | 公開の前 |
| 掲載の条件で、導入経路を「機能ごとに GitHub の経路で 1 回以上」と数えてよいか（[試験計画](test-plan.md) の 4.1。設計書 8.3 節は、導入経路の全てを求める） | 最初の切替の前 |
| 実測の期限を過ぎた例外を、不合格にするか（今は、過ぎていることを知らせるだけ） | 公開の前 |
| Copilot CLI の実測の時期と、通知を届ける登録の形、`agents/` の扱い | 公開の前 |
