# プラグインを作る・変える手順

コマンドの `TOOL` と `ROOT` は [生成と検査の手順](../../../references/native.md) と同じ意味で使う。書く操作は、まず `--apply` を付けずに動かして、変わるファイルを確かめる。

## 1. 新しく作る

| 決めること | 必須 | 引数と既定 |
|---|---|---|
| 名前 | 必須 | `--name`。英小文字で始まる kebab-case で、64 文字まで。前にあったプラグインの台帳（`docs/releases/<名前>.json`）が残っている名前は使えない |
| 目的 | 必須 | `--description`。何をするプラグインかを 1 行で書く |
| 作者 | 必須 | `--author` |
| 最初のスキルの名前 | 任意 | `--skill`。既定はプラグインと同じ名前。後で作るコマンドと重ねない |
| 配布先 | 任意 | `--target`。既定は Claude Code と Codex。標準版は、いつも一緒に作られる |
| 著作権者と年 | 任意 | `--copyright-holder`・`--year`。既定は、作者と今の年（UTC） |
| カタログの名前の先頭 | 任意 | `--marketplace`。リポジトリにカタログがあれば、その名前が使われる |
| カテゴリ | 任意 | `--category`。既定は `Productivity` |

```sh
node "$TOOL" create --root "$ROOT" --name dev-toolkit --skill inspect --author "Example" --description "変更の対象を検査する"
```

改行の設定が無いという注意が出たら、`.gitattributes` に `* text=auto eol=lf` を足すかを確かめ、同じ変更に入れる。無いと、Windows で取り出した人の検査が落ちる。

適用したら、雛形を完成させる。

1. スキルの中身を、`skill-toolkit` の手順で書く。
2. `core/README.md` に使い方を書く。`<!-- generated:host -->` と `<!-- generated:requirements -->` の行は、1 つずつ残す。ここに、導入手順と動作要件が配布先ごとに差し込まれる。書き足すときの見本は [README の雛形](../../../references/templates/plugin/README.md)。
3. 配布先ごとに `adapter.json`・`readme.md`・`host.md` を見直す（[公開する範囲とアダプター](scope-and-adapters.md)）。`readme.md` の `<このカタログの場所>` は、カタログのあるリポジトリに置き換える。Claude Code 版には、複製からの導入、自動更新、依存の入れ方も書く（[Claude Code 版の雛形](../../../references/templates/plugin/readme-claude-code.md)）。
4. `core/LICENSE` の著作権の行を、依頼の内容と照らす。後から変えるときは `mit-license-toolkit` に頼む。
5. 生成して検査する。新しいプラグインでは、全てのスキルが「増えた公開範囲」になるので、台帳の承認待ちに書く。

## 2. 今あるプラグインに足す

| 足すもの | 操作 | 中身の担当 |
|---|---|---|
| スキル | `add-skill` | `skill-toolkit` |
| フック | `add-hook` | `hook-toolkit` |
| 役割定義 | `add-agent` | `agent-toolkit` |
| コマンド | `add-command` | `command-toolkit` |
| MCP サーバー | `add-mcp` | ここで書く。使える形と、Claude Code 版への変換は [生成と検査の手順](../../../references/native.md) の 5 節 |

- スキルと MCP サーバーは、指定が無ければ、そのプラグインの全ての配布先に出る。一部だけに出すときは `--target` で指定する。残りの配布先は未対応になるので、理由を実際のものに書き換える。
- 同じ名前のスキルやコマンドがあれば、操作は書かずに止まる。別の名前にするか、今あるものを直すかを確かめる。
- 足したら、`core/README.md` の説明、版、台帳の承認待ちも合わせる。カタログに載せているなら、実測もやり直しになる。

## 3. 配布先を増やす・減らす

増やすとき:

1. `client-adapters/<対象>/<名前>/` に `adapter.json` と `readme.md` を書く。SKILL.md が補足を参照していれば `host.md` も要る。
2. `targets.json` の `targets` に対象を足し、許可一覧の全ての項目を分類する。
3. 生成して検査する。足した配布先の全ての項目が、増えた公開範囲になる。

減らすとき:

