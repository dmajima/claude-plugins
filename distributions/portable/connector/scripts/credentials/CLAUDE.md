# connector scripts/credentials/

認証情報ストア（credentials.json）の照合・保存スクリプト。仕様の SSOT は [credentials-precheck.md](../../references/credentials-precheck.md)（セクション 2.1 / 4.5）。

## 明示選択したストアだけを扱う

Node.js 24 以上で [store.mjs](store.mjs) を使う。信頼できる本人の端末で `CONNECTOR_STORE` に既存の `credentials.json` の絶対パスを指定する。Unix では本人所有で 0600、Windows では本人の ACL を事前に確認する。認証値を会話、シェル引数、タスクやログに残さない。

- [cred_lookup.sh](cred_lookup.sh) は `--domain` と任意の `--entry`、`--field` で存在を検査する。複数一致はエラー。`--list-stores` は指定ストアだけを返す。`--private-pipe` は本人の端末で非公開のパイプに限る。Windows では使えず、必ず止まる。代わりに、本人が自分の端末で、その操作に要る環境変数を設定して渡す（[認証情報の事前確認](../../references/credentials-precheck.md) の 4.4 節）。
- [cred_save.sh](cred_save.sh) は保存先と変更内容の明示承認後に `--apply <entry-name>` と非公開の標準入力を使う。既存ストアのみに書き込む。Git 配下は除外済み・未追跡かつ同名の更新のみ。別ホストからの競合時は中止する。
