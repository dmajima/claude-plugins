# 必須の機能と、試験の計画

試験の番号は、設計書 第2版の 9.2 節の `V100` 系列。試験を持たない要求を残さない。

## 1. 段

| 段 | 試すもの | 動かす場所 |
|---|---|---|
| (a) | 生成器と `validate` などの、作る側の静的な検査。共有スクリプトの単体 | CI（Windows と Linux） |
| (b) | 参照用の読込器と、模擬の MCP。配布物を規格どおりに読むと、期待の結果になるか | CI（Windows と Linux） |
| (c) | 実機の Claude Code・Codex・Copilot CLI | 手元。隔離した設定で行い、台帳に記録する |

(c) は、模擬のモデルを使うもの（経路の確認）と、実際のモデルを使うもの（発見から成果物まで）に分ける。後者は、利用者の認証が要る。

## 2. 必須の機能

| プラグイン | 必須の機能 |
|---|---|
| `example`（検体） | Skill `inspect`、MCP サーバー `local-inspector`（Codex・Claude Code・標準版・Copilot CLI）、フック `edit-advice`（Claude Code・Codex） |
| `extension-toolkit` | Skill 13 件、フック `edit-advice`・`commit-check`・`stop-check`（Claude Code・Codex） |
| ほかの 12 プラグイン | Skill の全件（[対象表](targets.md)）。フックを持つ 4 プラグインの必須機能は、**未決定**。それぞれを切り替える前に、利用者が決める |

## 3. 試験

| ID | 要求 | 段 | 対象 | フェーズ 1 で行うこと | 置き場 |
|---|---|---|---|---|---|
| V100-01 | 規格への適合、名前、リリース条件 | (a)(b) | 全プラグインの標準版・Codex 版・Copilot CLI 版 | example・extension-toolkit で (a)(b) の全て | `generator/standard`、`reader/manifest` |
| V100-02 | パスの封じ込め、空白と日本語、読み取り専用 | (a)(b)(c) | `example`。Windows と Linux | (a)(b) の全て。(c) は空白と日本語のパスだけ | `generator/paths`・`trust`、`reader/paths`、`setup` |
| V100-03 | Skill の発見と検査、本文の安全 | (a)(b)(c) | `example` と、各プラグインの代表 1〜2 件 | (a)(b) の全て | `generator/skills`、`reader/skills` |
| V100-04 | stdio の実行境界 | (b)(c) | `example` | (b) の全て | `reader/stdio` |
| V100-05 | リモート接続 | (b)(c) | `example` | (b) の全て | `reader/remote` |
| V100-06 | 配布先ごとの構成、`interface`、MCP の変換、重複実行 | (a)(c) | `example`・extension-toolkit | (a) の全て | `generator/hosts`、`generator/mcp` |
| V100-07 | 通知の宛先と到達、新旧の構成の判別 | (c) | extension-toolkit | 模擬のモデルで、2 ホスト × 2 OS。共通処理の単体は (a) として確かめる。実際のモデルは、利用者に依頼する | `hosts`、`hooks` |
| V100-08 | 失敗時の扱い、守り、ランチャーの防護 | (c)。ランチャー単体と `host.md` は (a) も | 助言は extension-toolkit。守りは、守りを持つプラグイン | ランチャー単体（守りの終了コードを含む）と `host.md`、助言の共通処理。守りの実機は、それを持つプラグインの切替の前 | `launch`、`hooks`、`generator/hosts`。実機は `hosts/guard` |
| V100-09 | 独立した導入 | (c) | 全プラグイン | 行わない（フェーズ 3） | — |
| V100-10 | 生成の再現性、適用と復元、版、公開範囲、操作 | (a) | 全プラグイン | example・extension-toolkit で全て | `generator/` の各ファイル |
| V100-11 | 更新と復旧 | (c) | extension-toolkit と、状態を持つプラグイン | 行わない（フェーズ 3）。`withdraw` の動作は V100-10 で確かめる | — |
| V100-12 | 進捗と引き継ぎ、保存先の境界 | (c) | extension-toolkit、検体 | 実機の要らない部分を (a) として確かめる | `work/handover`、`work/home`、`setup` |
| V100-13 | 公開の判定 | (a) | 全プラグイン | example・extension-toolkit で全て | `generator/release`、`publish` |
| V100-14 | 作業 ID | (a)(c) | 共有のスクリプト。Windows と Linux | (a) の全て | `work/numbering` |
| V100-15 | 設定と再実施 | (a)(c) | 共有のスクリプト、検体 | (a) の全て | `work/reuse` |
| V100-16 | カタログの参照先と取り違え | (a)(c) | `example` | (a) の全て | `generator/catalog`、`check` |
| V100-17 | MCP の世代と tools | (b)(c) | `example` | (b) の全て | `reader/names`、`mcp` |

置き場は `tests/v100/` からの相対。番号を持たない試験は、`check`（リポジトリ全体の検査が、旧構成の規則を保つこと）、`checks`・`license`（同梱の Python）、`tooling`（Schema の写しと取り決めの文書）にある。

## 4. 判定

| 区分 | 台帳の値 | 掲載できるか（既存の 2 ホストの必須機能） |
|---|---|---|
| 実測合格 | `pass` | できる。対応と表記した OS とホストの面の全てで、同じ tree SHA の合格が要る |
| 制限付き承認 | `limited` | できない（任意の機能なら、影響と代わりの手順を承認待ちに書いて掲載できる） |
| 未対応 | `unsupported` | できない |
| 未実施 | `not-run` | できない |
| 不合格 | `fail` | できない |
| 対象外 | `not-applicable` | 合否に数えない |

標準版の公開と Copilot CLI 版の掲載は、(a) と (b) の合格で行う。Copilot CLI は、実測するまで「未実測」と明記する。
期待値は、設計と規格の文面から先に決める。試験が落ちたときに、期待値を結果に合わせて変えない。

## 5. 実際のモデルを使う試験（利用者への依頼）

AI は、認証情報を設定しない。次の手順を利用者が行い、結果を受け取るまで「未実施」とする。手順の詳細は [tests/v100/README.md](../../tests/v100/README.md) の「実際のモデルでの確認」。

| 試験 | 代表 | 合格 |
|---|---|---|
| V100-07 | 編集直前の案内。モデルに、受け取った標識を答えさせる | 3 回のうち 2 回以上 |
| V100-03 | `native-toolkit` を明示して、プラグインの雛形をプレビューさせる | 同上 |

## 6. フェーズ 2 と 3 で足すもの

- フェーズ 2: プラグインを取り込むたびに、そのプラグインを V100-01・03・06・10・13 の対象に加える。フックを持つものは、共通処理の単体と、守りのランチャーの目印を加える。
- フェーズ 3: (c) の全て。候補のブランチを GitHub から登録する経路（V100-09・11）、候補のカタログでの取り下げと再配布。