1. カタログに載っていれば、先に外す。公開した掲載は `marketplace-publish`、まだ公開していないものは `marketplace-toolkit` が受け持つ。
2. `targets.json` から対象を消し、`client-adapters/<対象>/<名前>/` を消す。アダプターを残すと、`ADAPTER_UNUSED` の警告が出続ける。
3. `build` のプレビューで `distributions/<対象>/<名前>/` が削除になることを確かめてから、適用する。

## 4. 版を決める

- 上げるのは、配布物の内容が、前に掲載した版から変わるとき。正本・アダプター・共有スクリプト・生成器のどれが原因でも同じ。
- 変わるかどうかは、`build` のプレビューに `distributions/` の変更が出るかで分かる。評価例だけの変更のように、配布物が変わらなければ上げない。
- 全ての配布先で同じ番号を使い、一度使った番号は使い回さない。1 つの変更のまとまりで上げるのは 1 回でよい。
- 掲載しているプラグインでは、版が変わるたびに、全てのホストの実測がやり直しになる。急がない変更は、まとめて 1 つの版にする。
- 上げる桁は [版の決まり](../../../references/policies/versioning.md) で決める。

## 5. 旧構成のまま直す

`plugins/<名前>/` だけがあるプラグインは、頼まれない限り、その配置のまま直す。`scaffold.mjs` の作成と追加の操作は使えない。

| 項目 | 旧構成での決まり |
|---|---|
| 置き場 | `plugins/<名前>/`。置いたものがそのまま配られ、生成は無い |
| 並べ方 | 同じプラグインの今の並べ方に合わせる。スクリプトは `references/scripts/<業務>/`、フックの登録は `adapters/` |
| 配布先 | 今ある manifest のホストだけ。manifest を足して増やさない |
| 版 | コミットごとに上げる。manifest が 2 つあれば、同じ番号にする |
| 検査 | [check.mjs](../../../scripts/native/check.mjs) と [layout.mjs](../../../scripts/native/layout.mjs) |

`sources/<名前>/` もあれば取り込み済みで、`plugins/<名前>/` は凍結されている。正本の側を直す。

## 6. うまくいかないとき

| 理由コード・表示 | 直し方 |
|---|---|
| 「既にあるプラグイン」 | 別の名前にするか、今あるプラグインに足す |
| 「台帳が残っている名前は、使えない」 | 別の名前にする。台帳を消して通さない。使った版の番号が分からなくなる |
| `ID_UNCLASSIFIED`・`ID_DUPLICATED` | 全ての配布先で、項目を 1 つの分類に入れる |
| `ADAPTER_MISSING`・`ADAPTER_SCHEMA` | `targets.json` にある配布先のアダプターをそろえ、示された項目を直す |
| `ADAPTER_UNUSED`（警告） | 使わない配布先のアダプターを消す。出すつもりなら `targets.json` に足す |
| `HOST_VERSION` | ホストの最低対応版を、ほかのプラグインとそろえる |
| `HOST_NOTES` | `host.md` を足すか、守りが無いことを書く |
| `README_MARKER` | 差し込み位置の行を、1 つずつにする |
| `REFERENCE_BROKEN`（README の中） | 一部の配布先に出さないスキルへのリンクを、名前だけにする |
| `RELEASE_FIELD`・`RELEASE_LICENSE` | `core/plugin.json` の版・説明・作者・ライセンスと、`core/LICENSE` を直す |
| `VERSION_NOT_RAISED`・`VERSION_REUSED` | `core/plugin.json` の版を、使ったことの無い番号へ上げて、生成し直す |
| `SCOPE_UNDECLARED` | 増えた範囲を確かめ、台帳の承認待ちに書く |
| `OUTPUT_CHANGED`・`OUTPUT_STALE` | 手直しがあれば正本へ移してから、生成し直す |
| `SOURCE_IGNORED`（警告） | 配るファイルなら、Git の除外の設定から外す。配らないなら、正本の外へ移す |
| `TEXT_NEWLINE` | `.gitattributes` に `* text=auto eol=lf` を足し、取り出し直す |
| `EVIDENCE_REQUIRED` | 正本の誤りではない。掲載しているプラグインの内容が変わったので、実測が要る（[生成と検査の手順](../../../references/native.md) の 3.1 節） |
| `LIMITED_UNDECLARED` | Copilot CLI に載せた全ての機能の、影響と代わりの手順を、台帳の承認待ちに書く |
