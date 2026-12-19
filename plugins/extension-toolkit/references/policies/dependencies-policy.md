# 外部プラグイン依存ルール（SSOT）

両ホストで共通の作業を実行するため、導入時の必須依存と特定の業務で使う機能を区別する。実行中のホストと生成する配布先は別々に判断する。

- その依存先がなければプラグイン全体が起動できない場合だけ、Claude Code 用の `.claude-plugin/plugin.json` に `dependencies` を宣言する。特定の機能に必要な接続や任意の補助機能は、使用する工程で利用可否を確認する。
- `.codex-plugin/plugin.json` と `.agents/plugins/marketplace.json` に Claude Code 用の `dependencies` や `allowCrossMarketplaceDependenciesOn` を転記しない。共通スキルには必要な操作、対象、入出力、権限、同等の手段と利用できない場合の対応を記す。
- 同梱機能を優先し、必要なら実行中のホストで許可された同等の機能を選ぶ。必要な権限・証拠・出力を保てない場合は当該工程を未実施と記録し、独立して実施できる部分だけ続ける。操作結果が不明なときは別経路で再送しない。

## 1. 依存の種別

| 種別 | 内容 | 宣言場所 |
|-----|------|--------|
| **必須依存** | Claude Code 版全体の起動に不可欠な別プラグイン | Claude 用マニフェストに限定 |
| **機能別の要件** | PR 連携、会議の取得など特定操作の条件 | 該当スキルに手順、README に必要な機能と導入方法 |
| **推奨・任意** | 精度の向上、参考実装など | 宣言不要。README と該当スキルに代替手段と省略時の扱い |

## 2. Claude Code 用マニフェストの `dependencies`

### 2.1 書式

```json
{
  "dependencies": [
    "plugin-name",
    {
      "name": "another-plugin",
      "version": ">=1.0.0",
      "marketplace": "marketplace-name"
    }
  ]
}
```

| フィールド | 必須 | 内容 |
|----------|------|------|
| 文字列のみ | - | プラグイン名のみ（同一マーケットプレイス内、バージョン指定なし） |
| オブジェクトの `name` | 必須 | プラグイン名 |
| `version` | 任意 | semver 範囲（`~1.2.3`, `^1.0`, `>=1.0.0` 等） |
| `marketplace` | クロス時必須 | 別マーケットプレイスを指定する場合のみ |

### 2.2 同一マーケットプレイス内依存

```json
{
  "dependencies": ["other-plugin-in-same-marketplace"]
}
```

同じカタログで自分以外の掲載済みの名前を参照する。依存元が残る間は掲載解除しない。`marketplace` は省略でき、別カタログに対する許可設定は不要。導入後に依存先の利用可否を確認する。

### 2.3 クロスマーケットプレイス依存

```json
{
  "dependencies": [
    {
      "name": "required-runtime",
      "marketplace": "runtime-marketplace"
    }
  ]
}
```

`marketplace` 必須。インストール時、依存先マーケットプレイスからの自動インストールには **`allowCrossMarketplaceDependenciesOn` の許可が必要**（次節）。
利用者側に依存先マーケットプレイスが登録されていることも確認する。未解決の場合は導入済みとみなさない。
このためクロスマーケットプレイス依存（`marketplace` フィールド値が自プラグインの所属マーケ名と異なる場合）があるプラグインは、README の「導入手順 D」に **依存マーケ追加コマンド + `extraKnownMarketplaces` 登録テンプレート + 依存プラグイン個別インストール** の 3 ブロックを必須記載すること（[ADR-028](../architecture/)、[`readme-policy.md`](readme-policy.md) セクション 10 参照）。

## 3. Claude Code 用カタログの `allowCrossMarketplaceDependenciesOn`

### 3.1 書式

```json
{
  "name": "{marketplace-name}",
  "owner": { "name": "{owner}" },
  "description": "...",
  "allowCrossMarketplaceDependenciesOn": ["runtime-marketplace"],
  "plugins": []
}
```

| フィールド | 内容 |
|----------|------|
| `allowCrossMarketplaceDependenciesOn` | クロスマーケットプレイス依存を許可するマーケットプレイス名の配列 |

### 3.2 動作

