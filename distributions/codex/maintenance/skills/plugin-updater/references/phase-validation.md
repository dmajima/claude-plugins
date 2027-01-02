# Claude Code の更新手順　A-Repo、A-1、A-2 の入力と整合性の検査

[実行順と共通の注意事項](phase-flow.md)

## A-Repo. `<repo>` の決定と検証

`<repo>` は `git rev-parse --show-toplevel` の結果。検証ルールは XR-1 の「パス検証」セクション
（[cross-cutting-rules.md](cross-cutting-rules.md)）を参照。

> **検証順序の規範**（必須）: XR-1 の「シェル特殊文字検証」「シンボリックリンク検出」等の
> パス検証は **必ず以下の順序** で実施する:
> 1. `<repo>` 文字列に対する正規表現ベース検証（`..` / 改行 / null 文字 / シェル特殊文字 /
>    UNC パス等）→ XR-1 で全件パスしたもののみ次へ
> 2. PowerShell `Get-Item -LiteralPath '<repo>'` 等の **外部コマンド呼び出しを伴う** 検証
> （順序を逆にすると未検証の `<repo>` が PowerShell の文字列展開を経由して攻撃面を広げるため）

検証失敗時は Project / Local 処理をスキップして INFO で理由を表示する（フェイルクローズ）。

#### target と git リポジトリの関係

| target | git リポジトリ状態 | 動作 |
|--------|------------------|------|
| `current-project` | リポジトリ外 | エラーで中断 |
| `current-project` | リポジトリ内（コミットが無い場合と、ブランチの上にいない場合を含む） | `<repo>` を使用して通常実行 |
| `all` | リポジトリ外 | `<repo>` は不要。Marketplace + User は実行。Project / Local は `installed_plugins.json` の各 `projectPath` から更新 |
| `all` | リポジトリ内 | `<repo>` は参考情報として保持するが、Project / Local の対象範囲は `installed_plugins.json` の全 `projectPath` |

`target=current-project` で git リポジトリ外の場合:

```text
エラー: target=current-project が指定されましたが、git リポジトリ外のため Project / Local スコープを処理できません。
全プロジェクトのプラグインを更新したい場合は /update-all を使用してください。
```

`target=all` で git リポジトリ外の場合の INFO:

```text
INFO: git リポジトリ外で実行されたため、target=all でも現在のプロジェクトの Project / Local スコープはありません。
他プロジェクトの Project / Local プラグインは installed_plugins.json の projectPath に基づいて更新されます。
```

各プラグインエントリは `target=all` の場合 **(scope, plugin-name, marketplace-name, projectPath)** の
4 つ組、`target=current-project` の場合 **(scope, plugin-name, marketplace-name)** の 3 つ組として記録。
スコープ / projectPath が異なれば同一 (plugin-name, marketplace-name) でも別エントリとして扱う。

### `enabledPlugins` のスキーマ例

Claude Code の `enabledPlugins` は **キーがプラグイン識別子（`<plugin-name>@<marketplace-name>` 形式）、
値がブール（または null）** のオブジェクト。`@` の左側が plugin-name、右側が marketplace-name。

```json
{
  "enabledPlugins": {
    "convert-doc@dmajima-claude-plugins": true,
    "extension-toolkit@dmajima-claude-plugins": true,
    "credentials-manager@dmajima-claude-plugins": false
  }
}
```

| 値 | 扱い | 備考 |
|----|------|------|
| `true` | 有効として処理対象に含める | — |
| `false` | 明示的に無効化されているのでスキップ | — |
| `null` | スキップ（無効と同等扱い） | Claude Code CLI が `null` を「未設定 = 無効」と解釈する仕様に倣う。フェイルセーフとして無効扱いを採用（CLI 仕様変更時は要再評価） |
| 文字列 / 数値等の異常値 | Skipped（不明な値型）として記録 | invalid 件数のみ。オブジェクト・配列や識別子以外のキーは A-Sec で中止 |

---

## Phase A-1: 入力検証（XR-1 を適用）

