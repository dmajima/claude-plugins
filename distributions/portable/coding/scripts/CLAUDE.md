# coding/scripts の案内

## 目的

対象案件のコーディング規約の確認と、作業 ID・進捗の管理。

## ファイル一覧

| 参照先 | 内容 |
|---|---|
| [conventions/read.mjs](conventions/read.mjs) | 案件の規約を読み取る |
| [_shared/work/work.mjs](_shared/work/work.mjs) | 作業 ID の採番、再開、進捗の更新。使い方は [手順](_shared/work/guide.md) |

## 利用ルール

- `conventions/read.mjs` は読み取り専用。対象リポジトリと正本を照合し、案件資料を変更しない。
- `_shared/work/work.mjs` は、このプラグインの手順では、対象リポジトリの `.agent/.local/work/` の中と、利用者が認めたときの `.gitignore` の 1 行だけに書く。
- `_shared/` は生成した配布物の中だけにある。正本は `sources/_shared/` にある。
- [プラグインの共通原則](../references/CLAUDE.md) を確認する。
