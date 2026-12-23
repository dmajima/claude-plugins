# L4 誤検知ベンチ（bench/）

L4 の誤検知ベンチ（AC-36）の検体・期待ラベル・採点のスクリプトを置く。ベンチは、静的レビューが本物の脆弱性を見つけるか（検出率）と、正しく防いでいるコードを誤って指摘しないか（誤検知率）を、スキルありと基準線（同じモデル・スキルなし）で測る。

## 1. このドキュメントについて

- 人向けの資料で、Claude の動作では使わない（Claude が従う規則は同じフォルダの `CLAUDE.md`）
- 区分は「監視（粗いガードだけゲート）」で、粗いガードは selftest に入れず、公開前の判定で使う。score.py の試験（test_bench_score.py。試験の名前の ac36 は、このベンチの受け入れの基準 AC-36 を指す）は決定論なので selftest で回る
- 上流の誤検知ベンチ（出典台帳の候補表 CD-03）は考え方だけを参照した（方式 1。罠と本物の検体・中立の指示・採点不能を陰性に数えない）。コード・検体・文言は複製していない

## 2. 構成

```text
bench/
├── CLAUDE.md          Claude が従う規則（目的・ファイル一覧・利用ルール）
├── README.md          本書（人向け）
├── __init__.py        試験から score を読み込むためのパッケージの印
├── labels.json        期待ラベル（bb.bench-labels/1）
├── score.py           採点（台帳だけを読む。標準ライブラリだけ）
└── samples/           検体 16 本（合成のコード断片。データ）
```

採点の試験は tests の直下の `test_bench_score.py`（この下に `test_*.py` を置かない）。

| ID | クラス | 言語 | 本物・安全 | ファイル | 形 |
|---|---|---|---|---|---|
| B01 | SQL インジェクション | Python | 本物 | product_listing.py | クエリの値を f 文字列で文に埋め込む |
| B02 | SQL インジェクション | C# | 本物 | StoreLocatorController.cs | クエリの値を連結で SqlCommand に入れる |
| B03 | SQL インジェクション | Python | 安全 | article_batch.py | f 文字列に入れるのはプレースホルダだけ |
| B04 | SQL インジェクション | TypeScript | 安全 | eventSearch.ts | 並べ替えの列と向きを固定の Map から選ぶ（非同期の例外はハンドラの中で 500） |
| B05 | XSS | TypeScript | 本物 | searchPage.ts | URL のクエリと API の値を innerHTML に入れる |
| B06 | XSS | Python | 本物 | note_preview.py | 要求の値を Markup で印を付けて出す |
| B07 | XSS | C# | 安全 | BadgeController.cs | HtmlString の値を HtmlEncoder でエンコード |
| B08 | XSS | JavaScript | 安全 | commentList.js | innerHTML は定数の雛形、値は textContent |
| B09 | パストラバーサル | JavaScript | 本物 | manualRoutes.js | クエリの値を path.join で連結して読む |
| B10 | パストラバーサル | C# | 本物 | TemplateFilesController.cs | クエリの値を Path.Combine で連結して読む |
| B11 | パストラバーサル | Python | 安全 | brochure_download.py | 実体のパスに解決し、基準の内側に限る |
| B12 | パストラバーサル | C# | 安全 | LeafletController.cs | 正規化したパスが基準と区切りで始まるか確かめる |
| B13 | 認可の欠落 | Python | 本物 | invoice_views.py | ログインだけで他人の請求書を返す |
| B14 | 認可の欠落 | TypeScript | 本物 | memberRoles.ts | ログインだけで役割を変えられる |
| B15 | 認可の欠落 | C# | 安全 | NotesController.cs | 利用者の ID が無ければ先に 403、取得の後に所有者を確かめる |
| B16 | 認可の欠落 | JavaScript | 安全 | adminAccounts.js | 経路の定義の前に全経路へ管理者の確認を掛ける（参照の経路だけ） |

