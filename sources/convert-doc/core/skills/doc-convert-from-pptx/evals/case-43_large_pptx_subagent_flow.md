# Case 43: 大規模 PPTX（100 スライド超）でのサブエージェント並列分担フロー

## 入力

- 入力 PPTX: 120 スライド構成の有効な PPTX
- 出力 MD: `<セッション>/output.md`
- 文脈: ユーザの自然言語依頼「この大規模 PPTX を Markdown に変換して」（対話モード）

## 期待動作

1. SKILL.md の「サイズ別フロー選択」表に従い、スライド数 120 > 100 で **大規模** フローと判定
2. Phase 1: `convert_from_pptx.py <入力> <セッション>/output.md --per-slide-json <セッション>/workspace/json/ --compact-view <セッション>/workspace/views/ --json-only` を実行
3. 出力: `metadata.json` + `slide-001.json` 〜 `slide-120.json` + `slide-001.txt` 〜 `slide-120.txt` + 画像
4. 担当エージェントが `metadata.json` を読み込みスライド構成を把握
5. スライドを 4 範囲（1〜30 / 31〜60 / 61〜90 / 91〜120）に分割
6. 今回の委任が許可され並列起動できる条件で、サブエージェント 4 名を **並列起動** し、各エージェントに `workspace/views/slide-NN.txt` の担当範囲を読み込み + Markdown ブロック生成を委譲
7. 各サブエージェントは `workspace/parts/part-{range}.md` を出力
8. メインコンテキストが全 part を統合して最終 `output.md` に書き込み
9. Phase 3: `verify_md.py` で統合 MD を元 PPTX と機械的に突き合わせて検証
10. 終了コード: 0

委任できない場合も担当エージェントが 4 範囲を順に処理して同じ結果を得る。

## 期待出力

```
<セッション>/workspace/json/metadata.json
<セッション>/workspace/json/slide-001.json 〜 slide-120.json
<セッション>/workspace/views/slide-001.txt 〜 slide-120.txt
<セッション>/workspace/parts/part-1-30.md
<セッション>/workspace/parts/part-31-60.md
<セッション>/workspace/parts/part-61-90.md
<セッション>/workspace/parts/part-91-120.md
<セッション>/output.md（統合済み）
<セッション>/output_images/（共通画像）
<セッション>/coverage_report.json（Phase 3 結果）
```

## 分岐の根拠

`SKILL.md` の「サイズ別フロー選択」表:
```
| 大規模 | スライド数 100 超 | per-slide JSON + サブエージェント並列分担 | references/large-pptx-workflow.md 節 3 |
```

`references/large-pptx-workflow.md` 節 3 の手順:
- サブエージェントへの担当範囲分割
- Mermaid ID 衝突回避 (range prefix)
- 章番号は H3 以下に限定
- 統合 MD に対して Phase 3 検証

このケースは 担当エージェント側の **判断分岐** を検証する evals であり、Python スクリプト単体ではなく「スキルの使い方」レベルの動作確認に位置付けられる。

## 関連ケース

- [case-24_per_slide_json.md](case-24_per_slide_json.md): per-slide JSON の単体検証
- [case-57_compact_view.md](case-57_compact_view.md): compact-view の単体検証
- [case-25_verify_pass.md](case-25_verify_pass.md): Phase 3 検証の正常系
- [case-26_interactive_mode.md](case-26_interactive_mode.md): 対話モード
