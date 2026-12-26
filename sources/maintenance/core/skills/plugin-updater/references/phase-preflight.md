# Claude Code の更新手順　A-0 と A の事前検証・対象収集

[実行順と共通の注意事項](phase-flow.md)

## Phase A-0: 事前検証

A-0 は Phase A の前に **以下の順序** で必ず実行する。

### A-0-1. 引数バリデーション

利用者自身の明示コマンドと実際の委譲元を照合する。`/update` は `target=current-project`、`/update-all` は `target=all`。`--dry-run` を指定した場合は `mode=dry-run`、省略した場合はコマンド側が `mode=normal` を明示する。引数は各 1 件だけ受け付ける。スキル名に続けて利用者が同名の操作を明示した場合は、同じコマンドとして引数を検査する。操作・対象不明、空・不足・重複・不正・不一致ならコマンドを案内してここで停止する。CLI 実行、設定の参照や更新には進まない。Phase G は実行後の失敗処理に限る。

呼び出し元コマンドから受け取った `target` 値を XR-1（[cross-cutting-rules.md](cross-cutting-rules.md)）の
ホワイトリスト `all` / `current-project` と照合する。
不正値の場合は以下のエラーで処理を中断する（後続フェーズには進まない）:

```text
エラー: 不正な target 値 "<value>" が指定されました。有効な値は all / current-project です。
```

### A-0-2. Claude Code CLI 存在チェック

`claude plugin --help` を実行し以下をすべて満たすことを確認する（`claude plugin --help` を選んだ
理由: `claude plugin` サブツリー全体の存在確認と必要サブコマンド存在確認を 1 回の呼び出しで
最小コストで行えるため）:

- exit code が 0
- 出力に正規表現 `^\s+marketplace\s+update\b` または `^\s+update\b` のいずれかが
  サブコマンド一覧行として現れる（行頭インデント + サブコマンド名 + 単語境界）。
  **OR 条件の意図**: 本プラグインは `claude plugin marketplace update` と `claude plugin update` の
  両方を使うが、CLI ヘルプではこれらがサブツリー別に列挙される（`marketplace` グループ配下に
  `update`、トップレベルに `update`）。両方の存在を厳密に AND 検証するとヘルプ出力フォーマットの
  CLI バージョン差に脆弱になるため、**いずれか一方が検出できれば `claude plugin` サブツリー自体は
  実装されていると判定し、欠落サブコマンドの不在は実行時の exit code で検知する** 二段防御戦略を採用。
  **片方のみが検出される場合の障害診断**: A-0-2 通過後に Phase B（`claude plugin marketplace update`）
  または Phase C/D/E（`claude plugin update`）で連続失敗が発生したら、当該サブコマンドの
  存在を個別確認する診断パスとして以下を実行することをユーザに推奨する INFO を Phase F-4 に
  併記する:
  - `claude plugin --help` で `update` 行を確認
  - `claude plugin marketplace --help` で `update` 行を確認

サブコマンド一覧形式の正規表現は **行頭が空白で始まり、サブコマンド名が単語境界で終わる**
パターンを採用。これにより、ヘルプ末尾の説明文中に `marketplace update` という単語が含まれる
だけのシムは **この照合をすり抜けてしまう可能性がある** が、説明文は通常インデントなしで
開始されるため、行頭空白パターンには通常ヒットしない。**精巧に偽装したシム**（行頭に空白を
入れて偽のサブコマンド一覧行を捏造する等）はこの照合では検出できない点に留意する。

いずれも満たさない場合は以下のエラーで処理を中断する:

```text
エラー: claude plugin CLI に必要なサブコマンドが見つかりません（または不正な実装の可能性）。
Claude Code のインストール状況と PATH を確認してください。
```

> **重要（CLI 真正性検証）**: 上記 A-0-2 の出力照合は **ヒューリスティックな補助** に
> 過ぎず、PATH 改変によるシムや精巧な偽装ヘルプには脆弱。CLI バイナリ自体の真正性検証は
> OS のパッケージマネージャ署名検証に依存する。具体的な検証コマンド例（`codesign -v` /
> `Get-AuthenticodeSignature` / `dpkg -V`）は [`architecture-decisions.md`](architecture-decisions.md)
> の **ADR-PU-002 Trade-offs 表（Linux/macOS/Windows 別の検証コマンド）** を参照。
> ユーザは利用前に `which claude` / `Get-Command claude` で実行バイナリの絶対パスを確認し、
> OS パッケージマネージャ管理下にあることを必ず確認すること（README「動作要件」参照）。

#### A-0-2 検証成功時の INFO（毎回必須提示）

A-0-2 が exit 0 + 必要サブコマンド検出の両条件を満たした場合、Phase A 開始前に **以下の手順で**
INFO を **毎回** 提示する（CLI バイナリ真正性が自動検証されていない事実をユーザに思い出させるため）:

