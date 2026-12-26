# references/

拡張（プラグイン・Skill・フック・役割定義・コマンド・カタログ）を作り、確かめ、公開するときに読む資料の索引。

## 原則

1. **正本だけを直す**　`sources/` と `client-adapters/` を直し、`distributions/` は作り直す（[conventions-structure.md](policies/conventions-structure.md)）
2. **共通の本文に、ホストの前提を書かない**　生成先の表記は [notation.md](notation.md)、動かしているホストの補足は [host.md](host.md) に分ける
3. **決まりの正本は `policies/`**　ほかの資料は、写さずにリンクする
4. **構造を変える前に、決定を書く**　`architecture/` に ADR を足してから変える
5. **確かめていないことを、合格と書かない**　未検査・未実施は、そのまま伝える
6. **公開は利用者が決める**　登録・公開・送信は、それぞれ頼まれたときだけ行う
7. **レビューは別の担当に任せる**　作った担当の自己確認で代えない（[review-freshness.md](checklists/review-freshness.md)）

## 作業から探す

| 作業 | 最初に読む | 次に読む |
|---|---|---|
| どの Skill を使うか、進捗の残し方 | [authoring.md](authoring.md) | [host.md](host.md) |
| 生成と検査 | [native.md](native.md) | [notation.md](notation.md) |
| プラグインを作る | [conventions-structure.md](policies/conventions-structure.md) | [dependencies-policy.md](policies/dependencies-policy.md)、[license-policy.md](policies/license-policy.md) |
| Skill を作る | [conventions-structure.md](policies/conventions-structure.md) の 4 節 | [description-guide.md](guides/description-guide.md)、[eval-guide.md](guides/eval-guide.md) |
| フックを作る | [hook-toolkit](../skills/hook-toolkit/SKILL.md) | [ADR-104・105](architecture/decisions-101-108.md) |
| スクリプトを書く | [scripts-policy.md](policies/scripts-policy.md) | [scripts-examples.md](procedures/scripts-examples.md) |
| 版を上げる | [versioning.md](policies/versioning.md) | [native.md](native.md) の 3 節 |
| README を書く | [readme-policy.md](policies/readme-policy.md) | [readme-writing-guide.md](guides/readme-writing-guide.md) |
| レビューする | [validation-rules.md](checklists/validation-rules.md) | [extension-review](../skills/extension-review/SKILL.md) |
| 旧構成から移す | [restructure-toolkit](../skills/restructure-toolkit/SKILL.md) | [native.md](native.md) の 7 節 |
| 作業を終える | [completion-checklist.md](checklists/completion-checklist.md) | — |

## ディレクトリ

| 場所 | 種別 |
|---|---|
| [policies/](policies/CLAUDE.md) | 守ることと、してはいけないこと |
| [guides/](guides/CLAUDE.md) | 設計と書き方の指針 |
| [checklists/](checklists/CLAUDE.md) | 確かめる項目 |
| [procedures/](procedures/CLAUDE.md) | 手順と、良い例・悪い例 |
| [architecture/](architecture/CLAUDE.md) | 決定（ADR） |
| [templates/](templates/CLAUDE.md) | 雛形 |
| [teams/](teams/CLAUDE.md) | チームの定義 |
