# case-68 `verify_md.py` コネクタ閾値 5 件境界値（条件 接続5本で辺なし）

## 入力

| パターン | PPTX コネクタ数 | MD Mermaid edges | 期待判定 |
|---|---|---|---|
| 35b | 5 | 0 | FAIL（5 以上 + edges=0、`failures` に追加）|

- オプション: `--report <セッション>/coverage_report.json --threshold 0.85`

## 期待動作

1. `verify` で PPTX のコネクタ数 (`begin` / `end` が両方設定済みのもの) と MD 内 Mermaid edges をカウント
2. 判定式 `pptx_conn_total >= 5 and mermaid_edge_total == 0` を評価
4. `5 >= 5 and 0 == 0` が True → `failures` に追加 → FAIL

## 期待出力

- `passed: false`、終了コード 1、`failures` に `"connectors: pptx=5 but no Mermaid edges in MD"` を含む

## 分岐の根拠

`verify_md.py:verify`:
```python
if pptx_conn_total >= 5 and mermaid_edge_total == 0:
    failures.append(f"connectors: pptx={pptx_conn_total} but no Mermaid edges in MD")
```

「コネクタが 5 件以上ある場合のみ Mermaid 化を要求する」設計の境界。コネクタが少ない PPTX で Mermaid 化が行われなくても FAIL にしない仕様。

## 関連ケース

- [case-25_verify_pass.md](case-25_verify_pass.md): 通常 PASS
- [case-05_flowchart_mermaid.md](case-05_flowchart_mermaid.md): フロー図 Mermaid 化の正常系
- [case-14_no_mermaid_flag.md](case-14_no_mermaid_flag.md): `--no-mermaid` 指定時の挙動
- [case-35 `verify_md.py` コネクタ閾値 5 件境界値（条件 接続4本）](case-35_verify_connector_threshold_5.md)
