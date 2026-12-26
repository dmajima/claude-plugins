# ADR 0001　配布形式と配布先

| 項目 | 内容 |
|---|---|
| 状態 | 採用（フェーズ 1 で実装）。公開は全フェーズの後、利用者本人のマージによる |
| 適用範囲 | このマーケットプレイスの全てのプラグイン |

## 背景

旧構成は、1 つの `plugins/<名前>/` を Claude Code と Codex の両方が読む。ホストを足すたびに、同じディレクトリに別の manifest とフックの設定を足すことになり、一方のための変更がもう一方の公開範囲を変え得る。

ホストに依存しない規格として [Agent Plugins](https://github.com/agentplugins/agent-plugins-spec) があり、Codex と GitHub Copilot CLI が読む。Claude Code の公式資料に、この規格への言及はない。

## 決定

1. 配布先を `portable`（標準版）・`codex`・`copilot`・`claude-code` の 4 つにする。
2. `portable`・`codex`・`copilot` は Agent Plugins **v1.0.0** の標準構成とし、`codex` と `copilot` には各社の拡張を加える。`claude-code` は Claude Code のネイティブ形式とし、標準 manifest を置かない。
3. 標準版はどのカタログからも参照せず、ディレクトリとして公開する。Copilot CLI 版は、標準版と共用せず、対象に `copilot` を含む全てのプラグインに生成する。
4. 固定した規格のコミットと取得日は [固定した規格](../restructure/standards.md) に、ホストごとの事実と実測の結果は [互換表](../restructure/compatibility.md) に記録する。

v1.1.0 を採らない理由は 2 つある。Codex は `$schema` が v1.1.0 のパッケージを読み込まない。v1.1.0 の標準 Hooks は、実行を止めない通知を返せない。どちらかが変わったときに、独立した設計変更として評価する。

## 結果

- 新しく作るプラグインは、v1.0.0 のパッケージでも、ルートの `assets/` と `hooks.json` を使わない。v1.1.0 が予約しているためである。
- Codex は、標準形式のフックを 0.175.0 から読む。それより古い版では、フックが警告なしに 0 件になる。
- Codex の既存の利用者は、切替のときにフックの再承認が要り、データ領域が変わる。

## 退けた案

- **v1.1.0 を採る**　Codex が読み込まない。
- **標準版を Copilot CLI 版と共用する**　フックの有無や frontmatter がホストで違うので、共用すると、どちらかのために内容を削ることになる。
