# skill-router 2.2.3 の基準

基準のコミットは main の `b6e8cfa4`、`plugins/skill-router` の tree は `2352cb79`。採取は 2026-12-27。フックを直接起こした結果は、Windows 11 と Debian 12 で同じだった（標準出力の改行だけが違う）。

## 発見一覧

| ホスト | Skill | コマンド | 役割定義 |
|---|---|---|---|
| Claude Code 2.1.358 | 2 件（全て） | `router-embedding-cache`・`router-rebuild`・`router-status`・`router-toggle` | 無い |
| Codex 0.180.0 | 2 件（全て） | 現れない | 無い |

## フック

どちらも、実行を止めない（終了コード 0）。

| 場面 | 結果（両ホスト） |
|---|---|
| セッションの開始（Claude Code は `startup`・`resume`・`clear`） | 何も出さず、索引と、標準ライブラリだけの Python の環境を作る |
| 導入済みの Skill の説明に合う入力 | モデルに届く。Skill の名前、信頼度、一致した語の点数を渡す。呼び方は、ホストの書き方（`/demo:…` と `$demo:…`）になる |
| 合わない入力、索引がまだ無い | 何も出さない |
| `disabled` の印がある | 索引作りも推薦も行わない |

実機で、推薦の文がモデルに届いたか:

| 入力 | Claude Code（Windows・Debian） | Codex（Debian） | Codex（Windows） |
|---|---|---|---|
| Skill の説明文に引用してある言い方（「インデックスを再構築」） | 届く | 届く | 届かない |
| 評価例にだけある言い方（「skill-router の状態を表示して、推薦を無効にして」） | 届く | 届く | 届かない |

Codex の Windows で届かないのは、環境を作る Python に `python3` を先に選び、この端末ではそれが動かないため（作りかけの環境だけが残る）。Claude Code の Windows は Git Bash から起こすので、`python` を先に選ぶ。

所要時間は、Windows で索引作りが 0.6〜0.8 秒、推薦が 0.3〜0.5 秒。Debian ではどちらも 0.2 秒まで。

## 設定と状態

置き場は、Claude Code では `CLAUDE_PLUGIN_DATA`（無ければリポジトリかホームの `.claude/.local/plugins/skill-router/`）、Codex では `CODEX_HOME` の下の `.local/plugins/skill-router/`。
作るものの一覧は `events-*.json` の `state`、置き場の決め方は [現行の保存先の一覧](../../../docs/restructure/inventory-storage.md) の 1.3 節にある。

## 未確認

- 実際のモデルが、推薦を読んで Skill を起動すること。模擬のモデルに届いた要求に、通知の標識（`[skill-router`）があることまでを確かめた
- 任意の埋め込み（依存の取得とモデルの取得を伴う）。基準では有効にしていない
- デスクトップアプリ、macOS