1. **実行バイナリの絶対パス取得**: 以下のいずれかを環境に応じて実行する:
   - POSIX: `command -v claude` または `which claude`
   - PowerShell: `Get-Command claude | Select-Object -ExpandProperty Source`
2. 取得した絶対パスに **XR-3 サニタイズを適用**（特に `<user-home>` マスクで Windows の
   `C:\Users\<USER>\AppData\...\claude.exe` 等のユーザー名を伏字化）してから INFO 文言に
   **埋め込んで** 提示する:

```text
INFO: claude plugin CLI の存在を確認しました（実行バイナリ: <絶対パス>）。
   バイナリ真正性は本コマンドでは検証していません。
   このパスが想定の場所（OS パッケージマネージャ管理下）にあるか必ず確認してください。
   PATH 改変・シム差し替え攻撃を防ぐ追加手段として、ADR-PU-002 Trade-offs の検証コマンド
   （`codesign -v` / `Get-AuthenticodeSignature` / `dpkg -V`）の実行を推奨します。
```

絶対パス取得自体が失敗した場合（PATH 不整合等）はその旨を INFO に含めて続行する（A-0-2 自体は
exit 0 で通過しているため処理は中断しない）。

---

## Phase A: 対象収集（読み取りのみ・dry-run 時も全手順通常実行・変更系 CLI のみ省略）

### target による収集範囲

| target | 収集対象 |
|--------|---------|
| `all` | マーケットプレイス一覧 + User / Project / Local の全 `enabledPlugins` |
| `current-project` | Project / Local の `enabledPlugins` のみ（`<repo>` 配下の settings のみ） |

### 設定を読む前の導入先の列挙

対象の CLI と同じ環境で設定の起点 `<config>` を確定する。[ホスト別の補足](../../../references/host.md) の「利用者の設定の場所」に従い、場所を変える環境変数が明示されていればその絶対パス、未設定の場合だけ既定の場所を使う。空・相対パス・不在・リンク・CLI と同じ起点か確認不能の場合は停止する。別のプロフィールへ切り替えない。導入記録と User 設定は同じ起点に固定する。

1. [A-Repo](phase-validation.md) で実行場所を確認する。`current-project` でリポジトリ外の場合はここで停止する。
2. [A-3-1〜A-3-3 の検査](phase-scope.md) をこの時点で行い、導入記録のサイズ、版、スコープ、案件パスを検証する。記録がない場合や検証できない場合は更新を見送る。
3. `all` は現在地に関係なく、登録された全案件のうち検査済みで実在する `projectPath` を正規化して重複を除き、各案件を次表の `<対象案件>` とする。`current-project` は現在の `<repo>` だけを対象とし、別案件の設定を読まない。
4. A-Sec の抽出結果を案件とスコープごとに分けて保持し、同名の登録を他の案件やスコープに流用しない。再検査では導入先の列挙からやり直し、差分があれば再承認を求める。

### 収集項目

| 項目 | 取得元 | 取得方法 | target=current-project |
|-----|-------|---------|----------------------|
| マーケットプレイス一覧 | Claude Code CLI | `claude plugin marketplace list` | スキップ |
| User プラグイン | `<config>/settings.json` の `enabledPlugins` | `enabled-plugins.mjs --user` で登録名を状態別に抽出（A-Sec 手順に従う） | スキップ |
| Project プラグイン | `<対象案件>` の `<案件の設定>/settings.json` の `enabledPlugins` | 同上 | 実行 |
| Local プラグイン | `<対象案件>` の `<案件の設定>/settings.local.json` の `enabledPlugins` | 同上 | 実行 |

> 導入先の列挙だけでは更新対象にならない。最終的な C/D/E への振り分けは A-3 で確定する。

`settings.json` 系は [A-Sec 手順](phase-secret-filter.md) のスクリプトで検査し、設定原文を会話に取り込まない。

> **`marketplace list` 出力の取り扱い禁止事項**: `claude plugin marketplace list` の出力には
> ユーザが `https://<TOKEN>@github.com/...` 形式で MP 登録した場合に URL 埋め込みトークンが
> 含まれる可能性がある。以下を厳守する:
> 1. **MP 名のみを抽出**して内部処理に使用する（URL 列はメインコンテキストに保持しない）
> 2. **Phase F-2 の備考列に URL 列の生出力を流用しない**（`marketplace list` の生 URL 行は
>    決して備考に貼り付けない）
> 3. **A-0-2 INFO や Phase F の任意の出力に URL 列を含めない**（`marketplace list` 出力は
>    Phase A 内部の MP 名抽出処理のみで利用）

[次の手順　A-Sec の機密情報の除外](phase-secret-filter.md)
