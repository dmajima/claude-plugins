# audit-retest (skill)

anaguma の修正後の再確認（retest）で、対象の指摘の選択・静的の再検査・計画と承認・検証環境への動的な再現確認（GET・HEAD のみ）・版確認・回帰の判定を進める内部のスキルです。判定と記録と送信はスクリプト（bb.sh）が行い、このスキルはその封筒に従って命令を実行し、表示と承認の質問を受け渡します。

## このドキュメントについて

このファイルは **人間向けのリファレンス** です。Claude Code と Codex がスキルの動作中に参照することはありません。スキルの動作の本体は `SKILL.md` と `references/` を参照してください。

## 概要

- 対象: 自分または自社の資産の指摘（顧客の資産は静的の再検査だけ。本版は顧客と本番の環境に動的確認をしません）
- 送る先: 登録した動的環境のうち、ローカル（ループバック）と検証環境（staging）だけ。送るのは GET と HEAD だけで、状態を変える要求・ログイン・フォームの送信・負荷・総当たりは送りません
- 送る内容: 経路とパラメータは静的レビューの所見から、送る値は実行ごとの乱数からスクリプトが作ります。承認画面に要求ごとの経路・パラメータ・件数が出て、承認した計画だけが送られます
- 止め方: 停止ファイル（承認の後の画面に作り方が出ます）。Esc では実行中の送信が止まるとは限りません

## 導入手順

### 前提

- Claude Code がインストール済み
- anaguma プラグインがインストール済み（導入の手順はプラグインの README を参照）
- Codex ではこの版は開始の時に止まります（プラグインの README の F）。Codex でこのスキルを名指ししても、命令を実行せず、固定文 FT-SF3 の文だけを、名前とかぎ括弧を付けずに返します

### 起動方法

本スキルは `user-invocable: false` で、`/` の一覧に出ません。利用者が直接起動するものではなく、`/anaguma:retest` の入口（orchestrator-audit）が、開始と開始前の検査の後に Skill ツールで起動します。

## 使い方

このスキルは `user-invocable: false` で、`/` のメニューに出ません。利用者は入口のコマンドを使います。

| 目的 | コマンド |
|---|---|
| 指摘 1 件の再確認 | `/anaguma:retest <finding-id>` |
| 複数の指摘 | `/anaguma:retest ids=<ID,ID>` |
| ある報告の未解消すべて | `/anaguma:retest report=<報告 ID>` |
| 最新の報告の未解消すべて（対象を質問で選ぶ） | `/anaguma:retest` |
| 作業領域から起動して、対象のフォルダを指定する（推奨の起動） | `/anaguma:retest target="<対象の絶対パス>"` |
| 対象のフォルダと指摘を指定する | `/anaguma:retest target="<対象の絶対パス>" <finding-id>` |
| 非対話（静的の再検査だけ） | `/anaguma:retest <finding-id> --non-interactive` |

- `target=` は audit の `target=` と同じ扱いです。指摘 ID・`ids=`・`report=` と併せて使え、その対象の指摘から選びます。別の対象の指摘 ID・報告 ID を併せると、引数の誤り（ARG_INVALID）で止まります
- `target=` を省くと、指摘 ID か報告 ID の対象、どちらも無ければ作業ディレクトリの Git のルートが対象になります。作業ディレクトリから決めた対象に範囲が登録されていなければ、`target=` で対象を指定する手順が表示されます
- audit と違い、先頭に書いたパスは対象として読みません（retest の先頭の語は指摘 ID なので、指摘 ID の形の誤りで止まります）。対象は `target=` で書きます

入口の `anaguma:orchestrator-audit` が開始と開始前の検査を行ってから、このスキルを呼びます。

## 動作例

| 場面 | 流れ | 質問の回数 |
|---|---|---|
| 動的環境を登録済み・指摘 ID を指定 | 範囲の状態 → 対象の選択 → 静的の再検査 → 計画本文 → 計画の承認 → 停止ファイルの案内 → 送信と照合 → 版確認 → 回帰結果 | 1 回（承認の 1 問） |
| 引数なし（対象の変種あり） | 同じ。承認の質問が「再確認の対象」と「計画の承認」の 2 問になる | 1 回（2 問） |
| 初回・ローカル | 宛先の入力要求で登録（質問なし）→ 計画 → 承認（ローカルの申告を含む） | 1 回 |
| 初回・検証環境 | 宛先の入力要求 → 登録の質問 → 承諾の記録の入力要求 → 公開アドレスなら所有確認のトークンの配置 → 計画 → 承認 | 2 回（運用委託・SaaS などの層があれば 3 回） |
| 承認で「実施しない」 | 動的確認なし。静的の再検査で判定する | 1 回 |
| 登録済みの検証環境の承諾が無い | 承諾の記録の入力要求 → 計画 → 承認 | 1 回 |
| 非対話・顧客・本番相当・フック未確認（ローカル以外） | 動的確認なし（理由を「何が起きたか / 影響 / 次の手段」で表示）。静的の再検査で判定する | 0 回 |

