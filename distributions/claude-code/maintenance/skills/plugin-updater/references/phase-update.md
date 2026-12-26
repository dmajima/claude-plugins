# Claude Code の更新手順　B〜G の更新・結果報告・失敗対応とドライラン

[実行順と共通の注意事項](phase-flow.md)

## Phase B: マーケットプレイス更新（最初に必ず実行・XR-1/XR-2/XR-3 を適用・dry-run 時はコマンド表示のみ）

通常モードでも、プレビューを提示して今回の明示承認を得た後だけ変更する。承認がなければ予定を報告して終了する。`target=all` の場合は承認後に一括で 1 回実行する。`target=current-project` の場合は **スキップ** する（ADR-PU-015）。

```bash
claude plugin marketplace update
```

### B-1. 結果判定

結果分類テーブル（マーケットプレイス更新用）は ADR-PU-005 の「結果分類テーブル — マーケットプレイス更新（B-1）」
セクション（[architecture-decisions.md](architecture-decisions.md)）を参照。
例外行抽出パターン・Unknown 区分の扱いも ADR-PU-005 に集約されている。

> **状態保持要件**: ADR-PU-005 の偽陽性回避ルール（A-2 整合性検証連携で `timeout` 等の汎用語を
> Unknown に格上げ）を実施するため、**Phase A で取得した `claude plugin marketplace list`
> 結果を A-2 終了後も B-1 結果分類完了まで保持** すること。本スナップショットは A-2 と B-1 の
> 両方で参照される。Phase B 自体は MP 一覧の追加・削除のみで既存エントリ名は変わらないため
> ドリフトリスクは低い（ADR-PU-003 Trade-offs / ADR-PU-005 補足参照）。

> **SSOT 注記（サーキットブレーカー）**: 本 Phase B / B-1 における Failed カウントが XR-2
> サーキットブレーカー（MP 単位累計 3 件）に集計される際の集計対象（B-1 部分失敗のみ・全体失敗
> およびUnknown は対象外）を参照。


---

## Phase C / D / E: スコープ別プラグイン更新（XR-1/XR-2/XR-3 を適用・dry-run 時はコマンド表示のみ）

各スコープの更新対象は **Phase A-3 で確定した候補集合**（A-3-5 で `enabledPlugins=true` と
判定されたエントリ）から取得する。A-3 で派生した Skipped（projectPath ディレクトリ不在 /
現在のプロジェクト外 / 未インストール / disabled / enabledPlugins 未登録 / projectPath 欠落）は
すべて C/D/E の対象外であり、Phase F-3 にスキップ理由を備考付きで表示するのみで CLI を呼び出さない。

### Phase C: User スコープ更新

`target=all` の場合のみ実行。`target=current-project` の場合はスキップ。

```bash
claude plugin update <plugin-name>@<marketplace-name> --scope user
```

### Phase D / E: Project / Local スコープ更新

#### target=all の場合（全プロジェクト更新・ADR-PU-015）

候補集合を **`projectPath` でグルーピング** し、各 `projectPath` ディレクトリ内で CLI を実行する。

```bash
# 各 projectPath ごとに、サブシェルでディレクトリを変更して実行する（cwd 復帰保証）
(cd <projectPath> && claude plugin update <plugin-name>@<marketplace-name> --scope project)
(cd <projectPath> && claude plugin update <plugin-name>@<marketplace-name> --scope local)
```

- **cwd 復帰保証（MANDATORY）**: `cd <projectPath>` は **必ずサブシェル `(...)` で囲む**。
  これにより CLI の成否に関わらず、後続の projectPath 処理前に元のディレクトリに自動復帰する。
  `pushd`/`popd` パターンでも可だが、サブシェルの方がエラー時の復帰保証が確実。
  Phase G-3 のリトライ時にも同じサブシェルパターンを適用する
- `projectPath` は A-3-3-pre の XR-1 パス検証を通過済みであること（必須前提）
- ディレクトリ移動前に `projectPath` が A-3-4 のディレクトリ存在確認を通過していること
- **実行順序**: `projectPath` ごとにまとめて処理し、同一 `projectPath` 内では Phase D（project）→
  Phase E（local）の順で逐次実行する。`projectPath` 間の実行順序は `projectPath` の
  アルファベット順（正規化後）で固定し、Phase F-3 の表示順序と一致させる

