# 前の版のスクリプト（検体）

新しい共有スクリプト（`sources/_shared/work/`）と、同じ作業ツリーで混ぜて使えることを確かめるための写し。main の `b6e8cfa4` のものを、1 文字も変えずに置いている。直さない。

| ファイル | 元の場所 | 使う試験 |
|---|---|---|
| `work.mjs`・`progress-anchor.mjs`・`project-files.mjs` | `plugins/project-harness/references/scripts/`（4.5.3） | 新旧で交互に書いても、進捗が続くこと |
| `cleanup-preview.mjs` | `plugins/maintenance/references/scripts/cleanup/`（1.2.15） | 前の版の整理の処理が、新しい進捗の状態を読み違えないこと |

旧構成の `plugins/` は切替で無くなるので、そこを直に読まず、写しを持つ。