回帰結果は「解消 / 未解消 / 一部解消 / 判定不能」です。判定不能は状態を進めず（修正確認待ちのまま）、理由が付きます。元の所見が動的確認で再現済みの指摘は、動的な再確認が済むまで「修正確認済み」になりません。

依存（部品）の版を上げた指摘は、この版では「判定不能」になります。再確認は公開の脆弱性情報へ照会しないので、上げた先の版が勧告に当たるかが分からないためです（上げた先が、侵害された版の一覧に当たる版なら、報告書にそう書きます。部品を外した場合は、解消と分かります）。もう一度 `/anaguma:audit` を実行し、上げた先の版に指摘が出ないことを確かめてください。

見つかった鍵・パスワードの失効と入れ替え、侵害された版を動かした環境の対応は、コードの外で行うので、再確認では済んだかが分かりません。報告書に、確かめていないと書きます。

## 動作要件

- 診断区間（診断の実行中だけ有効なフックの検査期間）の中で動きます。使う道具は Bash（bb.sh の命令だけ）・AskUserQuestion・Write（作業フォルダの inbox）・Skill（`anaguma:audit-scope` の動的環境の登録だけ）・Read・ToolSearch です
- 動的確認の送り先は、登録した動的環境（ローカル〔ループバック〕と検証環境）だけです。検証環境には承諾の記録が要り、公開アドレスの検証環境には所有確認のトークンの配置も要ります
- Python は bb.sh が作業フォルダに作る venv で動きます（標準ライブラリだけ。本スキルに追加の依存はありません）

## カスタマイズ・拡張

- 段の順・質問・送る値・判定はスクリプト（`references/scripts/` の ledger・scope・probe）が決めます。スキルの側で変えず、変えるときはスクリプトと試験（`references/scripts/tests/`）を同じコミットで直し、`references/procedures.md` と `evals/` を合わせます
- 動的確認のクラス（受動・能動・静的のみ）は、プラグインの `references/knowledge/dynamic-classes.json` が正本です
- 分岐を足したときは `evals/` にケースを足します

## 設計の決定

- description に利用者の発話の例を置きません。このスキルは入口のスキル（`anaguma:orchestrator-audit`）からだけ呼ばれる内部のスキルで、名指しの無い利用者の依頼で起動させないためです。拡張のレビューの規約（description に日本語の発話の例を 3 つ以上置く）から、意図して外しています。利用者の依頼は `/anaguma:retest` へ案内します
- `user-invocable: false` は `/` のメニューに出さないだけで、モデルの判断での呼び出しは止まりません。`disable-model-invocation` は入口のスキルからの呼び出しも塞ぐので付けません。そのため、起動の条件は description の書き方（発話の例を置かない・「Use only when」）で絞ります（拡張のレビューの規約には、ほかのスキルからだけ呼ぶスキルの例外の定めがありません）
- description は「Use only when …」で書き出します。拡張のレビューの規約の「Use when …」の形から意図して外しています（名指しの無い依頼と利用者の直接の依頼で起動させないための形で、skill-router の索引の「Use when」の抽出にも入りません）
- description に Claude Code のコマンドへの案内（`/anaguma:…` を案内）を書きません。Claude Code と Codex の両方で同じ description が読まれ、Codex にはこのプラグインのコマンドが無いためです。案内は SKILL.md の「このスキルを起動しないケース」に書いています

## ファイル構成

```text
audit-retest/
├── SKILL.md                 # スキルの定義（概要・トリガー・流れ）
├── README.md                # 本ファイル（人間向け）
├── references/
│   ├── procedures.md        # 段ごとの手順・封筒の扱い・戻し方
│   ├── probe.md             # probe の起動（B25・B26）・停止ファイル・承認画面
│   ├── rules.md             # 表示の規則・承認の質問の作法・依頼への対応
│   └── agent-roles.md       # エージェントの使用（使わない）
└── evals/
    ├── README.md
    ├── case-01_staging_active_finding_id.md
    ├── case-02_local_variants_no_args.md
    ├── case-03_first_retest_local_env.md
    ├── case-04_first_retest_staging_public.md
    ├── case-05_declined_static_only.md
    ├── case-06_non_interactive.md
    ├── case-07_customer_or_production.md
    ├── case-08_hook_not_confirmed.md
    ├── case-09_stop_file.md
    ├── case-10_breaker_and_edge.md
    ├── case-11_user_requests.md
    ├── case-12_scope_unregistered_stop.md
    ├── case-13_stop_file_during_probe.md
    ├── case-14_probe_timeout_mismatch.md
    ├── case-15_window_lost.md
    ├── case-16_local_without_hook.md
    ├── case-17_env_consent_missing.md
    └── case-18_zero_targets.md
```

## 関連スキル

| スキル | 関係 |
|-------|------|
| `anaguma:orchestrator-audit` | 入口。開始・開始前の検査の後にこのスキルを呼び、戻った後に報告書・事後の確認・終了を行う |
| `anaguma:audit-scope` | 動的環境の登録（宛先・登録の質問・関与する層・検証環境の承諾・所有確認のトークン）を引数 `env` で受け持つ |
| `anaguma:audit-report` | 回帰結果を含む報告書の生成 |
