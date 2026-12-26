# 性能計測手順（test-run-performance 固有）

`test-run-performance` が単一セッション応答時間計測と条件付き多重負荷を実行する際の固有手順。
実行共通規範・エビデンス要件・データ配置・severity 判定・中間結果フォーマットは重複記載せず、`${PACKAGE_DIR}/references/` の各 SSOT を参照する（本ファイルは性能計測特有のフローと算出のみを扱う）。

---

## 1. 計測の第一線: 単一セッション応答時間

最初に Playwright MCP の利用可否を確認する。未ロードなら単一計測・多重負荷とも実行せず、対象ごとに skipped と理由を返す。負荷ツールの検出結果を待たず、外部ツールに切り替えない。

未実施時の `executed_by` には実行を妨げた段階の担当を記す。MCP 未ロードで停止した場合は全件 `playwright-mcp`。MCP 確認後に API の負荷ツールが未検出なら、その多重負荷ケースだけ `api` とする。いずれも status は skipped、実測値を入れず reason に未実施理由を明記する。

性能ケースの計測対象は「対象操作 1 回あたりの応答時間」である。以下 2 系統の値を取得する。

| 系統 | 取得方法 | 主な用途 |
|------|---------|---------|
| 操作所要時間 | `browser_navigate` / 操作前後の経過時間 | 画面遷移・操作応答の体感時間 |
| ブラウザ内部メトリクス | `browser_evaluate` で Navigation Timing API / Performance API を読む | TTFB・DOMContentLoaded・load・LCP 等の内訳 |

### 1.1 メトリクス取得コード（browser_evaluate で実行する JavaScript）

対象ページへ遷移し描画安定後（`browser_wait_for` で主要要素の出現を待機）、`browser_evaluate` で以下の JavaScript を実行しメトリクスを取得する。

[計測関数 navigation.js](../scripts/metrics/navigation.js) の内容を関数として渡し、完了を待つ。LCP はブラウザーが提供した直近の観測値を採用し、取得できない指標は `null` のまま記録する。

- API 応答時間そのものを計りたいケースでは、`browser_network_requests` で対象リクエストの所要時間を取得する（該当エンドポイントの request/response タイミング）
- LCP は計測タイミングに依存するため、主要コンテンツ描画完了を待ってから取得する。取得できない場合は `null` とし、応答時間の主判定は TTFB / load / 操作所要時間で行う
- 単位は本手順ではミリ秒（ms）で取得し、閾値（秒指定が多い）と比較する際に単位を揃える（秒換算する場合は `/1000`）

### 1.2 計測の前処理（計測条件の統一）

- ケースの preconditions に宣言された計測条件（キャッシュ有無・ログイン状態・データ量）を満たす（`${PACKAGE_DIR}/references/execution-policy.md` 5 章）
- キャッシュ影響を排除する指定があるケースでは、初回アクセスと再アクセスを区別して計測する（どちらを閾値対象とするかはケース定義に従う）
- 計測中は他の実行スキルを動かさない（逐次起動が前提。`execution-policy.md` 3 章）

## 2. 複数回計測と中央値採用

実行環境の負荷変動で単発計測はぶれるため、**同一計測を既定 3 回繰り返し中央値を採用**する。

```mermaid
flowchart TD
    A[計測対象操作] --> B[1 回目 計測]
    B --> C[2 回目 計測]
    C --> D[3 回目 計測]
    D --> E[各回の主指標値を配列化]
    E --> F[昇順ソートし中央値を採用]
    F --> G[中央値を実測値 measured_value とする]
```

- 回数は既定 3 回。ケースに計測回数の指定がある場合はそれに従う（奇数回を推奨。偶数回時は中央 2 値の平均）
- **中央値**（median）を採用し、外れ値の影響を受ける平均値は主判定に使わない（参考として各回の値・平均・最小/最大を生データに残す）
- 主指標（閾値と比較する値）はケース定義に従う（例: 「画面表示 3 秒以内」なら load または操作所要時間、「API 応答 500ms 以内」なら該当リクエストの応答時間）
- 3 回の値が大きくばらつく（例: 最大が中央値の 2 倍超）場合は、その旨を actual に記録する（環境要因の可能性を残す）

## 3. 閾値判定と severity

### 3.1 pass / fail 判定

| 条件 | 判定 |
|------|------|
| 実測値（中央値）≦ 閾値 | `pass`（results[].extras に measured_value / threshold を記録し、actual に実測値・閾値・計測回数を記述） |
| 実測値（中央値）> 閾値 | `fail`（results[].extras に measured_value / threshold を記録。fail 時は defect.extras への併記も従来互換として任意） |
| 応答不能・タイムアウト（計測不能） | 業務継続不能なら `fail`（severity は 3.2 の critical 行）。ハングで計測自体が完了しない場合は `blocked` + reason（タイムアウト）とし切り分けを actual に記す |

- 閾値・単位はケースの expected / `data` から取得する。単位を実測値と揃えてから比較する

### 3.2 severity（severity-policy.md 4.1 のバンドに従う）

閾値超過は fail とし、severity は**閾値超過率**と業務影響で判定する。判定基準の SSOT は `${PACKAGE_DIR}/references/severity-policy.md` 4.1（本ファイルには複製しない）。超過率の算出のみ示す。

