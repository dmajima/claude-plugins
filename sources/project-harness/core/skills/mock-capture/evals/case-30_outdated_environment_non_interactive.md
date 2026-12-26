# Case 30: 撮影環境が古い定義で作られている（非対話）

## 入力

隔離した Git ルートの合成ファイルで再現し、利用者の案件と設定には触れない。外部には接続しない。

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「モックを撮影して」 |
| 引数 | `--project-root`、`--task 20261223_01_login`、`--screen S001_login` |
| フラグ | 非対話 |
| 既存状態 | 撮影環境はあるが、依存定義が更新されている（`verify` は `The environment is incomplete or made from another definition`） |

## 期待動作

### Phase 1: 停止
- 撮影の入口が終了コード 2 と理由を返す

### Phase 2: 撮影環境に手を付けない
- `teardown_venv.sh --apply` で撤去しない
- `setup_venv.sh --allow-download` で構築しない
- 理由と、作り直すには対話での撤去と構築の承認が要ることを報告して停止する

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | なし |
| 変更ファイル | `progress.md`。撮影環境と台帳は変えない |
| 外部への接続 | なし |
| 標準出力（要約） | 停止の理由 |
| 終了状態 | 停止（終了コード 2） |

## 分岐の根拠

作り直しは撤去と取得の承認が要り、非対話では得られない（[スキル定義](../SKILL.md)の実行モード判定、[環境の手順](../references/setup.md)の環境の確認）。

## 関連ケース

- [case-25](case-25_outdated_environment.md): 対話
- [case-05](case-05_setup_non_interactive.md): 非対話で撮影環境がない
- [case-29](case-29_teardown_non_interactive.md): 非対話の撤去の依頼
