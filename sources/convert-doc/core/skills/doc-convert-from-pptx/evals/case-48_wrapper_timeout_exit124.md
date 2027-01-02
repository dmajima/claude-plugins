# Case 48: ラッパーのタイムアウト発火と exit 124 返却

## 入力

- 入力 PPTX: 任意の有効な PPTX
- 出力 MD: `<セッション>/output.md`
- 起動: `bash run_via_job.sh -InputPath ... -OutputPath ... -PythonExe ... -TimeoutSec 1`
  - `TimeoutSec=1` で**意図的に**変換完了より短いタイムアウトを指定

## 期待動作

1. Bash で GNU `timeout` が使用可能であることを前提とする。利用できない環境のラッパーはタイムアウトを設定しない。
2. `timeout --foreground 1` で Python を起動し、処理が 1 秒で未完了となる入力を使用する。
3. ラッパーはタイムアウトを検出し、標準エラーに要因を出力して終了コード 124 を返す。

## 期待出力

- 標準エラー: `convert_from_pptx.py timed out after 1 sec`
- 標準出力: partial 出力（Python が途中まで吐いた行があれば。なければ空）
- 終了コード: **124**

## 分岐の根拠

`run_via_job.sh` は `timeout` の戻り値が 124 のときにメッセージと同じ終了コードを返す。

## 関連ケース

- [case-09_input_not_found.md](case-09_input_not_found.md): 通常エラー時の rc=1 返却
- [case-49_wrapper_no_python_exe_exit2.md](case-49_wrapper_no_python_exe_exit2.md): ラッパー固有の引数エラー
- [case-50_wrapper_extra_args_passthrough.md](case-50_wrapper_extra_args_passthrough.md): 追加オプション転送
