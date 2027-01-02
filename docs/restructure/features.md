# 機能表（目標と実測）

ホストの面・OS・導入経路ごとの目標と、実測の結果。結果の正本は[台帳](../releases/)で、この表は読みやすくまとめたもの。食い違うときは、台帳を正とする。

## 1. 組み合わせ

| ホスト | 面 | OS | 導入経路 | 目標 |
|---|---|---|---|---|
| Claude Code | 端末 | Windows 11（Git Bash あり）、Linux | カタログ（ローカルのディレクトリ、GitHub） | 対応 |
| Claude Code | デスクトップアプリ | Windows 11（Git Bash あり）、Linux | 同じ | 対応 |
| Claude Code | — | Windows（Git Bash なし） | — | 対象外。助言は通り、守りを持つプラグインは導入しない |
| Codex | CLI | Windows 11、Linux | カタログ（ローカルのディレクトリ、GitHub） | 対応 |
| Codex | desktop（手動導入） | Windows 11、Linux | 手動 | 対応 |
| Copilot CLI | CLI | Windows、Linux | カタログ | 制限付き（未実測） |
| 標準版 | v1.0.0 に対応したクライアント | — | ディレクトリの指定 | 制限付き（未実測） |
| 全て | — | macOS | — | 対象外（未実測） |

切替の条件は、既存の 2 ホストで、対応と表記した面・OS・導入経路で、必須の機能が実測合格していること。数え方は [試験計画](test-plan.md) の 4.1。

## 2. extension-toolkit 3.0.0

| 機能 | 目標 | Claude Code 端末 Windows | 同 Linux | 同 デスクトップアプリ | Codex CLI Windows | 同 Linux | 同 desktop |
|---|---|---|---|---|---|---|---|
| フック `start-check` | 必須 | 合格 | 合格 | 未実施 | 合格 | 合格 | 未実施 |
| フック `edit-advice` | 必須 | 合格 | 合格 | 未実施 | 合格 | 合格 | 未実施 |
| フック `commit-check` | 必須 | 合格 | 合格 | 未実施 | 合格 | 合格 | 未実施 |
| フック `stop-check` | 必須 | 合格 | 合格 | 未実施 | 合格 | 合格 | 未実施 |
| Skill 13 件 | 必須 | 未実施 | 未実施 | 未実施 | 未実施 | 未実施 | 未実施 |

- 「合格」は、隔離した設定と模擬のモデルで、ローカルのカタログから導入して確かめたもの（V100-07）。Linux は Debian 12 と Fedora 43。
- Skill の発見から成果物までの試験（V100-03 の (c)）、デスクトップアプリ、GitHub 経由の導入は、フェーズ 3 で行う。実際のモデルを使う確認は、利用者に依頼する。
- 切替の条件は、まだ満たしていない。

## 3. example（検体）

| 機能 | 目標 | 実機 |
|---|---|---|
| Skill `inspect` | 必須（Claude Code・Codex・Copilot CLI・標準版） | 未実施（フェーズ 3） |
| MCP サーバー `local-inspector` | 必須（同上） | 未実施（フェーズ 3） |
| フック `edit-advice` | 必須（Claude Code・Codex）。Copilot CLI は任意 | 未実施。起動の形は extension-toolkit と同じ |

## 4. ほかの 13 プラグイン

必須の機能は [対象表](targets.md) の 1 章と 2 章。フェーズ 2 では、段 (a) と (b) に加えて、実機の発見一覧と、フックの文がモデルに届くことだけを、移行前の基準と比べた。

| プラグイン | 必須の機能 | 発見一覧（Claude Code） | 発見一覧（Codex） | フックの到達（Claude Code） | フックの到達（Codex） |
|---|---|---|---|---|---|
| `anaguma` | Skill 8、フック 4 | Windows 動かさない、Debian 合格 | 出さない | Windows 動かさない、Debian 守りの停止が合格 | 出さない |
| `coding` | Skill 11 | 合格 | 合格 | — | — |
| `connector` | Skill 9 | 合格 | 合格 | — | — |
| `convert-doc` | Skill 6 | 合格 | 合格 | — | — |
| `credentials-manager` | Skill 3、フック 3 | 合格 | 合格 | 合格 | 合格 |
| `deep-code-review` | Skill 10 | 合格 | 合格 | — | — |
| `deep-test` | Skill 15 | 合格 | 合格 | — | — |
| `investigation` | Skill 2 | 合格 | 合格 | — | — |
| `maintenance` | Skill 3 | 合格 | 合格 | — | — |
| `meeting-minutes` | Skill 6 | 合格 | 合格 | — | — |
| `project-harness` | Skill 7、フック 1 | 合格 | 合格 | 合格 | 合格 |
| `session-usage` | Skill 2 | 合格 | 合格 | — | — |
| `skill-router` | Skill 2、フック 2 | 合格 | 合格 | 合格 | 合格 |

- Windows 11 と、Debian 12 のコンテナ（通信なし）の、隔離した設定と模擬のモデル（2.1.358 (Claude Code)、codex-cli 0.180.0）で、ローカルのカタログから導入して確かめたもの（`tests/v100/hosts/plugin-hooks.mjs`）。「合格」は、両方の OS で合格したもの。「—」は、確かめる対象が無いもの。
- anaguma のフックは、OS のアカウントのホームにある診断の記録を見るので、開発機（Windows）では動かさない。使い捨ての Debian で、封印の停止・ほかのセッションの素通り・Node.js が無いときの停止の 5 場面を確かめた（`tests/v100/hosts/anaguma.mjs`）。
- Skill の発見から成果物までの試験、デスクトップアプリ、GitHub 経由の導入、実際のモデルでの確認は、フェーズ 3 で行う。
- 切替の条件は、どれもまだ満たしていない。
