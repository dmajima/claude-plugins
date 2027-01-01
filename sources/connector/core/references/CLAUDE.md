# connector references/

エージェントが connector プラグインで外部サービス操作を行う際に従う原則とナビゲーション。

## 目的と範囲

このディレクトリは connector プラグイン横断の **SSOT（唯一の情報源）** を集約する。認証事前確認・API アクセス安全原則・委譲/サブエージェントプロトコル・投稿署名・レンダリングルールを含む。スキル固有の手順・API 仕様は各 `skills/{skill}/references/` 配下にある。

## 原則

1. **SSOT 優先**: 本ディレクトリの各ファイルが正典。スキル側ドキュメントは SSOT を参照し、重複記述しない
2. **API を呼ぶ前に認証事前確認**: 全スキルは [credentials-precheck.md](credentials-precheck.md) セクション 1 の解決順序を必ず通る（credentials-manager はオプション。未解決時は本人による設定を案内し、委譲先では未実施理由を返す）
3. **安全原則の全適用**: 外部 API アクセスは [safe-api-access.md](safe-api-access.md)（ホワイトリスト・シークレット取り扱い・HTTP エラー分岐・書き込みゲート・外部由来テキスト境界）に必ず従う
4. **呼び出し方式の使い分け**: 書き込みの委譲 = スキルの起動（[delegation-interface.md](delegation-interface.md)）/ 後続フローのある読み取り = サブエージェントへの委譲（[subagent-protocol.md](subagent-protocol.md)）。機能の名前は [ホスト別の補足](host.md) にある
5. **スクリプトは `scripts/` に集約**: プラグイン共通の実行可能ファイルは [scripts/](../scripts/CLAUDE.md) 配下にのみ配置。Python の依存の一覧はプラグインで 1 つ
6. **README.md 参照禁止**: `README.md` は人間向け資料であり、エージェント動作で参照してはならない

## ナビゲーション

| タスク | 最初に読む | 次に読む |
|-------|----------|---------|
| **認証情報を確認・取得する** | [credentials-precheck.md](credentials-precheck.md) | `scripts/credentials/`（照合・保存の実装） |
| **外部 API を呼び出す** | [safe-api-access.md](safe-api-access.md) | 各スキルの `references/api-*.md` |
| **他プラグインへ write 操作を提供する** | [delegation-interface.md](delegation-interface.md) | 各スキル SKILL.md の委譲操作テーブル |
| **他プラグインへ read 操作を提供する** | [subagent-protocol.md](subagent-protocol.md) | セクション 5 の操作別パラメータ |
| **投稿本文を組み立てる** | [signatures.md](signatures.md) | `rendering/` の対象サービス別ルール |
| **作業フォルダを作る・再開する** | [service-context.md](service-context.md) | [作業 ID と進捗の手順](../scripts/_shared/work/guide.md) |
| **Git の外・コミットなし・detached HEAD・Node.js なしの場所で進める** | [service-context.md](service-context.md)「作業 ID を採れないとき」 | ailead と ProjectBoard は `references/setup.md` |
| **Python スクリプトを実行する** | [作業用仮想環境](../scripts/CLAUDE.md#作業用仮想環境) | 使うスキルの `references/setup.md` |
| **ホストで違うことを確かめる** | [host.md](host.md) | — |

## ディレクトリ構成

| パス | 種別 | 参照タイミング |
|------|------|-------------|
| `service-context.md` | 操作 ID・引数・作業先と、作業 ID を採れないときの進め方の SSOT | 全スキルの最初 |
| `local-preflight.md` | 接続しない事前確認 | 操作の種別と承認の要否だけを調べるとき |
| `credentials-precheck.md` | 認証解決の SSOT | 全スキルの Step 1（API 呼び出し前に必ず） |
| `safe-api-access.md` | 安全原則の SSOT | 外部 API を呼ぶすべての操作 |
| `delegation-interface.md` / `subagent-protocol.md` | 呼び出しプロトコルの SSOT | 他プラグインとの連携時 |
| `signatures.md` | 投稿署名の SSOT | 書き込み操作時 |
| `rendering/` | レンダリングルール | render-check 実行時 |
| `host.md` | ホスト別の補足 | 起動の書き方、質問・委譲の機能の名前を確かめるとき |
| `../scripts/` | プラグイン共通スクリプト | 認証照合/保存・作業 ID と進捗・Python の環境・PowerShell 経由の Python 起動 |
