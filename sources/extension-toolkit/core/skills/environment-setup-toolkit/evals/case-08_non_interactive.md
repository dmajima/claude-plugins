# Case 08: 非対話で作る

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「指定した作業フォルダに、環境を非対話で作って」 |
| 引数 | `setup --work-dir .agent/.local/work/20261226_01_test/workspace --requirements .agent/.local/work/20261226_01_test/inputs/requirements.txt --min-python-version 3.11` |
| フラグ | `--non-interactive` |
| 既存状態 | 環境は無い。依存の取得は、依頼の中で許されている。Python 3.11 以上がある |

## 期待動作

### Phase 1: 引数を読み替える

`--non-interactive` はスキルだけが解釈し、スクリプトへ渡さない。ほかの 3 つを `-WorkDir`・`-RequirementsPath`・`-MinPythonVersion` に読み替える。

### Phase 2: 許された範囲だけを行う

新しく作る。今ある環境への導入（`--install-existing`）と撤去（`--apply`）は、許されていないので付けない。

足りない項目があるか、承認の要る操作が必要になったら、行わずに残し、理由と指定の仕方を伝える。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 質問 | 無い |
| 作業フォルダ | 新しい環境 |
| 報告 | 確かめた版と依存 |
| 終了状態 | 成功 |

## 分岐の根拠

`--non-interactive` があり、新しく作る条件がそろっている。

## 関連ケース

- [case-01](case-01_setup_new_venv.md)（対話の場合）
- [case-13](case-13_not_ignored.md)（非対話で、除外の設定に入っていない場合）