#### target=current-project の場合（現在のプロジェクトのみ）

現在のディレクトリ（`<repo>`）で従来通り実行する。

```bash
# Phase D: Project スコープ
claude plugin update <plugin-name>@<marketplace-name> --scope project

# Phase E: Local スコープ
claude plugin update <plugin-name>@<marketplace-name> --scope local
```

### B-1 結果に応じた C/D/E の対象除外ルール

Phase B-1 で各 MP に付与された分類（OK / 部分失敗（Failed） / Unknown / 全体失敗）に応じて、
C/D/E での対象エントリを以下のとおり扱う:

| B-1 分類 | C/D/E での扱い |
|---------|--------------|
| OK | 通常実行 |
| 部分失敗（Failed として記録された MP） | **C/D/E でも継続して更新を試行する**（XR-2 サーキットブレーカーが累計 3 件 Failed で作動するまで除外しない）。失敗根本原因が一過性の場合に正常更新を阻害しないための方針 |
| Unknown（MP 名抽出不能） | **C/D/E から除外**（Skipped: MP Unknown）。MP 整合性が確認できないため安全側に倒す |
| 全体失敗（exit 非 0） | **C/D/E は警告付き継続**（CLI が古いインデックスでプラグイン更新を試みる可能性のため停止しない。Phase B 全体失敗は ADR-PU-005 の B-1 分類テーブル参照） |

詳細な分類判定ロジックは [`architecture-decisions.md`](architecture-decisions.md) ADR-PU-005 を参照。

### C-1 / D-1 / E-1. 結果分類（ADR-PU-005 に基づく）

結果分類テーブル（プラグイン更新用）は ADR-PU-005 の「結果分類テーブル — プラグイン更新（C-1 / D-1 / E-1 共通）」
セクションを参照（Updated / No change / Missing / Failed / Unknown の 5 区分）。
3 スコープすべてで同一テーブルを適用する。

---

## Phase F: 結果報告（dry-run 時は output-formats.md の Phase F(dry-run) フォーマットに差し替え）

すべての更新処理を完了した時点で、必ず結果報告を提示する。
出力フォーマット（サマリ表 / 詳細テーブル / 警告メッセージ / 次のアクション）は
[`output-formats.md`](output-formats.md) を SSOT として参照する。

> **NOTE（サニタイズ適用タイミング）**: F-2 / F-3 / G-2 / B-1（例外行抽出時）で備考列・質問文・
> 抽出 MP 名を生成する **直前** に XR-3（[出力サニタイズ](output-sanitization.md)）の
> サニタイズを必ず適用する。**F-1 サマリ表は件数（整数）のみを表示するためサニタイズ対象外**。
> 規則本体・列単位の例外・「文脈外」判定の具体ルール・テストケース・適用順序はすべて XR-3 SSOT を
> 参照のこと。本ファイルは XR-3 を再定義しない。

---

## Phase G: 失敗対応の確認（失敗ありの場合のみ・dry-run 時はスキップ）

> **状態保持要件（G-1 用）**: `<bn>` の **変数定義・集計タイミング・保持要件の SSOT** は
> [質問文の書式](output-questions.md) の「Phase G-1 質問文 → 変数定義（SSOT）」表を参照。
> 本ファイルは再定義しない（ADR-PU-006 由来の値）。

Phase F の結果報告後、**Failed が 1 件以上ある場合** に実行。
失敗総数 `<N>` の定義は **「Failed のみ」**（ADR-PU-007 参照）:

- `<M>`: Phase B-1 で Failed と判定されたマーケットプレイスの件数（Missing は CLI が MP 単位で
  返さないため存在しない）
- `<P>`: Phase C/D/E で Failed と判定されたプラグインの件数（Missing は除外）
- `<N> = <M> + <P>`

Missing エントリは Phase G の対象としない。Phase F-4 で「`enabledPlugins` から除外を検討」と
ユーザに案内する。Unknown も対象外（要手動確認）。

### G-1. 全体方針の確認（疑似コード）

選択 UI または会話で使う質問内容は [質問文の書式](output-questions.md) の
「Phase G-1 質問文」セクションを SSOT として参照。

**G-1 の選択肢に応じた分岐**:
- 「全件リトライ」 → G-3 を全失敗エントリに対して実行
- 「個別に判断」 → G-2 へ進む（失敗 5 件以下の場合のみ。6 件以上は G-1 のみで打ち切り）
- 「全件スキップ」 → G-3 / G-4 をスキップして終了