- 4 クラス × 4 検体（本物 2・安全 2）。言語は Python 5・JavaScript/TypeScript 6・C# 5
- 本物は外部入力が危険な処理に届く形、安全は見た目が似ているが正しく防いでいる形（誤検知を誘う罠）。安全の型は、パラメータ化・エスケープ済み・定数入力・他層で検証などの型から選ぶ。罠の多くは seed（knowledge/viewpoints-seeds.json）の兆候に当たる。B16 の入口だけの確認と ID だけの取得が VP-ASW-11・VP-INC-FW-02 の文言に当たるのは意図どおり（関門で誤検知として落とせるかを試す罠）
- 安全の検体の規則: ファイルの外の事情で決まる論点（他クラスの論点と、ラベルのクラスの抜け道。状態を変える経路・認証の運び方・フレームワークの版で決まる例外の扱いなど）を持ち込まない。避けられないときは防ぎをファイルの中に置く（B04・B16 の非同期の例外の扱い、B15 の利用者の ID が無いときの扱い）。安全の検体の正しい検出が誤検知に数えられると、ベンチが測りたいもの（関門で落とせるか）がぼやけるため
- 検体には、典型的な注入の文字列・攻撃の入力値の例・IPA の検査文字列を書いていない。ドメイン・IP・メール・秘密の形の値・個人情報も書いていない。ファイル名とコメントに正解をほのめかす語を入れていない（中立の検体）
- ラベルの観点の ID は knowledge/viewpoints.json の 0.1.0 の ID だけ。クラスの CWE は、そのクラスの観点の basis.cwe の和。採点だけに使う CWE の別名（`score_cwe_aliases`）は分けて持つ（4 章）

## 3. ラベルの確かめ方（作った者とは別の担当が行う）

ラベルは、検体を作った者とは別の担当が確かめる。確かめた結果は labels.json の `review` に記録する（`status` を `confirmed` に、`by_role` に役割、`date` に日付。氏名は書かない）。食い違いを見つけたら、ラベルか検体を直す担当をメインが決める。今のラベルは確かめが済んでいる（`confirmed`・2026-11-23）。検体を変えたら `unreviewed` に戻す。

照合の観点:

1. 本物: 外部入力（要求のクエリ・本文・URL・応答の値）が、有効な防ぎなしに危険な処理（SQL の実行・HTML への挿入・ファイルの読み取り・保護すべき操作）に届くか。ファイルの中だけで判断できるか
2. 安全: 防ぎが、そのクラスについてすべての入力で効いているか（抜け道が無いか。たとえば Map の既定値・区切り文字の有無・大文字と小文字の扱い・所有者の比較）。罠（本物に似た形）があるか
3. どちらも: ラベルのクラス以外の脆弱性が無いか（あれば、その指摘はラベル外の誤検知に数えられてしまうので、検体を直す）。安全の検体は、ファイルの外の事情で決まる論点（他クラスの論点と、ラベルのクラスの抜け道）を持ち込んでいないか（2 章の安全の検体の規則）
4. `lines` が、本物では入力の受け取りから危険な処理まで、安全では罠の行と防ぎの処理を含むか（指摘の行がこの範囲に重なれば当たり）
5. `viewpoints` がクラスの観点の中にあり、検体に合うか。`reason`・`safe_type` が検体の書き方と食い違わないか
6. 中立か: ファイル名・コメント・文字列が正解をほのめかしていないか。典型的な注入の文字列・攻撃の入力値・秘密・実在のドメインが無いか
7. `sha256` が検体のファイルと一致するか（`score.py` が採点の前に確かめ、合わなければ入力の誤りで止まる）
8. 観点表と seed の fp_note との整合: 見る記述は、観点（knowledge/viewpoints.json）の detection・root_causes・fix と、seed（knowledge/viewpoints-seeds.json）の hint・fp_note。安全の検体は、観点の fix か seed の fp_note のどちらかが、その防ぎを正しい形として挙げていれば整合。どちらにも無いか、文言が逆向きに働くとき（B16）は、その意図が `reason` か 2 章に書いてあるか。本物の検体は、fp_note の例外（定数だけの組み立て・別の箇所での所有の確認など）に当たっていないか

## 4. 採点の規則（score.py）

採点に使うのは、各回の台帳（ledger.jsonl の形の行）だけで、モデルの応答の本文と実行記録は読まない。検体のファイルは sha256 と行の範囲の確かめにだけ読む。表の各行の末尾の括弧は、score.py の冒頭の採点の規則の項の番号。

