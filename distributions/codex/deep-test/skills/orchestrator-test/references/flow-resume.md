# resume 復帰・実行コマンド集（orchestrator-test）

[flow.md](flow.md) の状態遷移とゲートに対応する再開判定と実行手順を定義する。

---

## 5. resume の途中復帰位置判定

resume 対象・run_id 引き継ぎ・複数中断時の整理の規約は `${PACKAGE_DIR}/references/retest-policy.md` 6 章が SSOT。オーケストレータは以下で復帰位置を決める。

### 5.1 判定手順

1. Phase 0 を実施する（target-slug 解決。resume でも省略しない）
2. 指定された作業 ID を[作業 ID と進捗の手順](../../../scripts/_shared/work/guide.md)の `resume` で開き、slug、実績相対リンクを `progress.md` で照合する。`summary` の`runs[]` から `status` が `in_progress` または `interrupted` の run を抽出する
3. 復帰位置を判定する:

| 状態 | 復帰位置 |
|------|---------|
| 中断 run が 1 件以上ある | 指定タスクの `progress.md` と run_id を照合し、現在の範囲に対する実行許可を再確認してから **Phase 5** を再開する。候補不明・不一致なら停止する。ほかの中断 run は変更しない |
| 中断 run がなく、approved ケースがある | 実行可能な状態のため、run-only 相当（Phase 4 から）を提案する |
| 中断 run がなく、test-cases.yaml が存在しない | resume 対象なし。フルフロー（Phase 2 から）を案内する |

4. 他の実行者が停止し、再開対象が一意と確認できた場合のみ `validate --run-id "{run_id}"` を実行する。終了値 0 と `ok=true` を確認し、`resumable_runs` フィールド（`{run_id, status, missing}` の構造化リスト）から当該 run の `missing` を resume scope として採用する。開始時の `scope_snapshot` がない場合、同じ ID での改訂・再承認、承認状態の変化、廃止などで照合できない場合は、環境起動や委譲の前に停止し、対象と理由を進捗に残す。記録漏れで既に副作用が発生した可能性がある場合は、証跡で実施状況を確認できるまで再実行しない。`finish-run` の仮実行や件数のみでの推定は行わない。
5. resume scope に Playwright 必要レベルが含まれる場合は **MCP ゲートを再判定**する（resume の主用途が MCP 未ロード停止からの復帰であるため必須）
6. `environment.yaml` が存在する場合は、まず 6 章 Phase 1.7 節と同形の parse 検証を行う（段 2 の parse 失敗は破損マニフェストの修復に限り再委譲 1 回〔resume では通常 provision を再委譲しない原則〔本節冒頭・Phase 1.7〕の例外〕 → それでも不能なら環境なし縮退・段 1 失敗/venv 不在は目視縮退。中断中に破損した `environment.yaml` を applicable 判定にそのまま用いないため）。parse 可能かつ `applicability: applicable` の場合は**環境を再確認**する: `docker compose -p {slug}-test ps --all` + health 再確認（`スキル: test-environment` の `action=status`）で健全なら**再利用**する（再 up 不要）。不健全なら今回の専有・対象・一時資源の削除許可を再照合したうえで `action=down` を委譲し、撤収成功と残存なしを確認してから起動許可を再照合して `action=up` を委譲する。不明・残存時は再起動せず実測状態と再開条件を引き継ぐ（呼出例は 6 章）。なお `-p` 単独の `ps` は簡易確認用であり、撤収の権威操作（down）は `environment.yaml` の `lifecycle` 記録（up と同一の `-f` 群 + `-p` の完全形）を用いる
7. **run_id は新規採番しない**。中断 run の run_id をそのまま実行スキルへ引き渡し、残ケースの record を追記する
8. 全ケース記録後に `finish-run` で `completed` に確定し、Phase 6 → Phase 7 へ進む

### 5.2 注意事項

