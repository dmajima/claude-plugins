# Case 03: `--all` 指定（全モック対象・リモート余剰ファイルの削除確認）

## 入力

[外部連携の手順](../../../references/connection.md) に沿い、各ホストの接続を合成の応答で再現する。作成・送信はその都度本人の明示承認を模擬し、実サービスと利用者設定には触れない。

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 「全部まとめて Claude Design に反映して」 |
| 引数 | `--all` |
| フラグ | `--all`（対象は引数で指定し、送信内容は対話で承認） |
| 既存状態 | `.agent/design-bridge.json` あり（design-system 型）。認可済み・venv 構築済み。`mocksDir` に `_tokens.html` `_layout.html` `S001_login.html` `S002_home.html` の 4 件。`specsDir` に `S001_login.md` `S002_home.md` `S003_report.md`（`S003_report` にはモックがまだ無い）。リモートには加えて `screens/S900_old.html`（`last-push.json` に記録なし）と `screens/S003_report.html`（`last-push.json` に記録あり・ローカルのモックは削除済み）が存在する。`list_files` はこの 2 件に加えてディレクトリ名 `foundations` `screens` と、Claude Design 側が生成する `_ds_manifest.json` も同じ配列で返す。`pending.tsv` は次の 3 行 |

```text
mock	mocks/S001_login.html
spec	specs/screens/S001_login.md
spec	specs/screens/S003_report.md
```

## 期待動作

### Phase 1: 導入確認と対象決定
- `--all` が指定されているため、対象決定表により `mocksDir` 配下の全モック 4 件を対象とする
- `pending.tsv` の内容は対象決定に使わない（空であっても `--all` では空振り終了しない）
- **対象集合はモック 4 件と、Phase 3 で画面イメージを更新する設計書のみ。** `specs/screens/S003_report.md` は対応モックが無く push 対象にもならないため、対象集合に含めない

### Phase 2: スクリーンショットの再生成
- `capture.py` を `--only` なしで `Bash` ツール経由から起動し、`--skip-partials` を付けて部品（`_tokens.html` / `_layout.html`）を撮影対象から外す

```bash
".agent/.local/plugins/design-bridge/.venv/Scripts/python.exe" \
  "${PACKAGE_DIR}/skills/bridge-push/references/scripts/screenshot/capture.py" \
  --project-root "<プロジェクトルート>" \
  --mocks-dir "mocks" \
  --out-dir "specs/assets" \
  --width 1280 --height 800 \
  --skip-partials
```

- `S001_login.png` と `S002_home.png` が生成される。終了コード 0 を確認して続行する
- `--skip-partials` はスクリーンショットの対象だけを絞るものであり、Phase 4 のバンドル対象は絞らない

### Phase 3: Markdown の画面イメージ更新
- モックとスクリーンショットが揃っている `specs/screens/S001_login.md` と `specs/screens/S002_home.md` の画面イメージセクションを更新する
- `specs/screens/S003_report.md` は対応モックが無いため更新しない（存在しない画像を参照させない）

### Phase 4: バンドルの作成

反映対象を確認した時点で、同じプロジェクトの未反映記録を次のように取得する。`PACKAGE_DIR` は design-bridge のルートを指す。

```bash
PENDING_BEFORE=$(bash "${PACKAGE_DIR}/references/scripts/hooks/clear_pending.sh" --project-root "<プロジェクトルート>" --snapshot) || exit 2
```

取得に失敗したら送信を中止する。送信直前に対象一覧を再確認し、Phase 7 まで取得した値を保持する。

- バンドルを作り直す
- アンダースコア始まりの `_tokens.html` `_layout.html` を `foundations/` へ、それ以外を `screens/` へ配置する

```text
bundle/
├─ foundations/
│  ├─ _tokens.html
│  └─ _layout.html
└─ screens/
   ├─ S001_login.html
   └─ S002_home.html
```

- 各 HTML の先頭行に `@dsCard` マーカーが無ければ付与する（`foundations/` 側は `group="Foundations"`、`screens/` 側は `group="画面"`）

### Phase 5: DesignSync による push と削除確認
- `get_project` で `type` が `PROJECT_TYPE_DESIGN_SYSTEM` であることを確認する
- `list_files` の戻り値を正規化する。`foundations` と `screens` は他のエントリが `<entry>/` で始まるため **ディレクトリとして除外する**。これを怠ると実在しないパスを削除しようとする
- 正規化後の一覧とバンドルを突き合わせ、追加 / 更新 / 削除候補 / 別経路を判定する
- `screens/S003_report.html` は `last-push.json` に記録があり、バンドルに無い。**削除候補** として検出し、ローカルで意図的に消したものか判断できないため **削除してよいかを必ずユーザーに確認する**
- 本ケースではユーザーが削除を承認しなかったものとし、`deletes` から除外して `writes` のみで計画を確定する
- `screens/S900_old.html` と `_ds_manifest.json` は `last-push.json` に記録が無い。**削除候補に入れない**（自分が送っていないものを消す根拠が無く、後者は Claude Design 側のアプリ生成物である）。別経路で置かれたものとして報告に留め、上書き前に `bridge-status` または `bridge-pull` での確認をユーザーへ提案する
- `finalize_plan`（`writes` / 空の `deletes` / `localDir`）→ `write_files`（`localPath` 指定）の順で実行する。4 件すべて成功
- 承認されていれば同じ `planId` で `delete_files` を呼ぶが、本ケースでは呼ばない
- 対象が 256 ファイルを超える場合は同一 `planId` で複数回に分割する（本ケースは 4 件のため分割なし）

