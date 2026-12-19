# Output Formats (plugin-updater)

`plugin-updater` スキルが Phase F / G で出力するテーブル・警告・質問文のフォーマット集約 SSOT。
変数表記の `<count>` 等は実行時に実際の値に置き換える。

このページは Phase F の結果報告を扱う。失敗時の対話には [Phase G の質問文](output-questions.md)、エラーの表示には [エラーメッセージ集約](output-errors.md) を使う。

[XR-3 の出力サニタイズ](output-sanitization.md) と [ADR-PU-005 の結果分類](adr-005-006.md) を参照する。

> **`<...>` 表記の 2 種類区別（重要）**: 本ファイルおよび関連ドキュメント中で `<...>` 表記が
> 2 種類の意味で使われる。混同を避けるため新規追加・編集時は必ず以下を確認すること:
>
> 1. **テンプレート変数**（実行時に実値に置換）: `<plugin>` / `<marketplace>` / `<scope>` / `<error>` /
>    `<count>` / `<name>` / `<value>` / `<M>` / `<P>` / `<N>` / `<bn>` 等。出力フォーマットの
>    プレースホルダ。
> 2. **XR-3 マスクトークン**（出力サニタイズ後の固定文言）: `<scheme>` / `<user-home>` /
>    `<netrc-credential>` / `<ssh-key-path>` 等。`output-sanitization.md` XR-3 規則本体で定義され、
>    G-2 切り詰めアルゴリズムの `KNOWN_ANGLE_MASKS` ホワイトリストに登録される。
>
> **絶対に混同しない**: テンプレート変数を `KNOWN_ANGLE_MASKS` に追加するとプラグイン名等が
> 誤マスクされる事故が発生する。新規 `<...>` 表記を導入する際は、上記いずれのカテゴリかを
> 必ず明確にする。

---

## Phase F-1. サマリ

`Missing` 列は B-1（マーケットプレイス更新）では現在の CLI が MP 単位の Missing を返さないため `-` 固定
（将来 CLI が MP レベルで `not found` を返すようになった場合は仕様改訂）。
**列名定義**: 「成功」= Updated（実際に更新が走ったエントリ）、「変更なし」= No change（既に最新版）、
「Missing」= マーケットプレイスから消失（リトライ対象外）、「スキップ」= XR-1 不正値 / XR-2 サーキットブレーカー作動 /
A-2 MP 未登録 / **A-3 由来（projectPath ディレクトリ不在（target=all の場合）/ 現在のプロジェクト外（target=current-project の場合）/ 未インストール / disabled / enabledPlugins 未登録 /
projectPath 欠落）** 等で対象外、「失敗」= Failed（リトライ対象）、「Unknown」= exit code と出力解析で分類できなかった
要手動確認エントリ。**「スキップ」の内訳は F-3 備考列で区別** する。

```markdown
## 更新結果サマリ

| 区分 | 成功 | 変更なし | Missing | スキップ | 失敗 | Unknown |
|-----|-----|---------|---------|---------|-----|---------|
| マーケットプレイス | <count> | <count> | -（CLI 非対応）| <count> | <count> | <count> |
| User プラグイン | <count> | <count> | <count> | <count> | <count> | <count> |
| Project プラグイン | <count> | <count> | <count> | <count> | <count> | <count> |
| Local プラグイン | <count> | <count> | <count> | <count> | <count> | <count> |
```

### F-1.1. Unknown 警告（XR-5 を参照）

XR-5 の閾値（試行済み件数の 20%）を超える場合、cross-cutting-rules.md XR-5 セクションのフォーマットで
警告を併記する。閾値の根拠と全体件数の定義は同セクションを参照。

---

## Phase F-2. マーケットプレイス詳細

```markdown
### マーケットプレイス

| マーケットプレイス | 結果 | 備考 |
|-----------------|-----|-----|
| <name> | OK / Skipped / Failed / Unknown | <サニタイズ後の CLI 出力要約 or エラー> |
```

---

## Phase F-3. スコープ別詳細

```markdown
### User プラグイン

| プラグイン | マーケットプレイス | 結果 | 備考 |
|----------|-----------------|-----|-----|
| <plugin> | <marketplace> | Updated / No change / Missing / Skipped / Failed / Unknown | <サニタイズ後の備考> |

### Project プラグイン

`target=all` の場合は projectPath ごとにグルーピングして表示する:

#### <projectPath（XR-3 サニタイズ済み）>

| プラグイン | マーケットプレイス | 結果 | 備考 |
|----------|-----------------|-----|-----|
| <plugin> | <marketplace> | Updated / No change / Missing / Skipped / Failed / Unknown | <サニタイズ後の備考> |

`target=current-project` の場合は従来通り（projectPath ヘッダなし）:
（User と同形式。`target=current-project` + git リポジトリ外の場合はエラー終了するため本テーブルには到達しない）

### Local プラグイン
（Project と同形式。`target=all` 時は projectPath ごとにグルーピング、`target=current-project` 時はヘッダなし）
```

### F-3 備考列の Skipped 区分定型文（ADR-PU-009 / Phase A-3 由来）

