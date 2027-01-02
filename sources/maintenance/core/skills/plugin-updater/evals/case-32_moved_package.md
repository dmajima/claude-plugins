# case-32 導入の後で、カタログの中の置き場と形が変わった

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 「`plugin-updater update-all --dry-run`」の後、示した一覧を承認する |
| 既存状態 | 合成のカタログ。同じ名前のプラグインの参照先が、導入の後で `./plugins/<名前>` から、Claude Code は `./distributions/claude-code/<名前>`、Codex は `./distributions/codex/<名前>` に変わり、版が上がっている。Codex では manifest も `.codex-plugin/plugin.json` から、ルートの `plugin.json` に変わっている。参照先が変わっていないプラグインも 1 件ある |

## 期待動作

- 2 件とも、名前・スコープ・導入状態だけで候補にする。参照先の違いを、別のプラグインや未登録とみなさない。
- Claude Code は `claude plugin marketplace update` の後に `claude plugin update <名前>@<カタログ> --scope <範囲>`、Codex は `codex plugin marketplace upgrade <カタログ>`（手元のカタログでは行わない）の後に `codex plugin add <名前>@<カタログ>` を、どちらの参照先にも同じように使う。
- アンインストールと入れ直しや、キャッシュの書き換えをしない。

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 参照先が変わったプラグイン | 新しい版になったこと。Claude Code は Updated、Codex は `Verified` |
| 変わっていないプラグイン | No change（Codex は `Verified` と同じ版） |
| 有効・無効と、導入の範囲 | 変わらない |

## 分岐の根拠

[Claude Code の更新手順](../../../../../../client-adapters/claude-code/maintenance/host.md) と [Codex の更新手順](../../../../../../client-adapters/codex/maintenance/host.md) の、カタログの中の置き場についての段落。

## 関連ケース

- [case-05 target=all の基本ケース](case-05_target_all.md)
- [case-29 Codex 全体更新の確認](case-29_codex_preview_only.md)
