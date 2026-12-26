# 業務処理の比較試験

[対象一覧](cases.json)は809件。内訳は `component` 245件、`workflow` 25件、`pending` 539件で、議事録査読の4件は `pending` に含む。前の実行検査260件と `runnable: true` の10件は別集計にする。anaguma の評価例123件は、0.1.x の Codex が診断の開始で止まるため両ホストの比較に含めず、件数と一覧の指紋を別に固定する。対象は11プラグインで、session-usage は別の [利用状況試験](../validation/usage.mjs) に含め、両ホストの[個別導入試験](../native/individual.mjs)でも導入済みの実体から実行する。

ailead の case-02 と case-10 は HTTP 400 の `BAD_REQUEST` と従来の HTTP 200 のエラーで再抽出を検査する。case-12〜14 は JSON でない HTTP 400、拒否済みハッシュの再抽出、JS 取得の HTTP 500 で、不要な再送・成果物・診断への機密情報の混入がないことを確認する。複数の応答を試す場合も評価例ごとに1件として数える。

[追加の分岐例](branches.json)374件は入力と期待結果を個別に管理する。`node tests/parity/dispatch.mjs claude --branches` と `node tests/parity/dispatch.mjs codex --branches` で両ホストに入力が届いたかを確認する。業務判断と成果物の合格数には加えない。investigation の評価ケースもすべてここに含み、実モデルでの調査の結果は [調査の実モデル評価](../investigation/live/README.md)で別に測る。

文書分野のうち通常実行で `pending` となる33例は、[実モデルの追加試験](live/README.md)で別集計できる。課金を伴い得る実モデル呼び出しは通常実行から独立している。残る9本506件は[両ホストの実モデル試験](paired/README.md)で、共通の架空データに対する判断・模擬成果物と双方向の進捗を検証する。通常試験の pending 件数と別試験での測定件数は区別する。

## 検査の実行場所

[GitHub Actions](../../.github/workflows/plugin-checks.yml) は公開リポジトリの無料の標準ランナーに限定する。非公開・内部限定・公開状態が不明の場合は両ジョブを実行しない。課金対象のランナー、成果物のアップロード、共有キャッシュは使わない。

| 実行の契機 | 検査内容 |
|---|---|
| main 宛ての PR と main への push | Windows と Ubuntu でカタログ、版、Git 管理境界、フック、合成入力による回帰、採点器の反例を検査する |
| 手動実行 | 上記に加えて Ubuntu の isolated-cli で両 CLI の導入・起動、入力分岐、同梱処理を比較する。モデルの応答はループバックで模擬する |
| ローカル | [文書の実モデル試験](live/README.md)、[その他の実モデル試験](paired/README.md) と、実装担当から独立した [第三者レビュー](../../plugins/extension-toolkit/skills/extension-review/SKILL.md) を行う |

実モデルへの送信は、検証用の作業 ID と架空入力を確認してからローカルで明示的に実行する。GitHub Actions と `CI=true` または `CI=1` の環境では送信モードを拒否する。実モデルの料金・利用枠は GitHub Actions の無料利用とは別に扱う。実認証情報、実案件のデータ、査読記録をワークフローに渡さない。自動マージと自動公開は行わない。

project-harness の撮影（`mock-capture`）のうち、ブラウザを起動する回帰試験 [capture_network.py](../extra/capture_network.py) は GitHub Actions に入れない。撮影の `requirements.txt`・`browsers.json`・`capture.py`・`launch.mjs`・`run_via_job.sh` と、この回帰試験そのもののどれかを変えたときと公開前に、Windows と Linux で実行し、結果を `tests/extra/capture-regression.json` に記録する。CI は [capture-record.mjs](../extra/capture-record.mjs) でこの記録を照合する。実行方法はスクリプトの冒頭の説明を参照する。

## 前提

