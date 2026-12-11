# Evals: ailead

このディレクトリは `ailead` スキルの動作分岐の期待挙動を例示する。

## ケース一覧

| ケース | 内容 | 主な分岐根拠 |
|-------|-----|-------------|
| case-01 | 共有リンクからデータ取得成功（認証確認 → fetch_share.py → 文字起こし・要約・参加者・HLS URL 報告） | 正常系 — 共有リンク有効・データ取得成功 |
| case-02 | ハッシュ期限切れ（API が既知ハッシュを拒否（HTTP 400 + `BAD_REQUEST` 等）→ JS チャンクから operationHash を再抽出して取得に成功） | 異常系 — ハッシュ期限切れ |
| case-03 | 共有リンクの有効期限切れ（共有ページが HTTP 404 を返却 → 再共有を案内して停止） | 異常系 — リンク期限切れ |
| case-04 | ailead URL がユーザ入力に含まれない（URL 提供を依頼して停止） | エラー系 — 入力不足 |
| case-05 | 文字起こしデータが空（API 成功だが transcript が空配列 → 「文字起こしなし」を報告） | 異常系 — データ欠損 |
| case-06 | パスワード保護された共有リンク（認証エラー → パスワード確認を案内） | エラー系 — アクセス制限 |
| case-07 | ailead 以外の不正 URL（URL パターン不一致 → 非対応を案内して停止） | エラー系 — 入力不正 |
| case-08 | callSummary が null（AI要約未生成 → 正常系として処理続行、topicCount: 0） | 異常系 — データ欠損（部分成功） |
| case-09 | transcripts が時刻順でない（ソートして正規化 → 正常出力） | 異常系 — データ整合（自動補正） |
| case-10 | 全 known hash 失敗 + JS チャンク再抽出も失敗（operationHash 取得不能 → exit 1） | エラー系 — ハッシュ全滅 |
| case-11 | サブエージェント経由の取得（Agent() 起動 → Skill 実行 → 出力ディレクトリへコピー → マニフェスト返却） | 呼び出し方式 = `Agent()`（subagent-protocol.md） |
| case-12 | 既知ハッシュでの呼び出しが通信エラー等で失敗（タイムアウト・JSON でない HTTP 400 等 → `ERROR: GraphQL query failed` を出して exit 1。再抽出には進まない） | エラー系 — 通信エラー・想定外の応答 |
| case-13 | 再抽出したハッシュが拒否済みの既知ハッシュと同じ（同じ値で再送せず exit 1。失効以外の原因を報告） | エラー系 — 失効以外の理由での拒否 |
| case-14 | 再抽出のための JS チャンクの取得に失敗（HTTP エラー・タイムアウト・上限超過 → `ERROR: Failed to fetch JS chunk` を出して exit 1） | エラー系 — 通信エラー（再抽出の経路） |

## 実行確認方法

各ケースの「入力」セクションのフレーズで Claude Code を起動し、「期待動作」「期待出力」と一致することを目視確認する。

- 各ケースは外部 API（ailead 共有リンク）への実アクセスを前提とするため、`run_evals.py` による自動実行の対象外とする（runnable フロントマターなし）
- 正常系ケース（case-01）の確認は、有効な共有リンクに対して行うこと
- エラー系ケースは意図的に不正な入力・期限切れリンクで確認する
- 実サーバで再現できない分岐（case-10・case-12〜case-14）は、下記の「オフライン検証」で確認する

## demo.sh（構造検証）

`demo.sh` は外部 API を一切呼ばない読み取り専用の構造検証スクリプト。SKILL.md の存在・frontmatter（`name: ailead`）・参照 references / scripts ファイルの存在・evals ケースファイルの存在を確認する。

```bash
# 計画のみ表示（副作用ゼロ; 既定）
bash demo.sh

# 検証を実行（読み取り専用チェックのみ）
bash demo.sh --no-whatif
```

## オフライン検証（verify_offline.py）

`references/scripts/evals/verify_offline.py` は、`fetch_share.py` を外部通信なしで下表のシナリオに通し、期待どおりに動くかを判定する検証スクリプト。`requests.get` / `requests.post` をモックに差し替え、ソケットの接続と名前解決（DNS 照会）も禁止した状態で実行する。`fetch_share.py` を変更したときは必ず実行する。

```bash
# スキルのディレクトリ（SKILL.md のあるディレクトリ）で実行する。<venv-python> はプラグイン共通 venv の python
"<venv-python>" references/scripts/evals/verify_offline.py --script references/scripts/fetch/fetch_share.py
```

- すべて期待どおりなら終了コード 0。結果は Markdown の表として標準出力に出る
- `--baseline <修正前の fetch_share.py>` を加えると修正前の結果を並べて表示し、変更していない経路のシナリオでは出力が修正前と一致することも判定する
- 検証対象を読み込んでも、スキル内に `__pycache__` は作られない
- venv は `${CLAUDE_PLUGIN_ROOT}/references/scripts/setup/setup_venv.sh` で構築する（`references/setup.md`）

| 分類 | シナリオ | 対応するケース |
|---|---|---|
| A 成功系・従来の経路 | S01〜S07 | case-02（S01〜S03） |
| B 既知ハッシュでの呼び出しの失敗 | S08〜S19・S39〜S43・S47 | case-12 |
| C 再抽出しない GraphQL エラー | S20〜S25・S44〜S46 | なし |
| D 再抽出の経路 | S26〜S36 | case-10（S26〜S28）・case-14（S29〜S31）・case-13（S32）・case-12（S34〜S36、再抽出後の呼び出し） |
| E 変更していない経路の回帰 | S37〜S38 | case-03（S37）・case-07（S38） |