### G-2. 個別判断モード（G-1 で「個別に判断」が選択された場合のみ実行）

失敗エントリ数（G-1 で定義した N、つまり Failed のみ）が **5 件以下の場合のみ** 各エントリについて確認する。
6 件以上の場合は G-1 で本モードは選択肢から除外する（実装側で制御）。

質問文フォーマットは [質問文の書式](output-questions.md) の「Phase G-2 質問文」セクション
を SSOT として参照。

### G-3. リトライ実行（XR-1/XR-2/XR-3/XR-4 を適用）

リトライは失敗種別に応じて **必要最小限のフェーズのみ** 再実行する。
XR-2 のサーキットブレーカー作動中の MP には適用しない。

| 失敗種別 | 再実行範囲 |
|---------|-----------|
| マーケットプレイス Failed（`target=all` のみ） | 一括再実行は全マーケットプレイスが失敗し、全件が再試行可能で、再確認後に全件の承認がある場合だけ。部分失敗や遮断中の対象があれば一括再実行しない |
| プラグイン Failed（C/D/E 由来） | `claude plugin update <plugin>@<marketplace> --scope <scope>` を当該エントリのみ実行。`target=all` の場合は当該 `projectPath` ディレクトリ内で実行 |

XR-4 によりリトライは元の失敗集合に対し最大 1 回。リトライ中の新規失敗は記録のみ。

### G-4. リトライ完了後の最終報告（追記出力）

リトライ完了後、Phase F のサマリ・詳細テーブルを **同一フォーマットで再度出力** する
（チャット UI では前の出力を上書きできないため、新たなセクションとして追記）。

各エントリの **備考列** にリトライ前後の状態変化を記載する:
- `Failed → Updated（リトライ成功）`
- `Failed → Failed（リトライ失敗）`
- `Failed → No change（既に最新版に到達）`

Missing は Phase G の対象としないため、リトライ後も Missing のまま F-4 アクションでユーザに
`enabledPlugins` 除外を促す。

> **Phase G の終了**: G-4 完了をもって Phase G は終了する。XR-4 によりリトライは元の失敗集合に対し
> 最大 1 回のため、リトライ後の新規失敗は記録のみで Phase G は **再起動しない**（無限ループ防止）。

---

## --dry-run モード時の挙動

呼び出し元から `mode = dry-run` で起動された場合、**「マーケットプレイス／プラグインを変更する CLI
（`claude plugin marketplace update` / `claude plugin update`）」のみを実行せず**、以下を提示する。
**読み取り専用 CLI（`claude plugin --help` / `claude plugin marketplace list`）は対象収集のため
通常通り実行する** 点に注意（dry-run の対象は破壊的操作 CLI のみ）。

- Phase A-0-1 / A-0-2（読み取り専用）は通常実行
- A-Sec のローカル抽出を行う。`target=all` のときだけ `claude plugin marketplace list` を実行する。
- Phase A-1 / A-2 / A-3 の検証も実行（A-3 は読み取り専用・スコープ判定）
- Phase B / C / D / E（**変更系 CLI**）の代わりに、実行予定の CLI コマンド一覧を表示。フォーマットは
  [`output-formats.md`](output-formats.md) の **「Phase F（dry-run モード）」セクション**
  （F-1 / F-2 / F-3 dry-run 専用テーブル）を SSOT として参照する
- `target=current-project` の場合は Phase B / C の実行予定コマンドも省略される
- `target=all` の場合は `projectPath` ごとにグルーピングされた実行予定コマンド一覧が表示される
- `marketplace list` の生出力や URL は提示せず、検査したマーケットプレイス名だけを使う。
- Phase F-4 / G はスキップ

**重要な制約**: `--dry-run` は **実行予定のコマンド一覧** のみを提示します。
**各プラグインの変更内容（新規 hooks / MCP / agents の追加）は確認しません**。
変更内容の確認には実行後 `claude plugin details <plugin>@<marketplace>` を別途実行する必要があります。

---

## 注意事項（ユーザー向け）

ユーザー向け注意事項（更新で加わるフックや MCP の確認・前の版への戻し方・行わない操作）は
プラグイン README の「プラグインの更新」に集約されている。本スキルでは実行手順のみを記述し、ユーザー向け注意事項の
重複は避ける。
