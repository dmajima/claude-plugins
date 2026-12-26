# environment-setup-toolkit

プラグインの Python スクリプトを動かすための仮想環境を、作業フォルダの中に用意するスキル。

## このドキュメントについて

人向けの説明。AI エージェントは、スキルの実行のときにこの README を参照しない。

## 導入と起動

[プラグインの README](../../README.md) の導入手順に従う。スキルの呼び方はホストごとに違い、[ホスト別の補足](../../references/host.md) にまとめてある。

## 使い方

| 依頼の例 | 操作 | 行うこと |
|---|---|---|
| 「レビューに使う Python 環境を作って」 | `setup` | 無ければ作り、依存を入れる。あれば残す |
| 「今の環境で足りているか見て」 | `check` | 版と依存の差を調べる。何も変えない |
| 「この作業の環境を片付けて」 | `teardown` | 消す対象を示し、承認の後に消す |
| 「古い環境を作り直して」 | `refresh` | 承認の後に、消してから作り直す |

操作と引数を直接書くこともできる。例: `setup --work-dir .agent/.local/work/20261226_01_レビュー/workspace --min-python-version 3.11`

## 環境の場所と扱い

- 場所は `.agent/.local/work/<作業 ID>/workspace/.venv`。同じ作業を別のホストで続けるときも、同じ環境を使う。
- `.agent/.local/` が Git の除外の設定に入っていなければ、`.gitignore` に 1 行足すかを尋ねる。断っても作業は続く。
- 作ったプラグインの印が付いた環境だけを扱う。ほかの環境は使わず、消さない。
- 作業が終わっても環境は残る。要らなくなったら、片付けを頼む。
- 別の OS では使い回せない。

## 動作要件

Node.js 24 以上、Git、Bash、venv を含む Python 3.11 以上。Windows の Bash は Git Bash を使う。依存の取得には通信が要る。

## 詳しい資料

- [引数と操作の手順](references/procedures.md)
- [環境の配置と保護](references/python-venv.md)