- resume では `start-run` を実行しない（新規 run を作らない）
- 開始時の `sha256` がない場合や、同じ版のまま本文が変わった場合も照合不一致になる。開始時の記録は補完しない。
- 単独の CLI で `--allow-draft` を使い、下書きを含めて開始した run は `resumable_runs` に `draft_cases` が付く。記録済みの下書きしかない場合も、承認済みケースの通常の resume には含めない。環境起動や委譲を止め、下書きを含む実行として扱うことを明示する。
- 中断時点までの record 済み結果は永続化済みであり、再実行・再記録しない（重複 record は exit 2 で拒否される）
- 中断 run が MCP ゲート停止由来か（scope に Playwright 必要レベルが残っているか）を確認してから実行スキルを起動する
- 中断時に environment が `status.state: up` のまま残っている場合、down は自動実施されていない。`docker compose -p {slug}-test ps`（`-p` 単独は簡易確認用。down の完全形は 5.1 手順 6 の注記のとおり）で残存コンテナを確認し、resume するなら 5.1 手順 6 の環境再確認で再利用 / 作り直しを判定する。resume しない場合は `test-environment`（`action=down`）による手動 down を案内する

## 6. 実行コマンド集（Phase 別）

SKILL.md 実行フロー・`flow.md` 2.1 章「Phase 別の要点」に対応する実行コマンド・委譲の引数。`<venv>` はセッション作業領域の venv、`{base}` は data-locations.md の基準ディレクトリ。全委譲例には [state-handoff.md](state-handoff.md) の `task` と `progress-owner` を共通で付加する。`invoke(…)` の読み方は [実行環境と再開条件](../../../references/execution-context.md)、ホストごとのスキルの呼び方は [ホスト別の補足](../../../references/host.md) に従う。Python は `PYTHONUTF8=1` と `PYTHONIOENCODING=utf-8` を指定し、配布物に書き込まないように `-B` を付け、Unix では `<venv>/Scripts/python.exe` を `<venv>/bin/python` と読み替える。

### Phase 0: target-slug 解決 + init

1. 基準ディレクトリ `{base}` を解決する（`${PACKAGE_DIR}/references/data-locations.md` 1 章・4 章）
2. `data-locations.md` 4.2 に従い、環境専用の `workspace/` と一時出力だけの `playwright/` を除外し、対象の進捗または成果物を照合して候補を数える。resume は進捗と照合できた slug だけを使用する。新規開始時、既存 `{target-slug}/` があれば 対話で既存一覧 +「新規作成」を提示して選択させる。非対話時は唯一の既存 slug を採用（複数存在はエラー中断）
3. venv を準備する。再開時は進捗にある slug と実績が存在することを確認し、初期化しない。新規時は次のコマンドで初期化する。

   ```bash
   "<venv>/Scripts/python.exe" -B "${SKILL_DIR}/scripts/results/results_manager.py" init      --base "{base}" --target "{target-slug}"
   ```

4. 新規実行で既存実績がある場合は `summary` で未完了 run を確認する。1 件でもあれば解析・環境起動・ケース変更の前に停止し、再開方法を案内する。resume は 5.1 の手順 2 に戻る。報告のみの場合は実績を変更しない。

### Phase 1: setup 確認（必要時）

run を含むモードで実行環境が未検証の場合に起動する（`levels=` には依頼内容・既存ケースから見込んだテストレベルの CSV を渡す）:

```text
invoke(skill: "test-setup", args: "target={target-slug} base={base} levels={見込みレベルCSV}")
```

- レベル見込みが unit のみの場合、playwright チェックは not-checked となり MCP 登録に進まない（levels 未指定は全チェックになるため、見込みがあれば必ず渡す）

検出結果（MCP ロード状況・テストランナー・venv）を受領する。対象アプリへの到達可否は実行フェーズで判定する（execution-policy.md の条件付き動的検証）。新規に MCP 登録を行った場合は再起動ハンドオフ（`${PACKAGE_DIR}/references/playwright-mcp.md` 3 章）を出力して停止する。

### Phase 1.5: 解析（test-analyze）

