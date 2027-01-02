# プラグイン共通 references（人間向けインデックス）

`deep-code-review` プラグインの全スキルが共通参照する SSOT 規範群のディレクトリです。
この README は[導入ガイド](../README.md)を補う人間向けの索引です。エージェントは実行時にこの README を参照せず、各スキルの手順と同梱資料を使います。

## ファイル一覧

| ファイル | 内容 |
|---------|------|
| [execution-context.md](execution-context.md) | 作業の開始と再開、記録の分担、接続の選択、手順の記法 |
| [without-task-id.md](without-task-id.md) | 作業 ID を採れない場所での進め方と、レビューの対象の決め方 |
| [host.md](host.md) | ホストで違う所の読み替え（スキルの呼び出し・質問・委譲・入口） |
| [local-review.md](local-review.md) | ローカル差分と観点別結果の引き継ぎ・未実施テストの整理 |
| [command-common-behavior.md](command-common-behavior.md) | 標準・簡易の入口の共通動作 |
| [clear-worktree.md](clear-worktree.md) | PR 用の作業ツリーの整理 |
| `skill-rules-matrix.md` | 全スキル横断のルール ID 体系（U / O / C / P / I / E 系）と適用範囲の SSOT |
| `universal-rules.md`（`-environment` / `-process` / `-quality` に分割） | Universal ルール U1〜U16 の規範本文・達成基準 |
| `agents.md` | レビューエージェントの選定基準とプロンプト構成 |
| `severity-ranking.md` | 指摘の重要度付与基準・重複統合ルール・信頼度（0〜100）による足切り |
| `language-detection.md` | レビュー対象差分からの言語・FW 検出手順と観点プロファイル対応表 |
| `conventions-resolution.md` | レビュー基準（規約）の 5 段階優先順位解決（プロジェクト規約 > デファクト） |
| `languages/` | 言語別レビュー観点プロファイル（C# / Python / JavaScript / TypeScript / HTML / CSS / PHP / SQL の 8 言語） |
| `frameworks/` | FW 別レビュー観点プロファイル（dotnet / php-web / python-web / node / react / vue / frontend-tooling / orm の 8 ファイル） |
| `scope-out-policy.md` | スコープ外指摘の扱い・「別 PR 推奨」等の禁止文言 |
| `comment-sanitization.md`（`-patterns` / `-escaping` に分割） | コメント本文のサニタイズ・機密文字列伏字化・予約文字エスケープ |
| `comment-resolution-judge.md` | 既存レビュースレッドの解消判定アルゴリズム（ホスト非依存） |
| `http-error-handling.md` | REST API 呼び出しの HTTP ステータス分岐・エラー処理 |
| `safe-external-fetch.md` | 外部 URL 取得の安全方針（SSRF 対策・ドメインホワイトリスト） |
| `common-references.md`・`common-references-details.md` | 観点別 5 スキルが共通参照するリファレンスのインデックス |
| `roadmap.md` | 将来計画・共通化昇格基準・リリース判定ルール（履歴は Git 管理） |

## 設計方針（人間向けの要点）

- ここに置く規範は **複数スキルから参照される横断的関心事**（Cross-Cutting Concern）に限る。昇格判定基準は `roadmap.md` セクション 3 を参照
- 規範の改訂は `skill-rules-matrix.md` を起点に行い、各スキルの `references/checklist.md` へ同期する（SSOT 運用）
- ファイルを追加・改名した場合は、関係する索引も更新してください。

## 編集時の注意

- 共通 references から個別スキル固有のロジックへ依存を持ち込まない（詳細な参照方向の原則は各規範ファイル冒頭の「位置付け」を参照）
- 規範ファイルは 1 ファイル 1 関心事で管理し、肥大化したら分割を検討する
