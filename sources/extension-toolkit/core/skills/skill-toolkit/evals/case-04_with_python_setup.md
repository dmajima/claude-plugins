# Case 04: Python を使うスキル

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`dev-toolkit` に、Python で集計するスキル `data-analyzer` を作って」 |
| 引数 | `data-analyzer --python` |
| フラグ | なし |
| 既存状態 | 新構成の `dev-toolkit`。`core/scripts/setup/` に環境の 1 組があり、`requirements.txt` に `openpyxl==3.1.2` がある |

## 期待動作

### Phase 1: 依存を尋ねる

[case-01](case-01_new_skill_interactive.md) の質問に加えて、要るパッケージと版を尋ねる。

### Phase 2: 置き場を分ける

スキルだけが使うスクリプトは `core/skills/data-analyzer/scripts/<業務>/` に置く。依存は、プラグイン直下の `core/scripts/setup/requirements.txt` に足す。スキルの下に、`requirements.txt` や環境を作るスクリプトを置かない。

### Phase 3: 版が食い違う場合

| 状態 | 動作 |
|---|---|
| 同じ版が既にある | 足さない |
| 別の版がある | 新しい版に合わせる、今の版を残す、依存を見直す、から選んでもらう。今の版を使うほかのスキルも示す |
| 非対話で、別の版がある | 今の版を残し、食い違いを未解決として伝える。解決したとは書かない |

### Phase 4: 手順に書く

環境の作成と撤去は `environment-setup-toolkit` に任せることを、手順に書く。`compatibility` に Python の最低版を書き、`adapter.json` の `runtimes` は `plugin-toolkit` の手順で合わせる。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変わるファイル | `core/skills/data-analyzer/`、`core/scripts/setup/requirements.txt`、アダプター、版、配布物、対応表、台帳 |
| 報告 | 足した依存、環境の作り方の担当、検査の結果 |
| 終了状態 | 完了。スキルの下に置くと `LAYOUT_SCRIPTS` で不合格になる |

## 分岐の根拠

同梱のスクリプトが Python を使う。

## 関連ケース

- [case-01](case-01_new_skill_interactive.md)（スクリプトを使わない場合）
