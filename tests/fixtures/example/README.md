# 検証用の example

生成器・検査器・読込器・実機の試験に使う検体。本番のカタログには載せない。

このディレクトリを、小さなリポジトリのルートに見立てる。`sources/example/` と `client-adapters/<対象>/example/` が正本で、`distributions/` と `docs/maps/` は生成物。共有スクリプトの正本だけは、リポジトリのルートの `sources/_shared/` を使う。

```sh
node tooling/toolkit.mjs build --root tests/fixtures/example --shared-root . --name example --apply
node tooling/toolkit.mjs validate --root tests/fixtures/example --shared-root . --name example
```

設計書 第2版の 1 章から 6 章の内容（配布範囲、標準 manifest、Skill、MCP、ホスト別の差分、通知のフック、役割定義、コマンド）を 1 つずつ持つ。Copilot CLI 版のフックは任意で、実機では確かめていない。
