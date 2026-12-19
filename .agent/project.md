# プラグインの検証用ハーネス

この索引と [作業・再開規約](references/README.md) を明示的に開く。検証はこのリポジトリの隔離サンプルで行う。利用先への入口の追加や旧ファイルの移行は行わない。

[コマンドと共通スキルの対応](references/commands.md)で確認する。ホスト固有の操作や許可は進捗と別に扱う。

## 波2〜4　共通作業領域と業務別の入口

最新の [担当範囲と再開手順](references/continuity.md) から対象の入口を一つ選ぶ。対象プロジェクトと作業 ID を照合し、再開時には同じ進捗・成果物を読む。既存案件の移行や外部操作を自動で行わない。

## 波1　生成と検査

`$extension-toolkit:native-toolkit` から [共通手順](../plugins/extension-toolkit/references/native.md) を使用する。プレビュー、適用、カタログ登録を分けて扱う。再現手順と試験範囲は [波1の検証記録](references/wave1.md) を参照。

## 波0　Codex 単体での HTML 変換

1. 同じチェックアウトの `.agents/plugins/marketplace.json` をローカル登録し、`convert-doc@dmajima-codex-plugins` を導入する。この試験では HTML スキルを指定する。
2. 新規セッションで `$convert-doc:doc-convert-html` を選び、対象プロジェクト、UTF-8 Markdown と、再開時はタスク名を渡す。プラグインと作業先は別々に解決する。
3. 同梱の標準 CSS、HTML と全 JS を使う。入力は変更せず、外部送信なしで日本語見出し・目次・表・ローカル画像を含む HTML を一つ生成する。出力先はタスク直下の `<stem>.html`。既存ファイルとの衝突や送信が必要な図では止まる。
4. 絶対パスを返し、相対リンクと検証結果を同じ `progress.md` に残す。セッション履歴・承認情報・利用者設定は共有しない。