抽出した各エントリについて XR-1（[cross-cutting-rules.md](cross-cutting-rules.md)）を適用。
具体手順:

1. `enabledPlugins` の各キー文字列（例: `convert-doc@dmajima-claude-plugins`）を取得
2. `@` の出現回数を数え、**正確に 1 個でなければ即座に Skipped（不正な名前）として除外**
   - **0 個の場合**: A-Sec で混入キーとして中止する。A-3 の導入記録では Phase F 備考列に
     「Skipped（不正な名前: マーケットプレイス指定なし）」を表示
   - **2 個以上の場合**: 誤形式（プラグイン名または MP 名に `@` が含まれる）。Phase F 備考列に
     「Skipped（不正な名前: `@` の数が不正）」を表示
3. `@` で文字列を split し、左側を plugin-name、右側を marketplace-name とする
4. plugin-name / marketplace-name それぞれを **XR-1 の正規表現
   `^[A-Za-z0-9]([A-Za-z0-9_.-]{0,62}[A-Za-z0-9])?$`** に **個別に** 照合
5. scope 値（A-1 内部表現）を XR-1 の scope ホワイトリスト `user` / `project` / `local` に照合
   （`all` はここでは現れない: A-0-1 でユーザー入力として受理されたあと、A-1 到達前に
   `user` / `project` / `local` のループ展開済み）
6. いずれかが合致しないエントリは Phase F のサマリで「Skipped（不正な名前）」として除外し、
   CLI コマンドには絶対に渡さない

---

## Phase A-2: マーケットプレイス整合性検証

`enabledPlugins` 内の `marketplace-name` のうち、Phase A で取得した `claude plugin marketplace list`
の結果に **存在しないもの** を Skipped（マーケットプレイス未登録）として除外する。

### target=current-project 時の A-2 挙動

`target=current-project` では Phase A で `claude plugin marketplace list` を **スキップ** するため、
A-2 の MP 整合性検証に必要なデータが存在しない。この場合 **A-2 自体をスキップ** し、
Phase A-3 の `installed_plugins.json` ベース検証のみで Project/Local エントリを処理する。

A-2 スキップ時の影響:
- XR-2 サーキットブレーカーの MP 名解決は Phase B 不実行のため不要（`target=current-project` では
  Phase B 自体がスキップされるため、B-1 由来の Failed カウントは発生しない）
- MP 未登録エントリが Phase D/E に到達する可能性があるが、CLI 側で `not found` を返すため
  Missing として記録される（ADR-PU-005 の exit code 一次判定で吸収）

### 二重実施の挙動と A→B 間ドリフト

A-2 は `target=all` の場合、**Phase A 直後に 1 回のみ実施** する。Phase B 後の再実施は行わない
（ADR-PU-003 / ADR-PU-002 参照）。

**ドリフト影響**: Phase B でマーケットプレイスが新規追加された場合、当該 MP 配下の `enabledPlugins`
エントリは A-2 時点で「未登録」と判定されているため Skipped 扱いのまま当該セッションでは更新されない。
このケースを検知したら Phase F-4 の前に以下の INFO を表示する:

```text
INFO: Phase B でマーケットプレイス <name> が新規登録されましたが、当該 MP 配下のプラグインは
A-2 時点で未登録判定により Skipped 扱いのため、本セッションでは更新されません。
次回 /update-all 実行時に反映されます。
```

### A-2 と XR-2 の役割分担

A-2 は **Phase B 実行前の静的検証**（marketplace list と enabledPlugins の差集合チェック）。
B 実行後の MP 失敗による配下プラグインの動的制御は **XR-2 サーキットブレーカー** が担う。

> **状態保持要件（再掲）**: Phase A で取得した `claude plugin marketplace list` 結果は、A-2 完了後も
> **B-1 結果分類完了まで保持** すること（ADR-PU-005 偽陽性回避ルールの A-2 連携で再利用）。

[次の手順　A-3 の対象スコープの決定](phase-scope.md)
