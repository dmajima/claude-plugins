# 操作詳細（マーケットプレイス本体管理）

`marketplace-toolkit` の各操作モードの詳細手順。

## モード判定

掲載解除は対象カタログの有無にかかわらず先にモード D に進む。カタログ未作成の場合は変更せず停止する。その他の従来モードは次の順で判定する。

```mermaid
flowchart TD
    A[起動] --> B{対象パスの<br>marketplace.json}
    B -->|未存在| C[新規構築モード]
    B -->|存在| D{フラグ}
    D -->|--add-plugin| E[プラグイン追加モード]
    D -->|--update-plugin| F[プラグイン更新モード]
    D -->|--sync-readme| H[README 同期モード]
    D -->|なし or 自然言語| I[ユーザに用途確認]
```

## モード A: 新規構築

### 必須入力

| 項目 | 説明 | 例 |
|-----|------|---|
| `name` | マーケットプレイス名（kebab-case） | `acme-claude-plugins` |
| `owner.name` | オーナー名 | `acme-corp` |
| `description` | 1〜2 文の概要 | "Acme Corp 内製 Claude Code プラグインマーケットプレイス" |
| `target-path` | 配置先（git リポジトリのルート） | `/path/to/repo` |

### 手順

1. `<target-path>` が存在しないか、空ディレクトリであることを確認
2. `<target-path>/.claude-plugin/` ディレクトリ作成
3. テンプレート [`../../../references/templates/marketplace/.claude-plugin/marketplace.json`](../../../references/templates/marketplace/.claude-plugin/marketplace.json) をコピー、プレースホルダ置換:
   - `{marketplace-name}` → `name`
   - `{owner-name}` → `owner.name`
   - `{description}` → `description`
4. テンプレート [`../../../references/templates/marketplace/README.md`](../../../references/templates/marketplace/README.md) を `<target-path>/README.md` にコピー、プレースホルダ置換
5. `.gitignore` を生成（`<Claude設定名>/.local/` 等を含む）
6. JSON valid 検証
7. Git 未初期化で本人が初期化を希望した場合だけ `git init` を案内する。実行の承認は別に確認する。

### 任意入力

| 項目 | 説明 |
|-----|------|
| `allowCrossMarketplaceDependenciesOn` | Claude Code の必須依存の提供元だけを Claude 用カタログのルートで許可する。任意参照は含めない |
| `marketplace-url` | リポジトリ URL（README に埋め込む。後から追加でも可） |

## モード B: プラグイン追加

### 必須入力

| 項目 | 説明 | 例 |
|-----|------|---|
| `plugin-name` | 追加するプラグイン名 | `dev-toolkit` |
| `description` | プラグインの 1〜2 文説明 | |
| `source` | プラグインのソース（通常は `./plugins/{plugin-name}`） | `./plugins/dev-toolkit` |

### 手順

1. `marketplace.json` を読込
2. `plugins[]` に既存エントリがないか確認（重複チェック）
3. **アルファベット順**で挿入位置を決定し、新エントリ追加:
   ```json
   {
     "name": "{plugin-name}",
     "source": "{source}",
     "description": "{description}"
   }
   ```
4. JSON 整合性検証
5. README 同期（[readme-sync.md](readme-sync.md) に従う）
6. プラグインの実体（`<source>/.claude-plugin/plugin.json`）が存在することを確認

### 注意

- バージョン情報は `marketplace.json` に **記載しない**（`plugin.json` から README 同期時に取得）
- 重複エントリは追加せず、ユーザに「更新モードに切り替えますか？」と確認

## モード C: プラグイン更新

### 必須入力

| 項目 | 説明 |
|-----|------|
| `plugin-name` | 更新対象プラグイン名 |
| 更新フィールド | `description` / `source` のいずれか |

### 手順

1. `marketplace.json` を読込
2. 該当エントリを特定（`name` で検索）
3. 指定フィールドを更新（既存値は上書き）
4. JSON valid 検証
5. README 同期
6. プラグインの `plugin.json` の `version` が変わっている場合は README のバージョン列も自動更新される

## モード D: 掲載解除（両ホスト共通）

### 必須入力

| 項目 | 説明 |
|-----|------|
| `plugin-name` | 掲載を外すプラグイン名 |
| `--host` | `claude`、`codex`、`both` のいずれか。実行中のホストから推測しない |

### 手順