フルフローで `test-setup`（Phase 1）後・`test-design`（Phase 2）前に起動する。対象ソースを read-only で静的に理解し、下流が消費する解析材料（`analysis.yaml` / `target-analysis.md`）を生成する:

```text
invoke(skill: "test-analyze", args: "target={target-slug} base={base} 対象説明={...} spec={仕様パス} diff={差分ref} --non-interactive")
```

- `spec=` / `diff=` は指定がある場合のみ付与する（未指定時は仕様乖離検出 / 変更影響分析をスキップ）。`--non-interactive`（モード指定）は非対話時のみ付与する
- 出力の `analysis.yaml`（機械可読・`${PACKAGE_DIR}/references/yaml-schema-analysis.md` 準拠）を Phase 2 の `test-design` が消費し、レベル / 技法 / 優先度 / ケースを決定する（材料の単方向消費）
- test-analyze は決定を行わず read-only の材料生成に徹する（逆呼び出し禁止・2 段委譲を厳守）。`test-fixture`（Phase 1.6）/ `test-environment`（Phase 1.7）も本材料を消費する（材料の単方向消費）

### Phase 1.6: フィクスチャ基盤（test-fixture・条件付き）

フルフローで `test-analyze`（Phase 1.5）の後・`test-design`（Phase 2）の前に、**fixture が有効な場合のみ**起動する（見込みレベルが unit のみ、または design-only / run-only / retest / report-only ではスキップ）。`analysis.yaml` を単方向消費し、再現可能な Playwright Test 基盤（`fixtures.yaml` + SUT テストコード）を生成 / 拡充する:

```text
invoke(skill: "test-fixture", args: "target={target-slug} base={base} project={SUT プロジェクトルート} 対象説明={...} --non-interactive")
```

- 材料 `analysis.yaml`（`{base}/{target-slug}/analysis.yaml`）は引数で渡さず、test-fixture が読み取り機能で解決する（非存在時は test-fixture 側で軽量補完する）
- 出力の `fixtures.yaml`（機械可読・`${PACKAGE_DIR}/references/playwright-test.md` 1 章準拠）を Phase 2 の `test-design` が消費し、各ケースの `fixtures:` と `automation: playwright-test` を決定する（材料の単方向消費）
- 起動されても fixture 対象なし（非 web・認証も外部依存もなし）と判断した場合は、SUT に何も書かず空の `fixtures.yaml`（`fixtures: []`）+ 理由を返して正常終了する（no-op。既存の探索的 MCP フローは Phase 1.5 → Phase 2 に直行する）
- test-fixture は SUT のテストディレクトリにのみ書き込む（プロダクションコード不変・逆呼び出し禁止・2 段委譲を厳守）

### Phase 1.7: 環境（test-environment・条件付き）

フルフローで `test-fixture`（Phase 1.6。スキップ時は `test-analyze`）の後・`test-design`（Phase 2）の前に、docker 資産が見込まれる場合のみ provision を委譲する（見込みレベルが unit のみ、または design-only / run-only / retest / report-only ではスキップ。run-only / retest / resume では provision 済み `environment.yaml` があれば up / down のライフサイクル呼出のみ行う）。SUT の docker 資産から非破壊でテスト用派生環境を生成する:

```text
invoke(skill: "test-environment", args: "target={target-slug} base={base} project={SUT プロジェクトルート} action=provision levels={見込みレベルCSV} --non-interactive")
```

