# Claude Code の更新エラーの表示

[結果報告の書式と変数の定義](output-formats.md)

## エラーメッセージ集約

> **SSOT 注記**: 本セクションが本プラグインの全エラー文言の **唯一の正典**。
> `commands/update-all.md` および `skills/plugin-updater/` 配下の `SKILL.md` / `references/`
> 各ファイルは本セクションを参照し、独自にエラー文言を再定義しない。
> 文言を変更する際は本セクションのみを編集し、他箇所は参照を維持する（ADR-PU-004 SSOT 配置原則準拠）。

### 不正な target 値

```text
エラー: 不正な target 値 "<value>" が指定されました。有効な値は all / current-project です。
```

### CLI 不在 / 不正実装

```text
エラー: claude plugin CLI に必要なサブコマンドが見つかりません（または不正な実装の可能性）。
Claude Code のインストール状況と PATH を確認してください。
```

### enabledPlugins ブロック過大

```text
エラー: <scope> スコープの enabledPlugins ブロックが 4000 行を超えるため、
情報漏洩防止のため処理を中断します。settings.json の構造を確認してください。
```

### enabledPlugins ブロック内 Unicode エスケープ検出（A-Sec 第三手順フェイルクローズ）

```text
エラー: enabledPlugins ブロック内に Unicode エスケープ（\u00XX 形式）が含まれています。
境界判定の安全性確保のため処理を中断します。
対処方法: settings.json の enabledPlugins 内の文字列リテラルから Unicode エスケープを
除去し、直接対応する文字（例: - → -）に変換してから再実行してください。
プラグイン名・マーケットプレイス名は ASCII 範囲のみで構成されることが推奨されます。
```

### enabledPlugins ブロック内に他キー混入（A-Sec 第四手順フェイルクローズ）

```text
エラー: enabledPlugins ブロック内にトップレベル相当キー（<検出キー名>）が混入しています。
原因の可能性: (1) A-Sec 第三手順のブロック終端検出に異常がある、または
(2) Claude Code が enabledPlugins スキーマをネスト型に拡張した（サブキー <enabled> / <config>
等を含む）場合、本手順がそれを混入として誤検知している可能性。settings.json の構造を確認し、
スキーマ拡張が原因の場合はプラグインの A-Sec 第四手順正規表現の更新を待ってください。
```

### enabledPlugins キーが Unicode エスケープで難読化されている（A-Sec 第一手順フェイルクローズ）

```text
エラー: settings.json の enabledPlugins キーが Unicode エスケープ（\u00XX 形式）で
難読化されています。意図しない検出回避を防ぐため処理を中断します。
対処方法: settings.json の enabledPlugins キー名を ASCII 文字列リテラル（"enabledPlugins"）で
記述してください。
```

### A-Sec 第三手順 [ ] カウンタ異常検知

```text
エラー: enabledPlugins ブロックの構造解析で配列ネスト [ ] のカウンタ異常を検出しました
（{ } ネストレベルが 0 に戻った時点で [ ] カウンタが 1 以上）。境界判定の安全性確保のため
処理を中断します。settings.json の構造を確認してください。
```

### git リポジトリ外で target=current-project 指定時

```text
エラー: target=current-project が指定されましたが、git リポジトリ外のため Project / Local スコープを処理できません。
全プロジェクトのプラグインを更新したい場合は /update-all を使用してください。
```

### git リポジトリ外で target=all の場合の INFO

```text
INFO: git リポジトリ外で実行されたため、target=all でも現在のプロジェクトの Project / Local スコープはありません。
他プロジェクトの Project / Local プラグインは installed_plugins.json の projectPath に基づいて更新されます。
```

### Phase B 後新規 MP 追加時の INFO

```text
INFO: Phase B でマーケットプレイス <name> が新規登録されましたが、当該 MP 配下のプラグインは
A-2 時点で未登録判定により Skipped 扱いのため、本セッションでは更新されません。
次回 /update-all 実行時に反映されます。
```
