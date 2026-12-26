# credentials-manager

認証情報の登録・変更・有無の確認の手順を案内します。実値は本人が非公開の端末で扱い、エージェントには渡しません。

## このドキュメントについて

これは人間向けのリファレンスです。エージェントは実行時にこの README を参照せず、各スキルの `SKILL.md` と参照資料に従います。

## 導入手順

```sh
copilot plugin marketplace add dmajima/claude-plugins
copilot plugin install credentials-manager@dmajima-copilot-plugins
```

導入の後、`/skills list` で読み込まれたスキルを確かめ、次のどれかを選びます。

| したいこと | 選ぶスキル |
|---|---|
| OS の保管先の操作をプレビューする | `/local-vault` |
| 登録の有無を確認する | `/credentials-reader` |
| 登録・更新・削除の手順を見る、既存の JSON 保管先を管理する | `/credentials-manager` |

### 制限

- セッションの開始時・入力のとき・道具を使う直前の、自動の通知はありません。外部への通信や、認証情報のファイルの操作の前に、自分で確かめます。目安は [検出する範囲](references/detection.md) にあります。
- OS の保管先の領域は、`codex` 用と `claude` 用の 2 つだけです。どちらを使うかを、依頼のときに指定します。更新・削除すると、選んだ領域を使うホスト（Codex か Claude Code）の項目が変わります。削除は元に戻せません。
- 以前に、Claude Code 用のカタログからこのリポジトリを登録していた場合は、カタログの名前が変わるので、登録し直します。

## 使い方

次のように頼みます。操作の名前と、公開しても困らない短い別名だけを伝え、値は書かないでください。

| 依頼の例 | 使うスキル | 動作 |
|---|---|---|
| 「example-dev の登録をプレビューして」 | `local-vault` | OS の保管先に登録する手順を示します。登録は行いません |
| 「example-dev が登録済みか確認する手順を教えて」 | `credentials-reader` | OS の保管先で有無を確認する手順を示します。プレビューでは有無を判定しません |
| 「example-dev の認証情報を更新したい」 | `credentials-manager` | 更新の手順を示します。登録・削除も同じです |
| 「既存の JSON 保管先の、プロジェクト範囲で example-dev を更新する手順を教えて」 | `credentials-manager` | 識別名と変更範囲を確認し、本人が非公開端末で行う手順を案内します |

実際の登録・更新・削除・確認は、示された手順に従って、本人が自分の端末で行います。手順の全体は [OS の保管先の操作](references/local-vault.md) にあります。

## できること

| スキル | 内容 |
|---|---|
| `local-vault` | ホスト別の OS の保管先を使う操作のプレビュー |
| `credentials-reader` | 指定名の有無、開示許可済みの別名の一覧、送信先の確認の手順 |
| `credentials-manager` | 追加（save）・編集（update）・削除（delete）・修復（repair）の手順。修復は、既存の JSON だけ |

3 つのスキルは、同じ OS の保管先のプレビューを使います。保管先は、Windows の資格情報マネージャーか、Linux の Secret Service です。登録内容と承認を、領域（`codex` 用と `claude` 用）ごとに分けるので、もう一方の領域の登録は見えません。

### 既存の JSON 保管先

Claude Code 用に作成した JSON のファイルがある場合は、保管先・範囲・操作をはっきり指定したときだけ、[参照](skills/credentials-reader/references/claude-store.md) と [管理](skills/credentials-manager/references/claude-store.md) の手順を使えます。どのホストからでも、同じ保管先を扱います。

| 範囲 | 対象 |
|---|---|
| プロジェクト | `<repo_root>/.claude/.local/plugins/credentials-manager/credentials.json` |
| ユーザー | `~/.claude/.local/plugins/credentials-manager/credentials.json` |

指定された範囲だけを扱います。別の範囲への切り替えや、OS の保管先との移行は行いません。

## 知っておくこと