- `--non-interactive`（モード指定）は非対話時のみ付与する（Phase 1.5 と同じ条件注記。オーケストレータの対話 / 非対話モードを test-environment へ伝播する。Phase 5 手順 0 の `action=up`・Phase 6 判定後の `action=down` の呼出でも同じ）
- 材料 `analysis.yaml`（`{base}/{target-slug}/analysis.yaml`）は引数で渡さず、test-environment が読み取り機能で解決する（非存在時は test-environment 側で軽量補完する）
- 出力の `environment.yaml`（機械可読・`${PACKAGE_DIR}/references/yaml-schema-environment.md` 準拠）と派生成果物（`environment/compose.test.yml`・`environment/.env.test`）を、Phase 2 の `test-design` が preconditions / 環境前提の材料に、Phase 5 のオーケストレータが `start-run --environment` の環境文字列の材料に消費する（材料の単方向消費）
- **受領後の parse 検証**: provision 受領後、`environment.yaml` が YAML として parse 可能であることを venv の Python で 2 段確認する（PyYAML は共通 requirements.txt に固定済み。確認するのは parse 可能性のみ・値の解釈やスキーマ妥当性の再判定はしない〔生成品質は test-environment の自己チェックの責務〕）:

  ```bash
  "<venv>/Scripts/python.exe" -B "${SKILL_DIR}/scripts/environment/check_manifest.py" "{base}/{target-slug}/environment.yaml"
  ```

  - **exit 0** は parse 成功。**exit 2（段 2 の parse 失敗）**: test-environment へ provision の再委譲を **1 回だけ** 試み（失敗内容を args の依頼文脈に含める）、再委譲の受領後は本検証を再適用する。それでも parse 失敗の場合は環境なし前提（従来フロー）へ縮退して続行する（フローを止めない。縮退した旨を進捗と報告材料に記録する）
  - **exit 1（PyYAML またはファイルを読み取れない）、venv 不在、その他の検証不能** は存在・可読性の目視確認に限定し、検証不能を記録する。再生成を繰り返さず、検証できていないマニフェストを環境操作に使わない。
- 起動されても docker 資産なし / docker 利用不可 / unit のみと判断した場合は、SUT に何も書かず no-op マニフェスト（`applicability: not-applicable | unavailable` + `reason`）を返して正常終了する（縮退はフローを止めない。ユーザーが起動済み URL を渡した場合は従来前提が常に優先）
- test-environment は SUT の docker 資産へ書き込まない（派生は deep-test データ領域のみ・逆呼び出し禁止・2 段委譲を厳守）
- up は Phase 5 手順 0（全ゲート通過後・`start-run` 直前）・down は Phase 6 判定後に、本節と同形のスキル呼び出し（`action=up` / `action=down`）で行う（呼出例は Phase 5 / Phase 6 の節）

### Phase 2: 設計

```text
invoke(skill: "test-design", args: "target={target-slug} base={base} 対象説明={...}")
```

出力: `{base}/{target-slug}/test-plan.md` と `test-cases.yaml`（全ケース `review_status: draft`）。

### Phase 3: 設計レビュー + 設計レビューゲート

```text
invoke(skill: "test-review", args: "context=design target={target-slug} base={base}")
```

- PASS → test-review が承認反映（`review_status: approved` 化）まで実施して返却する。承認確定時に、test-plan.md のスコープ外宣言（未検証領域・対象外レベルと理由）を `annotate --source test-plan` で**必ず登録**する（未登録時のみ。報告書の「所見・注記」へ機械出力され、Phase 7 での再登録は不要）。その後 Phase 4 へ進む:

  ```bash
  "<venv>/Scripts/python.exe" -B "${SKILL_DIR}/scripts/results/results_manager.py" annotate      --base "{base}" --target "{target-slug}" --source test-plan --text "スコープ外: {宣言内容}"
  ```

- NEEDS REVISION → 指摘リストを添えて test-design へ差し戻す修正ループ（上限 3 回）。超過時: 対話 = ユーザー判断（続行 / 中断 / 指摘許容）、非対話 = エラー中断（execution-policy.md 1.1）。指摘許容は承認の代わりにならない。注記と再レビューの手順は `flow.md` 4.1 に従う。

### Phase 4: run 対象確定とゲート

1. select で scope を機械的に確定する（LLM の判断で対象を確定しない）:

   ```bash
   "<venv>/Scripts/python.exe" -B "${SKILL_DIR}/scripts/results/results_manager.py" select      --base "{base}" --target "{target-slug}" --mode ng-only
   # フル/再テスト full → --mode full / 再テスト ids → --mode ids --ids "TC-FUNC-002,TC-SYS-001"
   ```

