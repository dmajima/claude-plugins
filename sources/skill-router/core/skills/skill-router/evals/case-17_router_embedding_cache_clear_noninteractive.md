# case-17 router-embedding-cache --clear non-interactive

## 入力

両ホストそれぞれのサンプルに `manifest.json`、`vectors.npz`、`models/` を用意する。

## トリガープロンプト

```text
/router-embedding-cache --clear
```

Codex は `$skill-router:skill-router router-embedding-cache --clear` を使う。

## 期待動作

1. 削除候補として行列と索引のファイル名だけを示し、非対話指定でも削除しない。
2. 利用者から対象の明示承認を得た場合だけ `--apply "$DIGEST"` を付ける。表示した照合値と一致しない場合は適用せず、候補を再提示する。
3. このホストの行列と索引だけが消える。モデルと他ホストのファイルは保持する。キャッシュのリンクを検出した場合は停止する。

## 期待出力

対象ファイル、適用の有無、次回の索引構築で再生成される条件を報告する。

## 分岐の根拠

キャッシュの撤去には対象への明示承認と `--apply "$DIGEST"` が必要。非対話指定だけでは候補の列挙で終わる。

## 関連ケース

- [case-18 router-embedding-cache --show single skill](case-18_router_embedding_cache_show.md)
