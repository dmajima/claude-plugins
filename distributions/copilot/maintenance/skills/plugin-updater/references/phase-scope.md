# Claude Code の更新手順　A-3 の対象スコープの決定

[実行順と共通の注意事項](phase-flow.md)

## Phase A-3: スコープ判定（installed_plugins.json による）

### A-3 が解決する問題

`enabledPlugins`（settings.json）は **そのスコープにおける有効/無効フラグ** であり、
プラグインが **どこに（user / project / local のどの projectPath に）インストールされたか** を
表現しない。`scope=project|local` のプラグインは `<config>/plugins/installed_plugins.json` の
`projectPath` フィールドが **真のインストール先** を示す。

A-3 は `installed_plugins.json` を **スコープ判定の SSOT** として読み取り、`target` パラメータに
応じて各エントリを分類する。

#### target=all の場合（全プロジェクト更新）

| 判定 | 扱い |
|------|------|
| `projectPath` のディレクトリが実在する project/local エントリ | Phase D / E の更新対象（当該 `projectPath` で CLI を実行） |
| `projectPath` のディレクトリが実在しない project/local エントリ | **Skipped（projectPath ディレクトリ不在）** |
| `scope=user` のエントリ | Phase C の更新対象 |
| `installed_plugins.json` に存在しない `enabledPlugins` エントリ | **Skipped（未インストール）** |

#### target=current-project の場合（現在のプロジェクトのみ）

| 判定 | 扱い |
|------|------|
| 現在の `<repo>` と一致する `projectPath` を持つ project/local エントリ | Phase D / E の更新対象 |
| `projectPath` が現在の `<repo>` と不一致な project/local エントリ | **Skipped（現在のプロジェクト外）** |
| `scope=user` のエントリ | スキップ（Phase C 自体が `target=current-project` では非実行） |
| `installed_plugins.json` に存在しない `enabledPlugins` エントリ | **Skipped（未インストール）** |

設計判断は ADR-PU-009 / ADR-PU-015 を参照。

A-3-1 から A-3-3 は Phase A の設定収集前に実行する。A-3-4 と A-3-5 は同じ導入記録を使い、案件とスコープを特定した後に有効状態を照合する。

### A-3-1. installed_plugins.json の Read

`<config>` は [Phase A](phase-preflight.md) で確定した CLI の設定起点。導入記録がそこになくても他の起点を探さない。

| 項目 | 値 |
|------|-----|
| 読み取りパス | `<config>/plugins/installed_plugins.json` |
| 読み取り方式 | **ファイルの全文読み込み可**（機械生成ファイルで `mcpServers` / `apiKeyHelper` 等の機密キーを構造的に含まないため。**前提**: ADR-PU-009 Trade-offs に列挙された現行スキーマフィールド `scope` / `projectPath` / `installPath` / `version` / `installedAt` / `lastUpdated` / `gitCommitSha` / `entryDeclarations` のみが含まれること。スキーマ変更時は ADR-PU-009 Future Direction を参照） |
| **ファイルサイズ上限** | **4000 行 または 1 MB のいずれか先に到達した時点でフェイルクローズ** とする（DoS 抑止 / CWE-400）。超過時はサイズ超過を報告し、対象を確定できないため更新を見送る。読み取り時に 4000 行の上限を指定し、戻り値が打ち切られた場合は超過とみなす |
| ファイル不在時 | スコープを確定できないため更新を見送り、導入記録の再確認を案内する |