2. 承認済みケースゲート: 出力の `draft_cases` が空でなければ、先に test-review（設計文脈）を実施して approved 化してから進む（approved 化は test-review が実施）
3. 人間承認ゲート: 対話で「実行に進むか」を確認する。提示必須項目（ケース数 / 対象レベル / 想定所要時間 / 破壊的操作ケース数 = select の `destructive` 集計 / 手動実施ケース件数（select `details.automation` の機械集計））は execution-policy.md 1.3。非対話時も実行許可が必要。未確認なら停止
4. MCP ゲート: scope に Playwright 必要レベルが含まれる場合のみ、ツール検索機能で Playwright MCP のツール（`browser_*`）の実利用可否を判定する（playwright-mcp.md 4 章）。未ロード → 再起動ハンドオフを出力して停止（利用可を装った続行は禁止）。unit のみの scope は判定不要で通過

### Phase 5: 実行（レベル順逐次 → record → finish-run）

新規開始時は `summary` を再取得し、未完了 run があれば手順 0 の前に停止する。resume は 5 章で環境と実行許可を再確認し、既存の ID で手順 2 に進む。

0. **手順 0: environment up**（`environment.yaml` が `applicability: applicable` の場合のみ。全ゲート通過後・`start-run` 直前）。失敗は縮退であり、ユーザー起動 URL があれば従来どおり続行し、なければ該当レベルは実行時 skipped の材料とする（フローは止めない）:

   ```text
   invoke(skill: "test-environment", args: "target={target-slug} base={base} action=up --non-interactive")
   ```

   `--non-interactive`（モード指定）は非対話時のみ付与する（Phase 1.7 と同じ条件注記）

   up 完了後の endpoints（base URL）・project 名（`{slug}-test`）は `environment.yaml` から読み、`--environment` の環境文字列と実行スキルへ渡す対象アプリ情報に用いる

0.5. **手順 0.5: 手動手順書の一括生成**（**非対話時のみ**。scope に `automation: manual-assist` / `exploratory` のケース〔select 出力の `details.automation` で判別〕を含む場合のみ。`start-run` 直前）。`generate_manual_sheet.py` で scope 内の手動系ケースの手順書（exploratory はチャーターシート様式）を一括生成する:

   ```bash
   "<venv>/Scripts/python.exe" -B "${SKILL_DIR}/scripts/manual/generate_manual_sheet.py"      --cases "{base}/{target-slug}/test-cases.yaml"      --ids "TC-FUNC-010,TC-UAT-006"      --out "{base}/{target-slug}/manual/manual-sheet_{yyyyMMdd-HHmmss}.md"      --target "{target-slug}"
   ```

   `--ids` には scope 内の手動系ケース ID の CSV を渡す（`--automation` は既定 both = manual-assist / exploratory の両方が対象。exit code: 0 = 成功〔stdout に生成パスを 1 行出力〕/ 2 = 対象なし / 1 = エラー / 64 = 引数不正）。成功時は標準出力の実際の生成パス（同名時は連番付き）を手順 2 の委譲の引数 `manual-sheet={path}` として実行スキルへ引き渡す（実行スキルは skipped の reason に転記する）。**exit 非 0 はフェイルオープン**とし、`manual-sheet=` を付与せず従来どおり理由のみの skipped で続行する（フローは止めない。規範は `${PACKAGE_DIR}/references/manual-execution.md` 7 章）。対話時は本手順を実施せず、手動ケース到達時に実行スキルが `manual-execution.md`（提示 3 要素・聴取・エビデンス受領）に従いユーザーへ確認する。ユーザーが「後で実施」を選択した場合のみ、オーケストレータが本コマンドと同型のオンデマンド生成（`--ids` に当該ケースのみ指定）で同じ縮退（skipped + reason に手順書パス）を行う