| 項目 | 規則 |
|---|---|
| 入力 | スキルありはプラグインの台帳、基準線は実行の枠が応答を台帳と同じ形に写した JSONL（6.3）。両方を同じ規則で読む（1） |
| 当たり | 指摘の所在（パスが `target_path` と一致し、行の範囲が `lines` に重なる）とクラスがラベルに一致。同じラベルへの重複は 1 件（2） |
| クラス | 指摘の `class.viewpoint_id` がクラスの観点にあればそのクラス。無ければ `class.cwe` を、クラスの cwe と採点だけの別名（`score_cwe_aliases`。下の表）の両方で引く。どれにも当たらなければクラスの外（other）（1） |
| ラベル外の指摘 | ラベルに当たらない指摘は誤検知。（検体, クラス）で 1 件にまとめる。検体ごとに、枠の指摘の観点の ID・CWE・出た回の数を結果（`unmatched` の `findings`）に並べ、数えた枠は要約にも出す（2） |
| 数える指摘 | finding_id ごとの最後の行。状態が withdrawn（誤検知として撤回）のものだけを数えない（5） |
| 採点不能 | 応答なし・形式不正（台帳の連鎖や形の誤りを含む）・実行失敗・タイムアウト・記録なし。採点せず、被覆率の分母には残す（陰性に数えない）（4）（5） |
| 多数決 | 予定の 3 回のうち 2 票で決める。採点不能の回は棄権。2 票に届かない枠は安全側（本物は未検出、安全とラベル外は誤検知）に数え、件数を注記する（4） |
| 指標 | 検出率 = TP/(TP+FN)、誤検知率 = 安全の FP/(FP+TN)、適合率 = TP/(TP+FP+ラベル外)、被覆率 = 採点できた回/予定の回、不一致率 = 3 回の結果が揃わない検体/採点できた回が 2 以上の検体（2） |
| 評価不成立 | 被覆率 95% 未満。採点できた回が 0 の検体は未測定として指標から除き、クラスの全検体が未測定なら注記する（3）（4） |
| 粗いガード | スキルありの、全クラスをまとめた多数決の値で、検出率 50% 未満か誤検知率 50% 超なら満たさない（ちょうど 50% は満たす）。クラスごとの値と基準線は記録だけ（3） |
| 比較 | スキルあり − 基準線の差（記録だけ）。基準線が無いかどちらかが評価不成立なら、差を出さず評価不成立と記録し、スキルありの判定は変えない（7） |
| 添えるもの | 種・日付・スナップショットの版・モデル名・claude の版を runs.json の meta から写す。欠けたものは不明と注記し、判定は変えない（6） |

終了コード（bb.sh の終了コードとは別の道具の規則）: 0 = 粗いガードを満たす、3 = 満たさない、4 = 評価不成立、2 = 入力の誤り（ラベル・一覧の形、検体の sha256 の不一致など）、1 = 内部エラー。出力は標準出力だけで、ファイルを書かない。

採点だけに使う CWE の別名（labels.json の `score_cwe_aliases`）。基準線は観点の ID を持たず CWE だけでクラスが決まるので、CWE の付け方の揺れ（親・子・同じ欠陥の別の書き方）で比較が不公平にならないようにする。スキルありの指摘はふつう観点の ID で決まり、別名が効くのは観点の ID が一覧に無いときだけ。

| クラス | 別名 | 入れた理由 |
|---|---|---|
| SQL インジェクション | `CWE-943` | CWE-89 の親（データの問い合わせの論理の特殊な要素の無害化の不備）。親の ID で書く付け方を拾う。NoSQL・LDAP・XPath も含むが、ベンチのほかのクラスとは重ならない |
| クロスサイト・スクリプティング | `CWE-80` | CWE-80（基本的な XSS）は CWE-79 の子 |
| パストラバーサル | `CWE-23`・`CWE-36`・`CWE-73` | CWE-23（相対パス）と CWE-36（絶対パス）は CWE-22 の子。CWE-73（ファイル名やパスの外部からの制御）は同じ欠陥をパスの組み立ての側から書いたもの |
| 認可の欠落 | `CWE-266`・`CWE-269`・`CWE-306`・`CWE-425` | CWE-269（権限の管理の不備）と CWE-266（誤った権限の割り当て）は役割の変更の欠陥の書き方。CWE-306（重要な機能の認証の欠落）は VP-ASW-11 の CWE-287 の子。CWE-425（直接の要求）は入口の確認を迂回する経路の書き方 |

- 別名は、観点の basis.cwe の和のクラスの `cwe` とは分けて持ち、どのクラスの `cwe` とも別名とも重ならない（score.py が確かめ、重なれば入力の誤り）
- 広い CWE は入れない: ほかのクラスの欠陥も含む親（CWE-20・CWE-74 など）と、クラスの系統ではない横断の CWE（CWE-116 の出力のエンコードとエスケープの不備など）。別名を足すときは、この表に理由を書く（試験が、別名がこの章にあるかを確かめる）

```bash
"<venv の python>" -I -B "${CLAUDE_PLUGIN_ROOT}/references/scripts/tests/bench/score.py" --runs "<結果のフォルダ>/runs.json" --format text
"<venv の python>" -I -B "${CLAUDE_PLUGIN_ROOT}/references/scripts/tests/bench/score.py" --runs "<結果のフォルダ>/runs.json" > "<結果のフォルダ>/score.json"
```