> **ホワイトリストピックアップ（必須・CWE-20 対策）**: Read 直後、各 `<plugin>@<mp>` 配列要素から
> **`scope` と `projectPath` の 2 フィールドのみ** を抽出した派生オブジェクトを構築し、以降の処理は
> 派生オブジェクトに対してのみ行う。`installPath` / `installedAt` / `lastUpdated` / `gitCommitSha` /
> `version` / `entryDeclarations` および攻撃者が注入する可能性のある未定義フィールド（`description` / `notes` 等の任意長
> 値）はメインコンテキストに保持しない。これにより、将来 Claude Code がスキーマ拡張した際に新規
> フィールドが意図せずコンテキスト混入する経路を構造的に遮断する。
>
> `entryDeclarations.relativeSource` は、カタログの中のプラグインの置き場（`./plugins/<名前>`、
> `./distributions/claude-code/<名前>` など）。配布の形が変わると値も変わるので、対象の判定に使わない。

### A-3-2. スキーマバージョン検証

```text
expected: { "version": 2, "plugins": { "<plugin>@<mp>": [ {scope, projectPath?, ...}, ... ] } }
```

- `version` フィールドが整数 `2` でない場合（`null` / 文字列 / 不在 / `1` / `3` 以降）は **未対応スキーマ**
  として更新を見送り、未対応の版であることを明示する。
- 将来 `version` が増加した場合に備え、本プラグインを更新してから再実行するようユーザに促す。

> 不在・サイズ超過・未対応の版では、有効化設定だけから導入範囲を推測しない。

### A-3-3-pre. `projectPath` のパス検証（XR-1 パス検証の対称適用・必須）

`<repo>` 側は XR-1 のパス検証を A-Repo で適用済みだが、`projectPath` 側は外部入力
（`installed_plugins.json` 由来）であり、ホームディレクトリ上のファイルが他プロセスに改変された場合の
攻撃面となる。比較前に **`projectPath` に対しても XR-1 のパス検証を対称的に適用** する（CWE-22 / CWE-706 防御）:

| 検証項目 | 判定 |
|---------|------|
| `..` を含まない | 含めば当該エントリを Skipped（不正な projectPath）として除外 |
| 改行・null 文字・制御文字（`\x00`〜`\x1F` / `\x7F`）を含まない | 含めば除外 |
| **長さ上限** | 4096 文字超過で除外（OS 依存の現実的なパス上限） |
| 末尾の連続空白を含まない | 含めば除外（NTFS の trailing-space 詐称対策） |
| Windows 拡張長プレフィックス `\\?\` で始まらない | 始まれば除外（`\\?\C:\repo\..\evil` 系の正規化バイパス対策） |
| Windows UNC パス（`^\\\\` で始まる）でない | UNC ならば除外（リモート共有経由の信頼境界外） |
| 絶対パス | Windows: 正規表現 `^[A-Za-z]:[\\/]`、POSIX: `^/`。相対パスならば除外 |

検証に失敗したエントリは **Skipped（不正な projectPath）** として記録し、`<repo>` との比較には
進めない。XR-1 のパス検証は SSOT として [`cross-cutting-rules.md`](cross-cutting-rules.md) を参照する
（規則本体を本ファイル内で再定義しない）。

### A-3-3. `<repo>` および `projectPath` の正規化

`projectPath` の文字列比較に先立ち、両者を **同一 OS 判定で対称的** に正規化する:

| 実行 OS | 正規化手順 |
|---------|----------|
| **Windows** | (a) `/` を `\` に置換、(b) 末尾区切り削除（ルートは 1 文字残す）、(c) ASCII 範囲で `tolower`（NTFS 大文字小文字非区別に整合） |
| **POSIX** | (a) 末尾 `/` 削除（ルートは 1 文字残す）、(b) 大文字小文字を維持。**`\` の `/` 置換は行わない**（POSIX で `\` はファイル名として合法な文字のため、変換すると別パスと誤一致するリスクがある） |

正規化は `<repo>` と `projectPath` の **両方に同じ手順** を適用したうえで文字列比較する。
両者で異なる OS の手順を混在させない。

> **シンボリックリンク・ジャンクション**: XR-1 のパス検証で既に拒否済み（`<repo>` は
> 通常ディレクトリのみが採用される）。`projectPath` 側についてはユーザの過去のインストール時点の
> パスがそのまま記録されているため、シンボリックリンク経由でインストールされた稀ケースでは
> 文字列一致しない可能性がある（Skipped として扱われる安全側の動作）。実害は「更新できないので
> ユーザが手動で `/plugin update` を実行する必要がある」のみで、誤更新は発生しない。

> **POSIX で `\` を含む `projectPath` の扱い**: WSL 経由インストール時の誤記等で `projectPath` に
> backslash が混入したケースは「正規化しても `<repo>` と一致しない可能性が高い」ため、結果的に
> Skipped（現在のプロジェクト外）として扱われる。これは誤更新を防ぐ安全側の動作であり、ユーザは
> 該当 `projectPath` のディレクトリで再インストールするか `enabledPlugins` を整理することで解消できる。

### A-3-4. エントリ突合と分類（交差集合方式）

> **交差集合の必須性**: 候補集合は **「enabledPlugins ∩ installed_plugins.json」の交差集合のみ** を
> 採用する。`installed_plugins.json` のみに存在し `enabledPlugins` に登録されていないキーは
> A-3-5 の「enabledPlugins 未登録」として Skipped とし、CLI には到達させない。これにより、
> `installed_plugins.json` 単独に攻撃者が細工キーを注入しても、A-1（settings.json）を経由しない
> ルートで CLI に到達することはできない（XR-1 二重防御の構造化）。

`installed_plugins.json["plugins"]` の各キー `<plugin>@<mp>` について、配列の各要素を以下のように分類する:

```text
for plugin_at_mp, entries in installed_plugins["plugins"].items:
    plugin, mp = plugin_at_mp.split("@", 1)
    # XR-1 の入力検証は A-1 で済んでいるが、installed_plugins.json 由来の値は
    # 未検証のため A-3 でも再度 XR-1 を適用してから採用する
    if XR-1 不合致:
        記録: Skipped（不正な名前: installed_plugins.json 由来）
        continue
    for entry in entries:
        scope = entry["scope"]
        if scope == "user":
            if target == "all":
                候補に追加: (scope=user, plugin, mp)
            # target=current-project の場合は user スコープをスキップ
        elif scope in ("project", "local"):
            project_path = entry.get("projectPath")
            if not project_path:
                記録: Skipped（installed_plugins.json projectPath 欠落）
                continue
            if target == "all":
                # ディレクトリ存在確認のみ（<repo> との一致は不要）
                if ディレクトリが実在する(正規化(project_path)):
                    候補に追加: (scope, plugin, mp, project_path)  # project_path を保持
                else:
                    記録: Skipped（projectPath ディレクトリ不在）
            elif target == "current-project":
                # 現在の <repo> と一致チェック（従来の挙動）
                if 正規化(project_path) == 正規化(<repo>):
                    候補に追加: (scope, plugin, mp)
                else:
                    記録: Skipped（現在のプロジェクト外）
            # projectPath 値はメインコンテキストに保持しない（XR-3 サニタイズの C:\Users\... マスク方針に整合）
        else:
            記録: Skipped（未知の scope 値）
