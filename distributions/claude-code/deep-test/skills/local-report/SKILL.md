---
name: local-report
description: 共通作業の inputs/<slug>/ にあるテストケース・実績 YAML・テキスト証跡を照合し、Markdown 報告書と次のテスト候補を生成する。「実績を検証」「手元のテキスト証跡で報告書を作成」「再テスト候補を提示」に使う。Use when reporting local test results. SKIP when running tests (orchestrator-test) or reporting workspace/deep-test runs (test-report).
compatibility: Node.js 24 以上、Git 2.25 以上、Python 3.11 以上と PyYAML、Bash 4 以上（作業用の Python 環境の準備）が要る。
---

# ローカル実績の検証と報告

## 責務

既存の実績を照合し、集計結果と次のテスト候補を同じ作業フォルダへ返す。

## 責務外

テスト実行、再試行、実績の修正、認証、外部接続、リリース可否や承認の判断。

## トリガー条件

対象タスクのローカル実績を検証し、報告書や再テスト候補を作るよう依頼されたとき。

## 前提

確認済みのローカル入力と進捗、Python 3.11 以上と PyYAML を用意した作業用の仮想環境。環境は [確認手順](../test-setup/references/setup-procedures.md) の第5章で照合する。

## 実行モード判定

既定は読み取りのみ。報告書の保存が依頼に含まれるときだけ `--apply` を指定する。

## 実行フロー

1. 共有入力は Markdown のみ対応する。Excel 指定時は未対応と説明して停止する。再開前に進捗に記録した実績の版と照合する。[入力と停止条件](../../references/local-report.md) と [作業 ID と進捗の手順](../../scripts/_shared/work/guide.md) を読み、対象のハーネス、指定タスク、進捗、実績の範囲を照合する。
2. [local_report.py](../../scripts/report/local_report.py) でプレビューし、実績と証跡の検査を通す。失敗時は停止する。
3. 依頼の範囲で保存する。生成したファイルの相対パス、総合判定、再テスト・要確認候補を返し、同じ進捗に記録する。

## 重要な制約

入力の書き換え、欠落情報の補完、機密情報の転記、結果の捏造を行わない。ほかのホストでの承認を再利用しない。

## 参照

- [共通手順](../../references/local-report.md)
- [作業 ID と進捗の手順](../../scripts/_shared/work/guide.md)