1. [共通手順](../../../references/native.md) の `check.mjs` で両カタログと README を検査する。下記の安全装置を変更前に適用し、対象・承認・依存関係が不明なら停止する。
2. `--remove-plugin` で受け取った名前を `NAME` に、対象を `HOST` に指定し、`node "$TOOL" unregister --root "$ROOT" --name "$NAME" --host "$HOST"` をプレビューする。対象の登録先、表の掲載行、共有本体が保持されることを示す。
3. 選択先が未掲載、カタログと表が不一致、重複や競合がある場合は書き込まない。`both` は両方が整うまで一方も変更しない。Claude Code 掲載解除時は、掲載が残る同じカタログのプラグインが対象に依存する場合、依存元を示して停止する。文字列形式、提供元省略、同一カタログ指定が対象。未掲載の開発中プラグイン、別カタログの同名依存、Codex だけを解除する場合の Claude Code の依存は区別する。
4. 掲載解除の明示承認がある場合だけ、同じ引数に `--apply` を追加する。対象カタログと [README の掲載行](readme-sync.md) を一緒に変更する。本体は変更しない。競合時は差分を確認してから再試行する。
5. `check.mjs` を再実行する。選択外のカタログと表、共有本体の不変を確認し、対象と検査結果を作業 ID に記録する。

## モード E: README 同期のみ

### 必須入力

指定した `--host` の `marketplace.json` の現状から再生成する。

### 手順

1. `marketplace.json` を読込
2. 各プラグインの `plugin.json` を読込してバージョン取得
3. README のプラグイン一覧テーブルを再生成（[readme-sync.md](readme-sync.md) に従う）
4. その他必須セクション（マーケットプレイス追加方法・自動更新設定）が揃うかを検証

## 非対話モード（`--non-interactive`）

| 必須フラグ | 説明 |
|-----------|------|
| 全操作共通 | `--host claude`、`--host codex`、`--host both` のいずれか |
| 新規構築時 | `--name` `--owner` `--description` `--target-path` |
| 追加 | `--add-plugin <name>` `--description` `--source` |
| 更新 | `--update-plugin <name>` + 更新フィールド |
| 削除（メタデータのみ） | `--remove-plugin <name>` |
| 削除（ファイル本体含む） | `--remove-plugin <name>` `--also-delete-files` `--confirm-destructive`（**二段フラグ必須**） |
| README 同期 | `--sync-readme` |

すべての必須フラグが揃わない場合は対話なしでエラー終了する。

### 削除操作の安全装置（fail-closed）

`--also-delete-files` と `--confirm-destructive` はスキルで扱う別途の本体削除依頼に限り、`unregister` には渡さない。本体削除の依頼があれば掲載解除前に両フラグ、対象への明示許可、対象ディレクトリが当該リポジトリの該当プラグインだけであること、他の掲載先が残らないことを確認する。対話では本体削除を別に再確認する。不足・取消時は掲載も変更しない。非対話で片方のフラグだけなら `exit 1`。両方ともなければ本体削除を提示しない。

`--also-delete-files` は **単独では受け付けない**。`--confirm-destructive` の **二段フラグ** が揃った場合のみファイル本体削除を実行する。

| 受け取ったフラグ | 動作 |
|---------------|------|
| `--remove-plugin X` のみ | `marketplace.json` + マーケットプレイス README からエントリ削除（ファイル本体は保持） |
| `--remove-plugin X --also-delete-files` のみ | エラー終了（`--confirm-destructive` 必須） |
| `--remove-plugin X --also-delete-files --confirm-destructive` | 上記の全条件を満たし、掲載解除と再検査に成功したときだけ、別工程で許可済みの本体削除を実施する |

非対話モードでもファイル本体の完全削除は **二段フラグでガード** する。これにより上位スキル（`marketplace-publish` のフルオート等）が誤って広範な削除を実行することを防ぐ（ADR の安全装置原則）。

### `<target-path>` の検証（パストラバーサル対策）

新規構築モードの `<target-path>` は以下のいずれにも該当してはならない:

| 拒否対象 | 例 |
|---------|---|
| ルートおよびシステムパス | `/`, `/etc`, `/usr`, `/var`, `/bin`, `/sbin`, `/opt`, `/home/<user>`, `/Users/<user>` |
| Windows ドライブルートおよびシステム | `C:\`, `C:\Windows`, `C:\Program Files`, `C:\Users\<user>` |
| ホームディレクトリ展開先 | `~`, `~/`, `$HOME` |
| シンボリックリンクが上記を指す | realpath 解決後に上記いずれかに該当 |

実装時は `realpath` / `readlink` で正規化したうえで上記拒否リストと照合する（プラグイン直下 `${PLUGIN_DIR}/references/scripts/setup/teardown_venv.sh` と同様の 3 段ガード設計、ADR-024）。