```

> **`target=all` でのディレクトリ存在確認**: `projectPath` のディレクトリが実在するかどうかは
> XR-1 パス検証（A-3-3-pre）通過後に確認する。実在判定は
> `test -d <path>`（Bash）/ `Test-Path <path>`（PowerShell）などで行う。
> `projectPath` は正規化済みかつ XR-1 パス検証済みであるため、コマンドインジェクションのリスクは排除済み。

### A-3-5. settings.json の `enabledPlugins` と突合（disabled 除外）

A-3-4 で抽出した候補に対し、Phase A の同じ案件・同じスコープの A-Sec 出力だけを確認する。`enabled` の識別名だけを更新候補とする。`disabled` は無効、`invalidValues` は不正な値型、どの一覧にもない識別名は未登録として個別に除外する。

| `enabledPlugins[<plugin>@<mp>]` の値 | 扱い |
|--------------------------------------|------|
| `true` | Phase B-1 結果が OK / 部分失敗（許容）/ 全体失敗（警告付き継続）の MP 配下なら C/D/E の更新対象 |
| `false` | **Skipped（disabled）** として記録（リトライ対象外） |
| `null` | **Skipped（disabled / 無効と同等扱い）** として記録（リトライ対象外） |
| 不正な値型 | **Skipped（不明な値型）** として記録（値は表示しない） |
| キー欠落 | **Skipped（enabledPlugins 未登録）** として記録（リトライ対象外） |

> **enabledPlugins 未登録の意味**: `installed_plugins.json` に存在するが `enabledPlugins` にキーが
> 存在しない場合、Claude Code 仕様上「インストール済みだが当該スコープでは未有効化」を意味する。
> 当該プラグインを更新すべきか不明確であり、ユーザの明示的な有効化を促すため Skipped 扱いとする
> （誤って予期しない hooks / MCP を引き込まない安全側の動作）。

### A-3 から派生する Skipped 区分（リトライ対象外）

A-3 が確定した時点で、以下の Skipped 区分が派生する。**いずれも Phase G リトライ対象から除外** する。
備考列の定型文は [`output-formats.md`](output-formats.md) の「F-3 備考列の Skipped 区分定型文」表が SSOT。

| 区分 | 発生条件 | 備考列定型文（output-formats.md SSOT より） |
|------|---------|------------------------------------------|
| **Skipped（projectPath ディレクトリ不在）** | `target=all` かつ `projectPath` のディレクトリが実在しない | `projectPath のディレクトリが存在しないためスキップしました` |
| **Skipped（現在のプロジェクト外）** | `target=current-project` かつ `projectPath != <repo>` | `現在のプロジェクト外にインストールされたプラグインをスキップしました` |
| **Skipped（未インストール）** | 共通 | `installed_plugins.json に該当エントリがありません` |
| **Skipped（disabled）** | 共通 | `enabledPlugins で false / null のため対象外` |
| **Skipped（enabledPlugins 未登録）** | 共通 | `当該スコープの enabledPlugins に未登録` |
| **Skipped（projectPath 欠落）** | 共通 | `project / local スコープに projectPath が記録されていません` |

> **リトライ対象外の根拠**: これらの Skipped は「設定の問題」（enabledPlugins 編集 /
> `/plugin install` / ディレクトリ復元 等）でしか解消しない永続的状態であり、CLI のリトライでは
> 回復しないため Phase G の対象としない。Missing と同様の扱い（ADR-PU-007 / ADR-PU-009）。

### A-3-6. Phase F-4 アクション提示の追加

A-3 由来の Skipped が 1 件以上発生した場合、Phase F-4 の「次のアクション」に以下を追記する。
**注意**: アクション文言中で `projectPath` の **実値を出力しない**。「その `projectPath` のディレクトリ」
のように一般語で表現し、実値を出力する場合は **必ず XR-3 サニタイズ（`<user-home>` マスク）を
通したうえで** 出力する。

- **Skipped（projectPath ディレクトリ不在）が 1 件以上**: 「該当 projectPath のディレクトリが
  存在しません。ディレクトリを復元するか、`enabledPlugins` から該当エントリを除外してください」
- **Skipped（現在のプロジェクト外）が 1 件以上**（`target=current-project` の場合のみ）:
  「全プロジェクトのプラグインを更新したい場合は `/update-all` を実行してください」
- **Skipped（未インストール）が 1 件以上**: 「該当エントリを `enabledPlugins` から除外するか、
  `claude plugin install <plugin>@<marketplace>` でインストールしてください」
- **Skipped（disabled）/（enabledPlugins 未登録）が 1 件以上**: 「該当プラグインを有効化したい
  場合は `/plugin` で有効化してください」

[次の手順　B〜G の更新・結果報告・失敗対応とドライラン](phase-update.md)