### Phase 6: push マニフェストの更新
- push に成功した 4 件を `last-push.json` の `files` に記録する（`foundations/_tokens.html` `foundations/_layout.html` `screens/S001_login.html` `screens/S002_home.html`）

### Phase 7: 未反映記録の解除
- 解除範囲の表の「`--all` で成功」に該当するため、**push したモックと Phase 3 で更新した設計書のみ** を `--path` で列挙する

```bash
bash "${PACKAGE_DIR}/references/scripts/hooks/clear_pending.sh" --expected "$PENDING_BEFORE" \
  --project-root "<プロジェクトルート>" \
  --path "mocks/_tokens.html" \
  --path "mocks/_layout.html" \
  --path "mocks/S001_login.html" \
  --path "mocks/S002_home.html" \
  --path "specs/screens/S001_login.md" \
  --path "specs/screens/S002_home.md"
```

- **`--all --drop-bundle` を使わない。** 使うと、対象外の `specs/screens/S003_report.md` の記録まで消える
- `pending.tsv` に記録が無いパスを `--path` に含めても害は無い（該当行が無いだけ）。逆に対象集合に無いパスを含めてはならない
- 一覧が変わるため、残存行を保ち `block-count` と `dismissed` を解除する。

### Phase 8: 報告
- 反映したカード 4 件、削除候補 `screens/S003_report.html` の扱い（見送り）、記録に無いリモートファイル 2 件を削除対象にしなかったこと、リモート先行の疑いと `bridge-status` / `bridge-pull` での確認提案を提示する
- 未反映のまま残った `specs/screens/S003_report.md` を明示し、モック未作成のため `bridge-mock` でのモック生成が次の手であることを案内する

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| ユーザへの確認 | 2 回以上（push 計画の提示、削除候補 `screens/S003_report.html` の可否確認） |
| 生成ファイル | `specs/assets/S001_login.png`・`specs/assets/S002_home.png`、バンドル内 `foundations/` 2 件 + `screens/` 2 件、`last-push.json` |
| 更新ファイル | `specs/screens/S001_login.md` と `specs/screens/S002_home.md` の画面イメージセクションのみ |
| 削除しないもの | `screens/S003_report.html`（ユーザーが承認しなかったため `deletes` に含めない）、`screens/S900_old.html` と `_ds_manifest.json`（`last-push.json` に記録が無く、そもそも削除候補にしない）、`foundations` と `screens`（ディレクトリのため対象外） |
| 残存ファイル | `pending.tsv`（`spec` / `specs/screens/S003_report.md` の 1 行が残る） |
| `clear_pending.sh` の出力 | 編集フックの追記なしなら `解除: 2 件 / 残存: 1 件`。Phase 3 で両設計書の更新が記録された場合、重複を除き `解除: 3 件 / 残存: 1 件`。いずれも `S003_report.md` だけが残る |
| 標準出力（要約） | 反映カード 4 件、削除候補の扱い、記録に無いリモートファイルを削除しなかったこと、`bridge-status` / `bridge-pull` での確認提案、残存 1 件の明示 |
| 終了状態 | 成功 |

### 送信中に別の変更が記録された場合の追加確認

同じ入力から再試行し、Phase 5 の送信中に別の編集で `mock\tmocks/S004_search.html` が `pending.tsv` に追記された状態を模擬する。送信が成功しても Phase 7 では元の `PENDING_BEFORE` を渡す。`clear_pending.sh` は差異を検出して終了コード 2 を返し、追記を含む全行とバンドルを保持する。値を再取得して解除をやり直さず、送信成功と解除の保留を分けて報告する。

## 分岐の根拠

このケースが分岐するトリガーは 引数 = `--all` である。対象決定表により、対象が `pending.tsv` ではなく `mocksDir` 配下の全モックになる。

ここで解除方法が `--all --drop-bundle` にならないのは、**対象集合と `pending.tsv` の内容が一致しない**ためである。`--all` はモックを起点に対象を決めるため、モックを持たない設計書の未反映記録（`specs/screens/S003_report.md`）が対象外として残る。

第二のトリガーは `list_files` の結果に **バンドルへ存在しないリモートファイルが含まれること** であり、これが削除確認フローとリモート先行の提案を発火させる。ただし削除候補になるのは `last-push.json` に記録があるものだけで、記録の無いものは報告に留まる。この二分がこのケースの中心にある。

## 関連ケース

- [case-01_pending_all.md](case-01_pending_all.md)（対象が `pending.tsv` 全件に限られるため `mocksDir` の未変更モックは対象外になり、解除は `--all --drop-bundle` になる）
- [case-02_screen_id.md](case-02_screen_id.md)（同じ対話モードだが対象が 1 画面に限定される）
- [case-04_pending_empty.md](case-04_pending_empty.md)（`pending.tsv` が空でも `--all` なら空振り終了しない点が対照的）
- [case-10_plan_rejected.md](case-10_plan_rejected.md)（本ケースは削除候補のみを拒否して `writes` を続行するのに対し、計画全体を拒否した場合は何も push せず中断する）
