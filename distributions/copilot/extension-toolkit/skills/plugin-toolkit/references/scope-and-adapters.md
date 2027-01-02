# 公開する範囲とアダプター

何を、どの配布先へ出すかは `sources/<名前>/targets.json` に、ホストごとに違うことは `client-adapters/<対象>/<名前>/` に書く。
どちらも、決まりに無い項目があると生成が止まる。置いてよいファイルの一覧は [構造規約](../../../references/policies/conventions-structure.md) の 5 節にある。

## 1. targets.json のキー

| キー | 書くこと |
|---|---|
| `formatVersion`・`name` | `1` と、プラグインの名前。名前は `core/plugin.json` とカタログに合わせる |
| `skills`・`mcpServers`・`features` | 公開してよいものの一覧。ここに無いスキルは、正本にあっても出力されない |
| `shared` | `sources/_shared/` から複製する共有スクリプト。フックがあれば `launch`、作業 ID の採番を使うなら `work`、Python の環境を作るなら `venv` |
| `restrictions` | 制限を付けたスキルと、その種類。書き方は [ホスト固有の項目と制限](../../skill-toolkit/references/frontmatter-and-scope.md) |
| `dependencies` | 無いとプラグイン全体が起動できない、ほかのプラグイン。基準は [依存の判断基準](../../../references/policies/dependencies-policy.md) |
| `bundle` | ふだんは配らないものを配る宣言。`tests` は導入先の自己診断に使う試験（ファイルか、試験だけを置くフォルダ）、`references` はスキルの中へ複製する共有資料 |
| `targets` | 配布先ごとの分類（2 節） |

## 2. 配布先ごとの分類

`skills`・`mcpServers`・`features` に書いた全ての項目を、配布先ごとに、次のどれか 1 つに入れる。漏れや重なりがあると生成が止まる。項目は `skill:<名前>`・`mcp:<名前>`・`hook:<名前>` の形で書く。

| 分類 | 入れるもの | 結果 |
|---|---|---|
| `required`（必須） | その配布先で動くことを約束するもの | 出力する。Claude Code と Codex では、カタログに載せて公開する前に、対応と書いた OS と面の全てでの、実機の合格の記録が要る |
| `optional`（任意） | 動かなくても、ほかの機能が成り立つもの | 出力する。実機で確かめていなければ、影響と代わりの手順を、台帳の承認待ちに書く。使ううえでの制限は README にも書く |
| `unsupported`（未対応） | 出さないもの。理由を添える | 出力しない。理由は、その配布先の README に載る |

どれに入れるかは、上から順に当てはめて決める。

| 条件 | 分類 |
|---|---|
| 標準版のフック | 未対応。標準版は固有の機能を持たない |
| Copilot CLI の守りのフック | 未対応。拒否を保証できない |
| Copilot CLI のほかのフックで、実機で確かめていないもの | 未対応。理由は「未実測」とする |
| 制限を付けたスキルで、その制限を表せない配布先 | 未対応 |
| あるホストだけの機能に頼るスキルで、頼らない書き方にできないもの | そのホスト以外では未対応 |
| 動かなくても、ほかの機能が成り立つもの | 任意 |
| どれにも当たらない | 必須 |

- 未対応にするスキルを、ほかのスキルが呼び出していないかも確かめる。呼び出す側の手順が成り立たなければ、そちらも未対応にする。
- 未対応にするスキルへ、共通の README・SKILL.md・資料からリンクしない。出さない配布先でリンクが切れ、`REFERENCE_BROKEN` で不合格になる。名前だけを書く。
- 出すものが 1 つも残らない配布先ができたら、その配布先を外すかを利用者に確かめる。
- 必須だったものを任意や未対応に変えると、使える機能が減る。利用者に確かめてから変える。

## 3. adapter.json

| 項目 | 書くこと |
|---|---|
| `os` | 対応する OS。`windows`・`linux` |
| `host` | ホストの名前、最低対応版、面（端末、デスクトップアプリなど）、前提（`requirements`）。最低対応版は、同じホストを使う全てのプラグインで同じ値にする。前提は配布物の README に出るので、使うために要るものだけを書く。標準版は `null` |
| `runtimes` | 同梱のスクリプトやフックが使う実行環境。名前・コマンド・最低版・用途・確かめ方。README の動作要件に出るので、スキルの `compatibility` と食い違わせない |
| `catalog` | 載せるカタログのファイルと ID。標準版には書かない |
| `display` | 説明・表示名・カテゴリの上書き。書かなければ `core/plugin.json` の説明が使われる。カテゴリは Claude Code と Codex で必須。Codex だけの表示項目（`defaultPrompt`）は `interface` に書く |
| `manifest` | manifest に足す項目。名前や版のように生成器が決める項目は書けない |

Copilot CLI を配布先に足すときの例:

```json
{
  "formatVersion": 1,
  "target": "copilot",
  "os": ["windows", "linux"],
  "host": {
    "name": "GitHub Copilot CLI",
    "minimumVersion": "1.0.129",
    "surfaces": ["CLI"]
  },
  "runtimes": [],
  "catalog": { "file": ".github/plugin/marketplace.json", "id": "example-copilot-plugins" },
  "display": { "category": "productivity" }
}
```

## 4. readme.md と host.md

| ファイル | 書くこと | 書かないこと |
|---|---|---|
| `readme.md` | 導入のコマンド、導入の後に要る承認、その配布先だけの制限 | 動作要件の表（生成器が作る）。動作を確認した版と、実機で確かめていないこと（台帳から、ルートの README の表に出る） |
| `host.md` | 「スキルを呼ぶ」「尋ねる」「委譲する」など、共通の手順の言い方の、そのホストでの行い方 | 共通の手順の繰り返し |

- 実機で試した結果を配布物に書くと、試した後に配布物の内容が変わり、その結果が使えなくなる。`adapter.json` の前提、`readme.md`、`host.md` のどれにも書かない。`targets.json` の未対応の理由に「未実測」と書くのは、出さない機能の説明なので構わない。
- SKILL.md が補足（`references/host.md`）を参照していれば、全ての配布先に `host.md` が要る。固有の手順が無い配布先には、無いことを書く。
- 守りのフックを出さない配布先の `host.md` には、「`edit-guard` による保護が無い」のように、バッククォートで囲んだ機能の名前と、保護が無いことを書く。検査は、この 2 つがあるかを見る。

## 5. ほかのファイル

| ファイル | 担当スキル |
|---|---|
| `hooks.json`・`run.mjs` | `hook-toolkit` |
| `skills/<スキル>.json` | `skill-toolkit` |
| `agents/<役割>.json`（Claude Code だけ） | `agent-toolkit` |
| `commands/<名前>.md`（Claude Code だけ） | `command-toolkit` |
