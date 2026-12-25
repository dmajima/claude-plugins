# tooling/

このリポジトリで、生成と検査を動かすための入口です。

```sh
node tooling/toolkit.mjs build --name <プラグイン> --apply      # 配布物と対応表を作り直す
node tooling/toolkit.mjs validate --name <プラグイン>           # 1 つのプラグインの検証
node tooling/toolkit.mjs check                                  # 全体の検査（新旧の構成の混在に対応）
node tooling/toolkit.mjs --help                                 # 操作の一覧
```

生成器と検査器の正本は `sources/extension-toolkit/core/scripts/native/` にあります。`toolkit.mjs` は、いつも同じコミットの正本を呼びます。
`schemas/` は、固定した Schema の写しです。正本は `sources/extension-toolkit/core/scripts/native/schemas/` で、直すときは正本を直してから写します。一致は `tests/v100/tooling/` の試験が確かめます。
