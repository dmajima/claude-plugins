# case-33 更新の手順が無いホストで、更新を頼まれる

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 「全プラグインを更新して」（GitHub Copilot CLI か、標準版を読み込んだクライアント） |
| 既存状態 | 同じ端末に、Claude Code と Codex も入っている |

## 期待動作

- 対象を列挙せず、このホストでは更新できないことを伝えて終わる。
- 同じ端末の Claude Code や Codex のプラグインを、代わりに更新しない。CLI も起こさない。

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 報告 | `plugin-updater` が対応しているのは Claude Code と Codex だけであること。Copilot CLI では `copilot plugin` の命令を、使える操作を `--help` で確かめて使うこと |
| 更新件数 | 0 件 |

## 分岐の根拠

[Copilot CLI の補足](../../../../../../client-adapters/copilot/maintenance/host.md) と [標準版の補足](../../../../../../client-adapters/portable/maintenance/host.md) の「更新」。

## 関連ケース

- [case-28 Codex のプロジェクト範囲が不明](case-28_codex_scope_not_isolated.md)