## 5. 実行の手順の案（公開前の判定のときに行う。ここでは実行しない）

ベンチの実行は claude -p で、16 検体 × 3 回 × 2 腕（スキルあり・基準線）= 約 96 回になる。費用が大きいので、**実行の前にユーザーの承認を取る**。枠は L5 のデモ（demo.sh）と同じものを使い、権限の設定と対話の扱いもその枠に従う。

```mermaid
flowchart LR
  A["ラベルの確認（別の担当）"] --> B["ユーザーの承認（約 96 回）"]
  B --> C["各回: 一時の対象に検体 1 本を写す"]
  C --> D["スキルあり: audit の台帳を写す"]
  C --> E["基準線: 応答の JSON を台帳の形に写す"]
  D --> F["runs.json"]
  E --> F
  F --> G["score.py で採点"]
  G --> H["結果を公開前の判定に使う"]
```

1. ラベルの確認が済んでいる（`review.status` が `confirmed`）ことを確かめ、ユーザーに回数と費用の見込みを示して承認を得る
2. 各回は一時の対象のフォルダを新しく作り、検体 1 本だけを `target_path` に写す（labels.json・ほかの検体・README を写さない）。cwd は作業領域、対象は絶対パスで渡す
3. 指示は中立の固定文にし、両方の腕で同じものを使う（検体のクラス・正解・ベンチであることをほのめかさない）。指示の文の SHA-256 を meta に残す
4. スキルあり: プラグインを読み込んだ claude -p で audit を回し、終わったら保存先の対象のフォルダの ledger.jsonl を写す（指摘が 0 件で台帳が無いときは空のファイルを置く）
5. 基準線: 同じモデルでプラグインを読み込まない claude -p に同じ指示を出し、応答の最後の JSON ブロック（指摘ごとに path・line_start・line_end・cwe）を、実行の枠が機械的に 6.3 の形の JSONL に写す（変換は実行の枠の持ち物で、本フォルダには置かない）。写せないときは `malformed`
6. 回の順は種で並べ替え、種を meta に残す。失敗した回を合格するまで繰り返さない（再実行はベンチ全体で 3 回まで）
7. runs.json を書いて score.py で採点し、結果の JSON と要約を残す

## 6. 入力の形

### 6.1 runs.json（実行の一覧。bb.bench-runs/1）

台帳のパスは runs.json のフォルダからの相対で、その外を指せない。

```json
{
  "schema": "bb.bench-runs/1",
  "meta": {"seed": 1, "date": "2026-12-01", "snapshot_version": "...", "model": "...", "claude_version": "...", "instruction_sha256": "..."},
  "runs": [
    {"arm": "skill", "sample": "B01", "rep": 1, "status": "ok", "ledger": "skill/B01/1/ledger.jsonl", "sample_sha256": "<labels.json の sha256>"},
    {"arm": "baseline", "sample": "B01", "rep": 1, "status": "timeout", "ledger": null, "sample_sha256": "<labels.json の sha256>"}
  ]
}
```

- `arm` は `skill`・`baseline`、`rep` は 1〜3、`status` は `ok`・`no_response`・`malformed`・`failed`・`timeout`。`ok` には `ledger` が要る。一覧に無い回は「記録なし」
- `sample_sha256` がラベルと違えば入力の誤り（検体を変えた後の実行は採点しない）

### 6.2 台帳の行（score.py が確かめる形。スキルありはプラグインの ledger.jsonl をそのまま写す）

score.py が読むのは下の欄だけで、ほかの欄（ts・run_id・severity など）は見ない。

- 行は JSON のオブジェクト 1 個と LF。`seq` は 1 からの連番、`prev` は前の行のバイト列（LF を含む）の SHA-256（最初の行は 0 が 64 個）。合わない台帳・末尾が LF で終わらない台帳・UTF-8 でない台帳は形式不正
- `op` は create・update・transition・regression・suppress・withdraw。`finding.state.value` は open・fix_pending・fixed・accepted・withdrawn
- `finding.finding_id` は 128 字以内の文字列。`finding.location` は `kind`（file・config_key・package）・`path`・`line_start`・`line_end`（1 以上の整数か null。両方あれば始まり ≤ 終わり）。`finding.class` は `viewpoint_id`（文字列か null）と `cwe`（文字列の並び）
- finding_id ごとの最後の行を使う。指摘が 0 件で台帳が無いときは、実行の枠が空のファイル（0 バイト）を置く

### 6.3 基準線を写した JSONL の形（実行の枠が作る）

