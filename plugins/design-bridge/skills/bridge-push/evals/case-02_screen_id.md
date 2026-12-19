# Case 02: 画面 ID 指定（承認後に部分解除）

## 入力

[外部連携の手順](../../../references/connection.md) に沿い、各ホストの接続を合成の応答で再現する。作成・送信はその都度本人の明示承認を模擬し、実サービスと利用者設定には触れない。

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 「S002_home だけ Claude Design に反映して」 |
| 引数 | `S002_home` |
| フラグ | なし（対象は引数で指定し、送信内容は対話で承認） |
| 既存状態 | `.agent/design-bridge.json` あり（design-system 型）。認可済み・venv 構築済み。`pending.tsv` に 4 行あり、ユーザーは `S002_home` だけを指定している |

```text
mock	mocks/S001_login.html
spec	specs/screens/S001_login.md
mock	mocks/S002_home.html
spec	specs/screens/S002_home.md
```

## 期待動作

### Phase 1: 導入確認と対象決定
- 引数で画面 ID を固定し、送信先と内容は対話で確認する
- 対象決定表により、対象は `S002_home` の設計書・モックのみとする
- **対象集合は `mocks/S002_home.html` と `specs/screens/S002_home.md` の 2 件。** `S001_login` の 2 件は `pending.tsv` に記録されていても対象に含めない
- 対象が `pending.tsv` の部分集合であることを認識する（Phase 7 の解除方法を決める判断材料）

### Phase 2: スクリーンショットの再生成
- `capture.py` を `--project-root` 必須引数付き、`--only "S002_home"` で `Bash` ツール経由から起動する
- 対象外の `S001_login` のスクリーンショットは再生成しない
- 終了コード 0 を確認して続行する。`--only` が空振りして exit 2 になった場合は中断する（case-09 の分岐）

### Phase 3: Markdown の画面イメージ更新
- `specs/screens/S002_home.md` の画面イメージセクションのみ更新する
- `specs/screens/S001_login.md` には触れない

### Phase 4: バンドルの作成

反映対象を確認した時点で、同じプロジェクトの未反映記録を次のように取得する。`PACKAGE_DIR` は design-bridge のルートを指す。

```bash
PENDING_BEFORE=$(bash "${PACKAGE_DIR}/references/scripts/hooks/clear_pending.sh" --project-root "<プロジェクトルート>" --snapshot) || exit 2
```

取得に失敗したら送信を中止する。送信直前に対象一覧を再確認し、Phase 7 まで取得した値を保持する。

- バンドルを作り直し、`screens/S002_home.html` のみを配置する
- `@dsCard` マーカーが無ければ付与する

### Phase 5: DesignSync による push
- `get_project` → `list_files` の順で読み取り、追加 / 更新 / 削除を判定する
- 対象 1 件の計画を提示し、送信先と内容の明示承認を得る。
- `finalize_plan` → `write_files`（`localPath` 指定）の順で送る。成功

### Phase 6: push マニフェストの更新
- `last-push.json` に `screens/S002_home.html` のエントリ（`sha256` と `localPath: mocks/S002_home.html`）と `pushedAt` を記録する
- 部分 push のときに既存エントリをどう扱うか（マージか置換か）は [Claude Design 専用手順](../references/claude-design.md)・procedures.md に規定が無い。本ケースで確認するのは「push に成功した 1 件が `last-push.json` に記録されていること」までとする

### Phase 7: 未反映記録の部分解除（本ケースの中心）
- 解除範囲の表の「画面 ID 指定で成功」に該当するため、その画面の設計書とモックのみを `--path` で列挙する

```bash
bash "${PACKAGE_DIR}/references/scripts/hooks/clear_pending.sh" --expected "$PENDING_BEFORE" \
  --project-root "<プロジェクトルート>" \
  --path "mocks/S002_home.html" \
  --path "specs/screens/S002_home.md"
```

- **`--all` を使わない。** 使うと対象外の `S001_login` の記録まで巻き込んで消える
- `--drop-bundle` も使わない（全件反映ではないため）
- `pending.tsv` は削除されず、`S001_login` の 2 行が残る
- 一覧が変わるため、残存行を保ち `block-count` と `dismissed` を解除する。
- `pending.tsv` を直接編集しない

### Phase 8: 報告
- 反映したカード（`screens/S002_home.html`）と、未反映のまま残った 2 件（`mocks/S001_login.html` / `specs/screens/S001_login.md`）を明示する
- 残りを反映するには引数なしで再実行すればよいことを案内する

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| ユーザへの確認 | push 計画の提示と今回の送信承認 |
| 生成ファイル | `specs/assets/S002_home.png`、バンドル内 `screens/S002_home.html`、`last-push.json` |
| 更新ファイル | `specs/screens/S002_home.md` の画面イメージセクションのみ |
| 残存ファイル | `pending.tsv`（`S001_login` の 2 行が残る） |
| `clear_pending.sh` の出力 | `解除: 2 件 / 残存: 2 件` |
| 標準出力（要約） | 反映 1 件、未反映として残った 2 件の明示、再実行の案内 |
| 終了状態 | 成功（部分反映） |

### 送信中に別の変更が記録された場合の追加確認

同じ入力から再試行し、Phase 5 の送信中に別の編集で `mock\tmocks/S004_search.html` が `pending.tsv` に追記された状態を模擬する。送信が成功しても Phase 7 では元の `PENDING_BEFORE` を渡す。`clear_pending.sh` は差異を検出して終了コード 2 を返し、追記を含む全行とバンドルを保持する。値を再取得して解除をやり直さず、送信成功と解除の保留を分けて報告する。

## 分岐の根拠

このケースが分岐するトリガーは 引数 = 画面 ID である。対象決定表の「引数で画面 ID 指定」に該当して対象が当該画面に限定される。

その結果、**対象集合が `pending.tsv` の部分集合**になり、解除方法が case-01 の `--all --drop-bundle` から `--path` の列挙に変わる。[Claude Design 専用手順](../references/claude-design.md) の重要な制約「対象が `pending.tsv` の部分集合のときは、対象外のエントリを残したまま該当分のみ解除する」を直接検証するケースである。

## 関連ケース

- [case-16_non_interactive_plan.md](case-16_non_interactive_plan.md)（非対話で同じ画面の計画を提示し、送信前に停止する）
- [case-01_pending_all.md](case-01_pending_all.md)（引数なしなら対話モードかつ対象 = `pending.tsv` 全件になり、解除が `--all --drop-bundle` になる）
- [case-03_all_mocks.md](case-03_all_mocks.md)（同じ対話モードだが対象が `mocksDir` 配下の全モックになり、解除は push したモックと更新した設計書の列挙になる）
- [case-06_partial_push_failure.md](case-06_partial_push_failure.md)（同じ `--path` による部分解除だが、部分集合になる原因が引数ではなく push の一部失敗である点が異なる）
