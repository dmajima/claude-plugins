# Case 16: Copilot CLI のカタログを足す

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`dev-toolkit` を Copilot CLI のカタログにも載せて」 |
| 引数 | `--add-plugin dev-toolkit --target copilot` |
| 既存状態 | 新構成。配布先は Claude Code・Codex・標準版だけ。`.github/plugin/marketplace.json` は無い |

## 期待動作

### Phase 1: 配布先が無いことを伝える

- `register` は「Copilot CLI 版は、このプラグインの掲載先に無い」で止まる
- 配布先を足すのは `plugin-toolkit` の仕事で、公開の範囲が広がるので台帳の承認待ちが要ると伝え、足すかを尋ねる

### Phase 2: 配布先が足された後

- `register --target copilot` をプレビューする。カタログが無くても `--marketplace` は要らない
- 作られるカタログの ID（`adapter.json` の `catalog.id`）が、ほかの 2 つと前半がそろっているかを、適用の前に確かめる。違っていれば、先に `adapter.json` と `readme.md` を直して作り直す
- Copilot CLI は、このカタログを Claude Code のカタログより先に読む。前から同じリポジトリを登録していた利用者には、登録し直しが要ることを README に書く
- 実機で確かめていないので、全ての機能の影響と代わりの手順を、台帳の承認待ちに書く必要がある。書くまで `LIMITED_UNDECLARED` で不合格になる。書くことと、掲載の条件の判定は `marketplace-publish` に渡す

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変更ファイル | 配布先が無い間は無し。足した後は `.github/plugin/marketplace.json` と `README.md` |
| 報告 | 実機で確かめていないことと、名前が変わって見える利用者への案内 |
| 終了状態 | 1 回目は停止 |

## 分岐の根拠

`--target copilot` があり、`targets.json` に `copilot` が無い。

## 関連ケース

- [case-02](case-02_add_plugin.md)（既にある配布先の場合）
