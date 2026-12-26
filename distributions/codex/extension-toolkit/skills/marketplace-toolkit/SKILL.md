---
name: marketplace-toolkit
description: "Claude Code・Codex・Copilot CLI の 3 つのカタログ（marketplace.json）にプラグインを登録・更新・解除し、ルートの README の一覧と、対応する版の表を合わせる。「マーケットプレイスを作って」「カタログに登録」「Codexの市場を整備」で使う。Use when editing plugin catalogs and listings. SKIP when publishing or withdrawing a release (marketplace-publish)."
compatibility: Node.js 24 以上と Git が要る。
---

# カタログの管理

3 つのカタログと、ルートの README の一覧を、プラグインの正本に合わせる。変えるのは手元のリポジトリだけで、外部への公開はしない。
対象の決め方と進捗の残し方は [共通の進め方](../../references/authoring.md)、操作の引数は [生成と検査の手順](../../references/native.md) の 6 節と 8 節に従う。

## 責務

- カタログを新しく作る、プラグインを登録する、掲載の内容を正本に合わせ直す、掲載を外す
- 参照先・カタログの ID・依存が正しく、頼まれていないカタログが変わっていないことを確かめる
- ルートの README の一覧と、対応する版の表をそろえる（ADR-019）

## 責務外（他スキルが担当）

| 業務 | 担当 |
|---|---|
| プラグインを作る、配布先を増やす、説明や版を決める | `plugin-toolkit` |
| 参照先を旧構成から新しい配布物へ変える（`switch`） | `restructure-toolkit` |
| 公開の判定、公開した掲載の取り下げと差し替え（`withdraw`）、台帳への記録 | `marketplace-publish` |
| プラグインと Skill の README | `readme-toolkit` |

## トリガー条件

- 「新しいマーケットプレイス `acme-plugins` を作って」「マーケットプレイスを構築」
- 「`marketplace.json` に `dev-toolkit` を追加」「カタログに登録」「Copilot CLI のカタログにも載せて」
- 「Codex だけ掲載解除」「両方のカタログから外して」
- 「マーケットプレイスの README を最新化」「版の表がずれている」

「`dev-toolkit` を公開して」は `marketplace-publish`、「プラグインを作って」は `plugin-toolkit` へ渡す。

## 前提

| 決めること | 決まっていないとき |
|---|---|
| 対象のリポジトリ（Git のルート） | 尋ねる |
| プラグインの名前 | 尋ねる |
| どのカタログか（`claude-code`・`codex`・`copilot`） | 尋ねる。動かしているホストから推測しない |
| 新しいカタログの ID（カタログの名前） | 既にある `adapter.json` か、ほかのカタログの名前から案を示して尋ねる |

登録するプラグインは、配布物を生成し、正本の誤りを無くしておく。

## 実行モード判定

| 依頼・引数 | 操作 |
|---|---|
| カタログの無いリポジトリに、新しく作る | [カタログを作る](references/operations.md)（3 節） |
| `--add-plugin <名前>` | 登録（4 節）。既に載っていれば、内容を合わせ直すか、やめるかを確かめる |
| `--update-plugin <名前>` | 正本を直してから、登録をやり直す（5 節） |
| `--sync-readme` | [README の同期](references/readme-sync.md)だけ。カタログは変えない |
| `--remove-plugin <名前>` | 掲載の解除（6 節）。`--also-delete-files` があれば 7 節も見る |

カタログは `--target` で並べて指定する。`--host claude`・`codex`・`both` も使える。
`--non-interactive` では尋ねない。足りない指定か、要る承認が無ければ、何も変えずに終了コード 1 で止まり、指定し直す方法を伝える。

## 実行フロー

### 1. 状態と参照先を確かめる

プラグインの状態で、正しい参照先と、使える操作が決まる。状態は台帳（`docs/releases/<名前>.json`）で見る。

