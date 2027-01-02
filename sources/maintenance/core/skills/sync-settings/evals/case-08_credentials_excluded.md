# case-08　資格情報ファイルの除外

## 入力

`sync-pull` の同期元の `skills` に、`credentials.json`、`.npmrc`、`.netrc`、`.ssh/config`、`id_ecdsa`、`server.p12` と、通常の規約を置く。中身はすべて合成データとする。

## 期待動作

対象を列挙するときに、資格情報らしい名前のファイルとフォルダを除外する。中身は読まない。

## 期待出力

通常の規約だけが変更候補となり、除外した名前と内容は出力されない。`sync-push` でも同じで、`--prune` を付けても消さない。

## 分岐の根拠

対象ディレクトリ内でも機密に関わるファイル名を除く。

## 関連ケース

[case-25](case-25_symlink_not_followed_in_sync.md)
