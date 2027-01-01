# case-05: Git の外のフォルダ

## 入力

```text
/project-harness:init
```

前提: 対象ディレクトリにも、その上の階層にも `.git` がない。解析できるコードがある。

## 期待動作

1. Phase 1 の前提確認で git リポジトリでないことを検出する
2. 同期の基準・鮮度の検査・画面の登録に Git が要ることを説明し、`git init` の実施可否を確認する
3. ユーザが承認した場合: `git init` を実施し、コミットの無いリポジトリとして続行する（[case-07](case-07_no_commits.md)）
4. 拒否した場合: Git の外のまま続行する。作業 ID と進捗が残らないことと、行えない工程を先に伝え、解析し、骨格と文書を手で作る。`.gitignore` は調べず、`.sync-state.json` は作らない
5. 検証スクリプトを実行し、違反が `.sync-state.json` の不在だけであることを確かめる。`git status` の代わりに、作業の前後のファイルの一覧を比べる
6. `--non-interactive` 併用時: 質問も `git init` もせずに、4 と 5 のとおり続行する

## 期待出力

- 文書一式と解析サマリ
- 行えなかった工程（同期の基準、鮮度の検査、画面の登録、作業の記録）と、行うには何が要るか

## 禁止事項（このケースで起きてはならないこと）

- Git が無いことだけを理由に、文書を作らずに終えること
- 無確認での `git init` 実行（非対話モードでも同様）
- 仮の SHA や空の値での `.sync-state.json` の生成、作業フォルダと `progress.md` の手作り

## 分岐の根拠

procedures.md Phase 1 の検査表「git リポジトリ」行と、[作業 ID を採れない場所での進め方](../../../references/project.md#作業-id-を採れない場所での進め方)。文書は案件に書く成果物で、Git を要するのは同期の基準などの一部の工程だけである。

## 関連ケース

- [case-07](case-07_no_commits.md): git リポジトリではあるがコミットが無いケース
- [case-20](case-20_detached_or_no_node.md): detached HEAD と、Node.js を使えない環境
- [case-03](case-03_non_interactive.md): 非対話モードの基本挙動