| 状況 | 動作 |
|-----|------|
| 配列に依存先マーケットプレイス名が **含まれる** | 自動インストール許可 |
| 配列に依存先マーケットプレイス名が **含まれない** | 自動インストールがブロックされ、利用者に手動インストールを求める |
| フィールドが **不在** | クロスマーケットプレイス依存はすべてブロック |

### 3.3 設定対象

別のカタログへの必須依存がある場合だけ `.claude-plugin/marketplace.json` のルートで必要な提供元を許可する。プラグインやカタログの個別項目には記載しない。最後の依存を外すときは他の利用元と掲載内容も確認し、不要な許可を残さない。

## 4. 設定する判断基準

| Claude Code 版での用途 | dependencies | allowCrossMarketplaceDependenciesOn |
|---|---|---|
| 同じカタログの別プラグインが起動に必須 | 必要 | 不要 |
| 他のカタログの別プラグインが起動に必須 | 提供元を含めて宣言 | 必要 |
| 一部の業務で利用 | 不要 | 不要 |
| 推奨、任意参照 | 不要 | 不要 |

## 5. 任意参照の README 記載例

「スキルの雛形は同梱しています。現在のホストで参考実装が利用できる場合は、依頼に応じて構成例を参照できます。参照できない場合も同梱の雛形で作成を続けます。」

## 6. Claude Code の必須依存の版指定

| 戦略 | 例 | 用途 |
|-----|---|------|
| 厳密一致 | `"version": "1.2.3"` | バグ修正でも壊れる懸念がある場合（避ける） |
| パッチ許容 | `"version": "~1.2.0"` | 1.2.x のパッチを許容 |
| マイナー許容 | `"version": "^1.2.0"` | 1.x.x の新機能を許容（後方互換期待） |
| 範囲指定 | `"version": ">=1.0.0 <3.0.0"` | 特定範囲のみ |
| 指定なし | `"version"` を省略 | どのバージョンでも可 |

互換性を確認した範囲を指定する。

## 7. 依存解決の確認

Claude Code 向けの必須依存は名前・提供元・対応版を照合する。複数の制約がある場合は全制約を満たす版があるか確認する。未解決・範囲外・提供状況不明は合格に含めない。任意参照を省略した状態でも両ホストの単独導入と共通機能を試験する。

## 8. 検証

- [ ] 両ホストの処理手順に、機能別要件と未実施の扱いが示されている
- [ ] Codex の配布物には Claude 専用の依存・許可項目がない
- [ ] Claude Code の必須依存がある場合、以下の宣言と配置を検査する

### Claude Code の必須依存がある場合

- [ ] `dependencies` 配列が valid JSON
- [ ] 各オブジェクトに `name` が含まれる
- [ ] クロスマーケットプレイス依存には `marketplace` が含まれる
- [ ] `version` 範囲が semver 構文に従う
- [ ] 対応する MP の `marketplace.json` に `allowCrossMarketplaceDependenciesOn` がある（クロス依存時）
- [ ] クロスマーケットプレイス依存時（`marketplace` フィールド値 ≠ 自プラグイン所属マーケ名）、README の導入手順 D に依存マーケ追加 + `extraKnownMarketplaces` 登録 + 依存プラグイン個別インストールの 3 ブロックが揃っている（ADR-028）

## 9. 既存ファイルとの整合

移管時は元の依存一覧から機能別の要件、任意の参考資料、起動に不可欠なプラグインを区別する。既存の README とスキルが現在の扱いと一致するか、ホスト別に確認する。

## 10. 禁止事項

- 利用者設定の変更、外部プラグインや CLI の導入を暗黙に実行すること
- 参考実装を必須依存にすること
- Claude Code の必須依存を README だけに書き、宣言を省くこと
- クロスマーケットプレイス依存で `marketplace` を省略すること
- マーケットプレイス側で許可していないクロス依存を宣言すること

## 11. 参照

| 用途 | リンク |
|-----|------|
| 公式仕様（プラグイン依存） | https://code.claude.com/docs/en/plugin-dependencies.md |
| 公式仕様（プラグインマニフェスト） | https://code.claude.com/docs/en/plugins-reference.md |
