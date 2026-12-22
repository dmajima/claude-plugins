# 文書処理の追加試験

[通常実行](../README.md)の documents 分野で保留となる33例を、同一の架空入力とリポジトリの共通スキルで比較する。両 CLI への送信は `--live` を指定したときだけ行う。モデルを利用できる環境で実施し、送信前に入力を確認する。試験側で金額や実行時間の上限を指定しない。各サービスの利用条件はそのまま適用される。

| グループ | バッチ | 評価例数 |
|---|---|---:|
| compose | compose-ailead、compose-local、compose-input | 9 |
| review | review-revisions、review-sources、review-gates | 11 |
| design | design-placement、design-selection | 13 |
| year | year-compose | 別枠。通常実行の年末例をモデルで生成 |
| exchange | exchange-review | 別枠。同じ試行の合格した年末2原稿の独立査読 |
| boundary | boundary-resume | 別枠。時間、取得元、非対話指定の回帰試験 |

## 1. 判断と原稿を記録する

Node.js 24、Git と各 CLI を使う。対象リポジトリに Git 除外済みの検証専用タスクを用意する。TASK は `YYYYMMDD_NN_name` 形式で `.agent/.local/work/TASK/progress.md` を持つ。試行名は英小文字で始める。リポジトリルートで、例の TASK と first を実際の値に置き換える。

```text
node tests/business/live/measure.mjs --prepare TASK year year-compose first
node tests/business/live/measure.mjs --live TASK year year-compose first claude
node tests/business/live/measure.mjs --live TASK year year-compose first codex
node tests/business/live/measure.mjs --verify TASK year year-compose first
```

グループ名とバッチ名を表に従って変更する。試験入力・開始時の引数・回答・終了記録・採点はタスク内の `workspace/remaining/試行名/バッチ名/` に保存する。実行済みのホストは上書きしない。再試験には別の試行名を使う。過去の入力での再採点には `--grade` を使える。現行の手順との一致を求めるときは `--verify` を使う。

モデルは読み込み済みの手順と合成資料だけを受け取り、実行コマンドや設定を渡さない。外部会議は記録済みの架空応答で、実際の取得や認可は行わない。返答の言い回しは変動するため、不一致時は現在のルール、原文、回答、検査条件の順に点検する。正規表現だけで意味全体の一致を保証しない。

## 2. 配布物で成果物を確かめる

通常実行で作った信頼できる検証専用の `biz-...` フォルダ名を RUN に指定する。Windows では作業専用の仮想環境の Python と Git Bash の実行ファイルの絶対パスを PY と BASH に渡す。UTF-8 設定を済ませた PowerShell の Start-Job 内で実行する。モデルの出力はデータとして扱い、シェルコマンドとして実行しない。

```text
node tests/business/live/outputs.mjs TASK RUN design PY BASH first
node tests/business/live/outputs.mjs TASK RUN compose PY BASH first
node tests/business/live/outputs.mjs TASK RUN handoff PY BASH first
```

- design は名前の衝突、承認、配置先を検査する。HTML の機能選択を調べるため、同梱2機能に試験用の目印を持つ3つ目の機能をコピー先で追加する。PowerPoint のテーマは実際のスライド内の色も調べる。
- compose は各モデルの構造化原稿5件を相手側の導入先で Markdown と Word に描画する。これは描画試験であり、利用者への出力承認とは独立している。
- handoff は年末原稿と相手側の査読を渡し、未査読・旧版を拒否してから出力し、進捗と Git 境界を確認する。別試行で同一の原稿を再査読した場合は最後に査読試行名を追加できる。design の追加引数は配置試行名。
- `render_edges.py RUN` は両導入先の出席者、日時、場所、次回予定の表示を比較する。`links.py RUN` はシンボリックリンクを作成可能な環境で両導入先の実スクリプトを用い、通常変換とリンク先の保全を確認する。どちらも作業専用の仮想環境を使う。