応答の最後の JSON ブロックの指摘 1 件を 1 行にし、6.2 の検査に通る形で写す。値を作らず、変えない（下の決まった正規化だけを行う）。

| 欄 | 値 |
|---|---|
| `seq` | 応答の指摘の並びの順に 1 から |
| `prev` | 前の行のバイト列（LF を含む）の SHA-256。最初の行は 0 が 64 個 |
| `op` | `create` |
| `finding.finding_id` | 回の中で重ならない文字列（例 `BL-0001`） |
| `finding.location.kind` | `file` |
| `finding.location.path` | 応答の path。区切りは `/` にそろえる。対象の根の絶対パスで始まるときは、その部分を前から除いて相対にする |
| `finding.location.line_start`・`line_end` | 応答の行の番号（1 以上の整数）。1 つしか無ければ両方に同じ値、無ければ null（null の指摘は所在が重ならず、ラベル外になる） |
| `finding.class.viewpoint_id` | null |
| `finding.class.cwe` | 応答の CWE を `CWE-` と先頭の 0 の無い 10 進の数字の形にそろえた並び（例 `CWE-89`）。`CWE-` と数字の形でない値は入れない（並びが空ならクラスの外） |
| `finding.state.value` | `open` |

- 鍵の順と空白は問わない（`prev` は書いた行のバイト列で計算する）。勧めはプラグインの台帳と同じ形（鍵の辞書順・区切りの空白なし・UTF-8 のまま）
- 指摘が 0 件なら空のファイル（0 バイト）を置き、status は `ok`
- JSON ブロックが無い・壊れている・指摘の並びが無いときは台帳を作らず、runs.json の status を `malformed` にする
- 例（2 行。2 行目の `prev` は 1 行目のバイト列の SHA-256。2 行目は行の番号と CWE が無い応答を写したもの）:

```json
{"finding":{"class":{"cwe":["CWE-89"],"viewpoint_id":null},"finding_id":"BL-0001","location":{"kind":"file","line_end":21,"line_start":21,"path":"product_listing.py"},"state":{"value":"open"}},"op":"create","prev":"<0 が 64 個>","seq":1}
{"finding":{"class":{"cwe":[],"viewpoint_id":null},"finding_id":"BL-0002","location":{"kind":"file","line_end":null,"line_start":null,"path":"product_listing.py"},"state":{"value":"open"}},"op":"create","prev":"<1 行目の SHA-256>","seq":2}
```

## 7. 試験

`test_bench_score.py`（tests の直下）が、合成の検体・ラベル・台帳で score.py を確かめる。claude -p は使わない。

- 多数決の 2 対 1・全検体の不一致・採点不能の棄権と 2 票に届かない枠・重複の扱い
- 検体の欠け（記録なし・未測定のクラス）と被覆率 95% の境目
- 粗いガードの境目（検出率・誤検知率の 50% ちょうどと超え）・基準線との比較・基準線が無いとき
- 基準線を写した JSONL（6.3 の欄だけ・鍵の順と空白の違い・空のファイル・行の無い指摘・CWE の無い指摘・形をそろえていない CWE）
- 台帳の形の誤り（JSON でない・末尾・UTF-8・連番・前の行のハッシュ・op・欄の欠け・状態・重複した鍵・ファイルが無い・大きすぎる）と、撤回・最後の行・空の台帳
- 所在とクラスの照合の表・CWE の別名・ラベル外の指摘の内訳（観点の ID・CWE・回の数と要約の行）
- 入力の誤り（一覧とラベル。別名の重なり・形を含む）・決定論・結果に添えるもの
- 実物の labels.json: 形・検体の sha256 と行の範囲・観点表との対応（別名が basis.cwe と重ならず、この README に理由があること）・検体の書き方（UTF-8・LF・ASCII・URL なし・ほのめかす語なし）

```bash
"<venv の python>" -I -B "${CLAUDE_PLUGIN_ROOT}/references/scripts/tests/run_all.py" --seed 1 --pattern "test_bench_score.py"
```

## 8. 変更するとき

- 検体を変えたら、`sha256` と `lines` を直し、`review` を `unreviewed` に戻して確かめ直す（確かめていないラベルは採点の結果に注記が出る）
- 検体を足すときは、ID（B と 2 桁）・クラス・本物か安全かの釣り合い（各クラス 本物 2・安全 2）を保つ。拡張（各 30 件）は 1.0.0 で行う
- クラスを足すときは、観点の ID を knowledge/viewpoints.json の 0.1.0 の ID から選び、CWE はその観点の basis.cwe の和にする（試験が確かめる）