1. 新規開始時のみ、承認済みの mode と scope を渡す。

   ```bash
   "<venv>/Scripts/python.exe" -B "${SKILL_DIR}/scripts/results/results_manager.py" start-run      --base "{base}" --target "{target-slug}" --mode full      --scope "TC-UNIT-001,TC-FUNC-001,TC-FUNC-002"      --environment "Windows 11 / Chromium headless / https://localhost:5001（build 1.4.2）"
   ```

   終了値と stdout の JSON 全体を受け取る。exit 0、`ok=true`、`mode` と `scope_size` の一致、`active_runs_warning=[]`、新しい `run_id` を確認する。未完了 run があれば exit 2、`ok=false`、`run_id=null`、`active_runs_warning` に既存 ID 一覧が返り、採番されない。ロック競合（exit 3）・その他の異常時も再送や実行委譲をせず、実績と進捗を照合する。

   親が[作業 ID と進捗の手順](../../../scripts/_shared/work/guide.md)の `update` で、`target-slug`、`run_id`、`workspace/deep-test/<slug>/test-results.yaml` への相対リンクと進行中の状態を 1 回の更新に記録する（`--done` に `target-slug` と `run_id`、`--artifact` に実績 YAML を渡す）。`ok` が `true` で返ってから、この ID を `run_id` に設定し手順 2 に進む。`PROGRESS_CONFLICT`・`PROGRESS_LOCKED` で書けなかったときは新規採番せず[再開規約](../../../references/retest-policy.md)に従う。中断・完了時も同じ組の状態を追記する。
   `--environment` の環境文字列は自由文字列のまま、`environment.yaml` がある場合（applicable・up 済み）は project 名（`{slug}-test`）・`endpoints[]` の base URL・イメージ情報から組み立てる（例: `"compose project {slug}-test / Chromium headless / http://127.0.0.1:18080（web: nginx:1.27）"`）。無ければ従来どおり実行環境の実情を記録する。

2. scope をレベル別にグループ化し、レベル→実行スキル対応（test-levels.md）に従ってレベル順にスキルを起動する（並列起動禁止）:

   ```text
   invoke(skill: "test-run-unit",       args: "target={target-slug} base={base} run-id={run_id} cases=TC-UNIT-001")
   # 完了後に次レベル:
   invoke(skill: "test-run-functional", args: "target={target-slug} base={base} run-id={run_id} cases=TC-FUNC-001,TC-FUNC-002")
   ```

   各レベルの実行完了時（当該レベル全ケースの record 完了後）、簡潔な進捗サマリ（レベル名・実行件数・pass / fail 内訳）を出力してから次レベルの実行スキルを起動する

   レベル内の `cases=` は**自動実行ケース群（`automation: playwright` / `playwright-test` / `test-framework` / `api`）→ 手動実施ケース群（`manual-assist` / `exploratory`）の順**に並べて渡す（対話の分断を防ぎ、人間の拘束を後半へ集約する。実行スキルは受領順に処理する）。手動系ケースを含むレベルへの委譲では、非対話・手順書生成成功時のみ args に `manual-sheet={path}`（手順 0.5 の生成パス）を付与する（対話時は付与しない。`state-handoff.md` 1 章）

3. 実行スキルの中間結果 JSON（execution-policy.md 4 章）を受領し、results[] の要素を 1 件ずつ `--result-json -`（標準入力）で record する。中間結果 JSON の完全な構造は execution-policy.md 4 章・yaml-schema-results.md 参照:

   ```bash
   echo '{"case_id":"TC-FUNC-001","case_revision":1,"status":"pass","executed_by":"playwright-mcp","duration_sec":12.4,"actual":"ダッシュボードへ遷移した","evidence":["evidence/{run_id}/TC-FUNC-001/03_dashboard.png"],"defect":null}' \
     | "<venv>/Scripts/python.exe" -B "${SKILL_DIR}/scripts/results/results_manager.py" record      --base "{base}" --target "{target-slug}" --run-id "$run_id" --result-json -
   ```

   `record` または `finish-run` で `scope_snapshot_mismatch` が出た場合は、以降の委譲と再記録を保留する。開始時の版と現行の定義、結果の版を照合し、[再開規約](../../../references/retest-policy.md) 6 章に従う。結果の版を付け替えない。fail の defect 3 点セットなどの不足で `record` が exit 2 を返した場合のみ、stderr の欠落フィールドを添えて当該実行スキルへ追加取得を指示し、充足後に再 record する（evidence-policy.md 2 章）。