- 実値やその断片を、チャット・コマンドの引数・ログに含めないでください。値を受け取った場合は、復唱・保存・引き継ぎをせずに止まります。
- 認証情報の一覧や値の表示、URL への自動の適用はしません。「この URL の内容を取得して」と頼んでも、認証情報を探したり付けたりしません。
- 既存の JSON は平文です。本番用の秘密には使わず、ファイルや退避先を Git に登録しないでください。リポジトリの中では、保管先と退避先が Git の除外の対象で、`.claude/.local/` が追跡されていないことを確認できなければ、保管先を開かずに止まります。
- 既存の JSON の識別名や送信先が曖昧なら止まります。1 件だけ完全に一致しても、自動では適用しません。非対話のときと、承認を確認できないときは、処理を進めません。
- 作業の記録（進捗）に残すのは、「プレビュー済み」「本人確認待ち」などの工程だけです。同じ作業ツリーを別のホストで開くと、`.agent/.local/` の内容は、そのホストのモデルにも読まれます。
- 外部への送信はしません。本人の操作のための Python の環境を作るときだけ、版と SHA-256 を固定したパッケージを PyPI から取得します。プレビューだけなら、取得しません。

詳しくは [参照時の制約](skills/credentials-reader/references/security.md) と [管理時の制約](skills/credentials-manager/references/security.md) にあります。

## 動作要件

| 項目 | 内容 |
| --- | --- |
| 配布先 | Copilot CLI 版 |
| ホスト | GitHub Copilot CLI（CLI） 1.0.129 以上。機能上の下限で、この版での試験はしていない |
| 確かめた版 | マーケットプレイスの README に書く。下限との間の版は未確認 |
| OS | Windows、Linux（macOS は対象外。未実測） |
| Node.js | 24 以上。作業 ID・進捗と、作業用の Python の環境の準備に使う。確かめ方: `node --version` |
| Git | 2.26 以上。作業 ID・進捗と、作業用の Python の環境や既存 JSON の保管先が Git に入らないことの確認に使う。確かめ方: `git --version` |
| Bash | 4 以上。作業用の Python の環境の準備に使う。Windows では Git Bash。確かめ方: `bash --version` |
| Python | 3.11 以上。OS の保管先の操作のプレビューと、本人が端末で行う実際の操作（local_vault.py）だけに使う。確かめ方: `python --version` |
| 依存するプラグイン | なし |

この配布先で使えない機能:

| 機能 | 理由 |
| --- | --- |
| フック `start-notice` | Copilot CLI で、開始時の文がモデルに届くことを確かめていない。認証情報の扱い方は、各スキルの制約に従う |
| フック `prompt-check` | Copilot CLI で、入力に応じた文がモデルに届くことを確かめていない。入力に秘密値の形があれば、スキルの手順が止まる |
| フック `tool-check` | Copilot CLI で、道具の前の知らせがモデルに届くことを確かめていない。通信や認証情報のファイルの操作は、その前に手動で確かめる |

OS の保管先を本人が操作するときは、Windows の資格情報マネージャーか、Linux のデスクトップの Secret Service も要ります。既存の JSON を使うときは、値を安全に扱える管理の機能を、本人が用意します。このプラグインには含まれません。

## 直し方

正本は、[配布元のリポジトリ](https://github.com/dmajima/claude-plugins) の `sources/credentials-manager/core/` にあります。下のパスは、その中の場所です。直したら、配布物を作り直します。

| 変えたいもの | 場所 |
|---|---|
| 検出する秘密値の形 | `scripts/hooks/secrets.mjs` |
| 検出するファイル | `scripts/hooks/files.mjs` |
| 検出する命令と道具 | `scripts/hooks/tool-check.mjs`。道具を増やすときは、フックの登録の `matcher` も直します |
| 知らせる語句 | `scripts/hooks/result.mjs`。開始時の文は `scripts/hooks/start-notice.mjs` |
| 検出の範囲の説明 | `references/detection.md` と、`references/templates/rules/security/credentials-management.md` の 1.2・1.3 節 |

検出の試験は、リポジトリの `tests/v100/plugins/credentials-manager/` にあります。道具の表と `matcher` と説明が合っていることと、大きな入力で遅くならないことも確かめます。

## ライセンス

[MIT License](LICENSE)
