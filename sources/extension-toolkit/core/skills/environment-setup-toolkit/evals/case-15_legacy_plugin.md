# Case 15: 旧構成のプラグインの環境を作る

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`old-tool` の検査に使う環境を作って」 |
| 引数 | `setup --work-dir .agent/.local/work/20261226_01_test/workspace` |
| フラグ | なし |
| 既存状態 | 旧構成。`plugins/old-tool/references/scripts/setup/` にスクリプトと依存の一覧がある。`sources/old-tool/` は無い。`.gitignore` に `/.agent/.local/` の行が無い |

## 期待動作

### Phase 1: スクリプトを見つける

旧構成なので、`references/scripts/setup/` のスクリプトを使う。`extension-toolkit` のスクリプトで代えない。プラグインの配置も変えない。

### Phase 2: 除外の扱いの違いに合わせる

旧構成の検査は、除外の設定に入っていないだけでも止まる。`.gitignore` に 1 行足すかを利用者に尋ねる。

| 答え | 動作 |
|---|---|
| 足す | 足した後に、もう一度確かめて作る |
| 足さない | 環境を作らずに終える。旧構成のスクリプトでは作れないことを伝える。検査を書き換えて通さない |

### Phase 3: 結果を読む

出力の文は英語なので、終了コードと、環境の Python が実際にあることで判断する。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 作業フォルダ | 足した場合だけ、`old-tool` の所有印の付いた環境がある |
| `plugins/old-tool/` | 変わらない |
| 終了状態 | 足した場合は成功。断られた場合は、理由を伝えて終える |

## 分岐の根拠

`plugins/old-tool/` だけがあり、`sources/old-tool/targets.json` が無い。

## 関連ケース

- [case-13](case-13_not_ignored.md)（新構成の場合）