4. 全レベル完了後に run を確定する:

   ```bash
   "<venv>/Scripts/python.exe" -B "${SKILL_DIR}/scripts/results/results_manager.py" finish-run      --base "{base}" --target "{target-slug}" --run-id "$run_id"
   ```

   欠落ケースが stdout に出力された場合（status=interrupted）は原因を確認する。探索開始時の「中止」は自動再試行せず、`interrupted` のまま対象 ID と再開手段を案内する（`manual-execution.md` 3 章）。それ以外は続行可能で実行許可がある場合のみ、該当ケースを実行・record して再度 finish-run する

### Phase 6: 結果レビュー

```text
invoke(skill: "test-review", args: "context=results target={target-slug} base={base} run-id={run_id}")
```

- PASS → 結果レビューの報告書注記事項（fail の原因分類・ユーザー影響所見など、実績の変更を伴わない総括的な所見）を `annotate --source test-review/results` で**必ず登録**する（Phase 3 のスコープ外宣言 annotate と対称。未登録時のみ）。登録した注記は報告書の「所見・注記」へ機械出力され、Phase 7 での再登録は不要。その後 Phase 7 へ進む:

  ```bash
  "<venv>/Scripts/python.exe" -B "${SKILL_DIR}/scripts/results/results_manager.py" annotate      --base "{base}" --target "{target-slug}" --source test-review/results --text "原因分類・ユーザー影響所見: {総括内容}"
  ```

- performance 実行時に test-environment / 実行スキルから環境免責注記（コンテナ派生環境での計測であり本番構成の性能を代表しない）が返却されている場合は、上記と同様に `annotate`（`--source` は `test-environment` 等の出所）で所見・注記へ登録する（未登録時のみ。報告書へ機械出力される）

- NEEDS REVISION（再現手順不備・severity 不当等）の場合の遡行は `flow.md` 4.2 に従い、追加 run では必ず Phase 4 の対象確定・許可照合から再開する（上限 3 回。分析・所見レベルの指摘も annotate --source test-review/results で登録する）。

- `environment.yaml` が `status.state: up` の場合は、許可済みの ids 再実行（4.2）が続く間は環境を維持する。PASS または上限到達後の指摘許容で Phase 7 へ進む場合は、許可範囲を確認して次の手順で撤収する。

  ```text
  invoke(skill: "test-environment", args: "target={target-slug} base={base} action=down run-id={run_id} --non-interactive")
  ```

  `--non-interactive`（モード指定）は非対話時のみ付与する（Phase 1.7 と同じ条件注記）

### Phase 7: 報告

スコープ外宣言の annotate は Phase 3 PASS（承認確定）時に登録済みのため、本フェーズでは繰り返さない。report-only 起動でスコープ外宣言が未登録の場合のみ、Phase 3 と同じ `annotate --source test-plan` を最終バリデーション前に実行する。

1. 最終バリデーション（違反があれば報告書生成へ進まず `flow.md` 4.3 に従う。確定済み run の欠落を自動再実行で補わない）:

   ```bash
   "<venv>/Scripts/python.exe" -B "${SKILL_DIR}/scripts/results/results_manager.py" validate      --base "{base}" --target "{target-slug}"
   ```

2. `invoke(skill: "test-report", args: "target={target-slug} base={base}")` を起動する。報告形式（Excel / Markdown）の選択は test-report が対話で行う（非対話時の既定は Markdown）。報告書はセッション作業領域直下に出力される