Node.js 24、Git、Bash、jq、Claude Code と Codex の CLI、作業用の `workspace/.venv` に Python 3.12 を用意する。Python の依存は [convert-doc の一覧](../../plugins/convert-doc/references/scripts/setup/requirements.txt)、python-docx 1.1.2、PyYAML 6.0.3、numpy 2.2.6、openpyxl 3.1.5。Python の入出力は UTF-8 とする。汎用アカウントの設定や認証情報は渡さない。検証用チェックアウトで動かす。

## 実行

リポジトリのルートから実行する。下記の `WORKSPACE` は試験専用タスクの `workspace` の絶対パス。Windows は仮想環境の `Scripts/python.exe` と Git Bash の実行ファイルを渡す。

```bash
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
node tests/business/run.mjs "$WORKSPACE/.venv/bin/python" /bin/bash --native
```

両ホストは専用の一時プロファイルに同じ配布物を各カタログから導入する。各プラグインのマニフェストを変更せずに検証する。試験対象外のプラグインは追加しない。新しい導入時依存や外部カタログの許可があれば、外部取得前に失敗させる。新規の `.agent/.local/work/biz-*` に合成入力・出力と一時設定を作る。実サービスへ送信しない。ブラウザが使える環境では、検証用の Chromium 実行ファイルの絶対パスを `DOCUMENTS_CHROMIUM` に設定して以下も実行する。

```bash
node tests/business/run.mjs "$WORKSPACE/.venv/bin/python" /bin/bash documents
```

Linux では Chromium のソケット名にも長さの制限があります。試験はブラウザを使う組ごとに `biz-*` 直下の短い独立 Git 作業領域を使い、その中の `tmp` に書き込みます。リポジトリ自体の絶対パスも短くしてください。コンテナで二重の隔離が使えない場合も、通常の試験は拒否を失敗として扱い、自動的に権限を変更しません。

- `--native` はローカルの固定応答を使って各 CLI のツールから試験を実行し、実際に返った結果の SHA-256 を検査する。モデルによる処理選択、自然文の質、本人の意思確認、外部システムの成否は評価しない。
- 省略時は実際の導入先から業務処理を直接実行する。ホスト内で Chromium が動かない場合は環境変数を設定せずに前者を実行し、ブラウザを使える隔離環境で後者を実行する。ホストの制限やユーザー設定を変更しない。
- 末尾に `coding`、`toolkit`、`documents`、`quality`、`services` の任意の組を指定するとその範囲だけ検査する。指定しなければ全組を実行する。

## 結果の読み方

成功時の `equivalence.json` は両ホストの観測結果の一致を検査した後に生成する。`versions` は各 CLI と配布物の版、`snapshot` は配布物と試験の指紋、`external` は旧形式との互換のための空配列で、試験時に依存の削除や代替は行わない。異常終了時に未完了の出力を成功として扱わない。

各行は評価 ID、予定区分、改行を LF にそろえた評価文書の SHA-256。評価文書を変えた場合、入力と期待結果に対して試験コードが正しいかを再確認して対象行を更新する。検査結果だけから予定区分を更新しない。

| 区分 | 解釈 |
|---|---|
| workflow | 合成入力でスクリプトを一連の出力または拒否まで実行。範囲は各行の scope に限定 |
| component | 業務の一部、結果保存や検査などを実行。残りの判断や操作は未計測 |
| pending | 対話・判断・実環境などを含み、通常実行の比較には含めない。実モデルの追加試験とは別集計 |
| no-browser / no-symlink | 該当機能がない環境の未計測。別環境での再検査対象 |

各試験が実際の期待結果を検査し、その後に両ホストの項目、区分、観測値を照合する。比較から除く値は各試験が指定する。例えば報告書の生成日時と一時作業パスを除く。文書は本文、構造、画面寸法等の試験対象を照合し、すべてのバイナリが同じになるとは限らない。`PASS` は対象行の検査結果であり、未計測分を含む全面的な同等性を保証しない。