```
超過率 = （実測値 − 閾値）÷ 閾値
```

- 実測値・閾値は results[].extras に記録し、超過率・（補正した場合は理由）は defect に記録する（severity-policy.md 4.1 の 1 段階補正を行った場合は理由必須。fail 時に実測値・閾値を defect.extras へ併記するのは従来互換として任意）

## 4. 条件付き多重負荷（外部負荷ツール検出時のみ）

多重同時負荷・スループット計測は、外部負荷ツールを**プロジェクト環境で検出した場合のみ**実行する（`${PACKAGE_DIR}/references/test-levels.md` 7 章）。

### 4.1 負荷ツールの検出

Bash で代表的な負荷ツールの有無を確認する（検出できたツールのみ利用する）。

```bash
# 検出のみ（存在すればパスを表示、無ければ空）。実行はしない
for t in k6 ab wrk locust hey vegeta; do
  p="$(command -v "$t" 2>/dev/null)"
  [ -n "$p" ] && echo "FOUND: $t -> $p"
done
```

| 検出結果 | 動作 |
|---------|------|
| いずれかを検出 | 検出したツールで多重負荷計測を実行する（下記 4.2） |
| いずれも未検出 | 多重負荷ケースを `skipped` + reason（負荷ツール未検出）で返す。**単一セッション応答時間計測は実施する** |

### 4.2 多重負荷計測の実行（検出時）

- ケース定義の並列数・継続時間・シナリオ（対象 URL・リクエスト）に従って負荷ツールを実行する
- 取得指標: スループット（req/s）・エラー率・応答時間のパーセンタイル（p50 / p95 等）
- 実行ログ・集計結果を JSON / テキストで evidence/ へ保存する
- ケース単位で `executed_by` を記録する。外部負荷ツールで API を測定したケースは `api`、Playwright で単一セッションの応答を測定したケースは `playwright-mcp`。同じ run でも区別する。負荷ツール名と実測条件は actual に記す。

### 4.3 スコープ境界の遵守

- 多重負荷を実施しても、それは**専用負荷試験（キャパシティプランニング・ソーク・スパイク）の代替ではない**。この免責を逸脱した「性能保証」の表現を actual / defect に書かない（test-levels.md 7 章。報告書側の免責記載は report-format.md）

## 5. エビデンス

| エビデンス | 内容 | 取得タイミング |
|-----------|------|--------------|
| 計測値生データ（JSON） | 各回のメトリクス・中央値・平均・最小/最大・閾値・判定 | 計測完了直後 |
| スクリーンショット | 計測対象画面の表示（描画完了時） | 各計測ステップ直後 |
| 多重負荷ログ（検出時） | 負荷ツールの実行ログ・集計結果 | 負荷計測完了時 |

- すべてステップ実行直後に `evidence/{run_id}/{case_id}/` へ move する（`${PACKAGE_DIR}/references/data-locations.md` 5 章）
- 計測値生データはケースの再検証・監査のため必ず保存する（数値だけを actual に書いて生データを捨てない）

## 6. 達成チェックリスト（返却前）

```
[ ] 単一セッション応答時間を既定 3 回計測し、中央値を実測値 measured_value として採用している
[ ] 閾値と実測値（中央値）を比較して pass / fail を判定している
[ ] pass / fail を問わず results[] 直下の extras.measured_value / extras.threshold を記録している（fail 時の defect.extras 併記は従来互換）
[ ] severity を severity-policy.md 4.1 のバンド（超過率）で判定している（補正時は理由を記録）
[ ] 負荷ツールを Bash で検出し、未検出時は多重負荷ケースを skipped + reason で返している
[ ] 単一セッション応答時間計測は負荷ツール未検出でも実施している
[ ] 多重負荷を「専用負荷試験の代替」と表現していない
[ ] 計測値の生データ（JSON）を evidence/ に保存・move 済み
[ ] 探索開始時の「中止」を除き、scope の全ケースに 1 エントリを返している（skipped/blocked は reason 付き）
[ ] executed_by / duration_sec / evidence を各エントリに埋めている
[ ] test-results.yaml を直接編集していない（返却のみ）
```

## 7. 関連 references

| 参照先 | 内容 |
|-------|------|
| `${PACKAGE_DIR}/references/test-levels.md` | performance の定義・入口/出口基準・スコープ境界（7 章） |
| `${PACKAGE_DIR}/references/severity-policy.md` | 4.1 性能テストの severity 判定（閾値超過率バンド） |
| `${PACKAGE_DIR}/references/execution-policy.md` | 中間結果返却フォーマット（4 章）・タイムアウト・テストデータ分離・条件付き動的検証 |
| `${PACKAGE_DIR}/references/playwright-mcp.md` | browser_evaluate / browser_network_requests・条件待機・エビデンス出力 |
| `${PACKAGE_DIR}/references/evidence-policy.md` | fail 時 defect 3 点セット・エビデンス要件 |
| `${PACKAGE_DIR}/references/data-locations.md` | エビデンス移送（5 章）・パス規約 |
| `${PACKAGE_DIR}/references/yaml-schema-results.md` | results / defect / extras（measured_value / threshold） |