「結果」列が `Skipped` の場合、**備考列に以下の定型文** を表示してユーザがスキップ理由を一目で判別できるようにする
（XR-3 サニタイズ後の文字列に含めて出力する）:

| Skipped 区分 | 備考列定型文 |
|--------------|------------|
| projectPath ディレクトリ不在 | `projectPath のディレクトリが存在しないためスキップしました` |
| 現在のプロジェクト外 | `現在のプロジェクト外にインストールされたプラグインをスキップしました` |
| 未インストール | `installed_plugins.json に該当エントリがありません` |
| disabled | `enabledPlugins で false / null のため対象外` |
| enabledPlugins 未登録 | `当該スコープの enabledPlugins に未登録` |
| projectPath 欠落 | `project / local スコープに projectPath が記録されていません` |
| MP 未登録（A-2 由来） | `marketplace list に未登録のマーケットプレイスです` |
| MP Unknown（B-1 由来） | `マーケットプレイス更新で MP 名抽出不能` |
| サーキットブレーカー作動 | `同一マーケットプレイスで Failed が累積したためスキップ（XR-2）` |
| 不正な名前（XR-1 由来） | `プラグイン名 / マーケットプレイス名が XR-1 の入力検証に不合致` |

**いずれの Skipped 区分も Phase G リトライ対象から除外** する（A-3 由来 5 区分は ADR-PU-009、
A-2 / B-1 / XR-1 由来は既存仕様に基づく）。

---

## Phase F（dry-run モード）

`mode = dry-run` 時は Phase B / C / D / E を実行せず、以下フォーマットで「実行予定コマンド一覧」のみを
提示する。F-4 / G はスキップ。

### F-1（dry-run）. 実行予定サマリ

```markdown
## 実行予定サマリ（dry-run）

| 区分 | 実行予定件数 | スキップ | （備考）|
|-----|------------|---------|--------|
| マーケットプレイス | <count> | - | 全 MP 対象 |
| User プラグイン | <count> | <count> | target に応じて対象を決定 |
| Project プラグイン | <count> | <count> | target=all: 全 projectPath 対象 / target=current-project: 現在の git リポジトリのみ |
| Local プラグイン | <count> | <count> | 同上 |
```

### F-2（dry-run）. マーケットプレイス実行予定詳細

```markdown
### マーケットプレイス（実行予定コマンド）

| マーケットプレイス | 実行予定コマンド |
|-----------------|---------------|
| <name> | `claude plugin marketplace update` |
```

（CLI が個別 MP 指定をサポートした際は `claude plugin marketplace update <name>` 形式に切替）

### F-3（dry-run）. スコープ別実行予定詳細

```markdown
### User プラグイン（実行予定コマンド）

| プラグイン | マーケットプレイス | 実行予定コマンド |
|----------|-----------------|---------------|
| <plugin> | <marketplace> | `claude plugin update <plugin>@<marketplace> --scope user` |

### Project プラグイン（実行予定コマンド）

`target=all` の場合は projectPath ごとにグルーピングして表示する:

#### <projectPath（XR-3 サニタイズ済み）>

| プラグイン | マーケットプレイス | 実行予定コマンド |
|----------|-----------------|---------------|
| <plugin> | <marketplace> | `claude plugin update <plugin>@<marketplace> --scope project` |

`target=current-project` の場合はヘッダなし（User と同形式）

### Local プラグイン（実行予定コマンド）
（Project と同形式）
```

dry-run 時の備考列は「（実行予定）」固定文言を入れ、サニタイズ対象の実エラー出力は発生しないため
XR-3 適用は不要。

---

## Phase F-4. 次のアクション提示

`mode = dry-run` の場合は本セクションを **省略** する（実際の更新がないため）。

````markdown
### 次のアクション

- Claude Code を再起動するか `/reload-plugins` を実行して更新をセッションに反映する
- **重要**: 更新によって新しい hooks / MCP サーバ / commands / agents が追加された可能性があります。
  再起動前に以下を **必ず** 実施してください:

  ```text
  claude plugin show <plugin>@<marketplace>
  ```

  特に `hooks` セクションが新規追加・変更されている場合、次回起動時に自動実行されます。
- Missing と判定されたエントリは `enabledPlugins` から除外することを検討（マーケットプレイスから消失）
- **Skipped（現在のプロジェクト外）が 1 件以上**（`target=current-project` の場合のみ表示）:
  `/update-all` を実行すれば全プロジェクトのプラグインを更新できます
- **Skipped（projectPath ディレクトリ不在）が 1 件以上**: 該当 projectPath のディレクトリが存在しません。
  ディレクトリを復元するか、`enabledPlugins` から除外してください
- **Skipped（未インストール）が 1 件以上**: 該当エントリを `enabledPlugins` から除外するか、
  `claude plugin install <plugin>@<marketplace>` でインストールしてください
- **Skipped（disabled / enabledPlugins 未登録）が 1 件以上**: 該当プラグインを有効化したい場合は
  `/plugin` で有効化してください
- 更新後に問題が発覚した場合のロールバックは README の「ロールバック手順」セクションを参照
- （失敗があれば）次のリトライ・スキップ確認に応答する
````
