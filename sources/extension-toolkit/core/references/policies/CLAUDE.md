# policies/

守ることと、してはいけないことの正本。ほかの資料は、写さずにリンクする。

| ファイル | 内容 |
|---|---|
| [conventions-structure.md](conventions-structure.md) | 正本・アダプター・配布物の置き場と、置いてよいもの |
| [conventions-naming.md](conventions-naming.md) | 名前、コマンドと役割定義のファイルの形 |
| [conventions-general.md](conventions-general.md) | 資料の分け方、共通の禁止事項 |
| [path-portability.md](path-portability.md) | パスの書き方、本文に書かないもの |
| [scripts-policy.md](scripts-policy.md) | スクリプトの置き場と書き方、Python の環境 |
| [versioning.md](versioning.md) | 版を上げるときと、上げる桁 |
| [dependencies-policy.md](dependencies-policy.md) | ほかのプラグインへの依存の宣言 |
| [self-containment.md](self-containment.md) | 利用者の環境を前提にしない決まり |
| [state-files.md](state-files.md) | 設定・状態・記録の形式と置き場 |
| [license-policy.md](license-policy.md) | MIT と、第三者の資料の台帳 |
| [readme-policy.md](readme-policy.md) | README に書くことと、配布先ごとの差し込み |
| [argument-policy.md](argument-policy.md) | 引数の決まり |
| [ai-readability.md](ai-readability.md) | 読み違えにくい書き方 |
| [claude-md-policy.md](claude-md-policy.md) | 索引（CLAUDE.md）の決まり |
| [commit-granularity.md](commit-granularity.md) | コミットの分け方 |

変えるときは、先に `architecture/` に決定を書き、検査（`validate`・`check.mjs`・機械検査）と、リンクしている資料を同じ変更で合わせる。