| 状態 | 正しい参照先 | 使える操作 |
|---|---|---|
| 旧構成（`plugins/<名前>/` だけ） | `./plugins/<名前>` のまま | 解除だけ。ほかは手で直す（[8 節](references/operations.md)） |
| 取り込み済み（旧構成も残る） | Claude Code と Codex は `./plugins/<名前>` のまま | 解除、README の同期、Copilot CLI への登録。参照先を変えるのは `switch` だけ |
| 新規・切替済み | `./distributions/<対象>/<名前>` | 全て |

参照先が `./plugins/<名前>` のままでも、旧構成が残っている間は誤りではない。書き換えて直さない。

### 2. プレビューを示す

操作を `--apply` なしで動かす。

```sh
node "$TOOL" register --root "$ROOT" --name "$NAME" --target claude-code,codex
node "$TOOL" sync-readme --root "$ROOT" --name "$NAME" --target claude-code,codex
node "$TOOL" unregister --root "$ROOT" --name "$NAME" --target codex
```

変わるファイルが、指定したカタログとルートの README だけであることを確かめて示す。止まったら、理由を伝え、[止まったとき](references/operations.md)（10 節）に沿って直す。

### 3. 適用する

依頼がその操作を求めていれば、同じ引数に `--apply` を足す。解除は、外すカタログと、残るものを示して承認を得てから適用する。

### 4. 確かめる

`check.mjs` を動かし、カタログの区分（`CATALOG_` で始まるもの）の不合格が無いことと、次を確かめる。Claude Code と Codex では、実測の記録がそろうまで `EVIDENCE_REQUIRED` の不合格が残る。登録の誤りではないので、足りない実測を示して `marketplace-publish` に渡す。

- [ ] 指定していないカタログ、`sources/`、`client-adapters/`、`distributions/`、`plugins/` が変わっていない
- [ ] 参照先が 1 の表どおりで、実在する
- [ ] 導入のコマンドの `<名前>@<ID>` が、カタログの ID と合っている
- [ ] 依存先が同じカタログに載っている。別のカタログへの依存は、許可がある（[依存の方針](../../references/policies/dependencies-policy.md)）
- [ ] ルートの README の行と版が、カタログと正本に合っている

### 5. 引き渡す

[完了前の確認](../../references/checklists/completion-checklist.md) で自己検証し、変わった行を見せて承認を得る（ADR-032）。カタログと README は同じコミットに入れると伝える。
公開まで頼まれていれば `marketplace-publish` に渡す。頼まれていなければ、次の候補として示すだけにする。

## 重要な制約

- 標準版（`portable`）は、どのカタログにも載せない。
- カタログに版を書かない。版の正本は `core/plugin.json`（旧構成では各 manifest）。
- 公開したカタログの ID を変えない。導入済みの利用者に更新が届かなくなる。
- 依存する側が載っている間は、依存先を外さない。
- 検査を通すために、掲載を外したり、試していない結果を台帳に書いたりしない。
- 掲載の解除で、プラグインの本体を消さない。本体の削除は別の依頼として扱い、`--also-delete-files` と `--confirm-destructive` の両方と、対象への承認がそろったときだけ行う。
- 公開した掲載を止める依頼は、台帳に残す必要があるので `marketplace-publish` に渡す。
- カタログと README の生成される行を、手で直さない。直すのは正本。手で直してよいのは、旧構成のプラグインの行と、README の説明・備考だけ。
- push・PR・マージ・タグ付けをしない。

## 参照

| 用途 | 資料 |
|---|---|
| 操作ごとの手順と、止まったときの直し方 | [操作](references/operations.md) |
| README の表の形と、同期の範囲 | [README の同期](references/readme-sync.md) |
| ルートの README に書くこと | [README の方針](../../references/policies/readme-policy.md) の 11.1 節 |
| 新しいカタログの雛形 | [marketplace/](../../references/templates/marketplace/) |
| 尋ね方と、スキルの呼び方 | [ホスト別の補足](../../references/host.md) |
