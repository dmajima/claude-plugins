# Case 01: 新構成のプラグインの README を書く

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`dev-toolkit` の README を書いて」 |
| 引数 | `--plugin dev-toolkit` |
| 既存状態 | 新構成。`create` で作ったままの最小の README と `readme.md` がある。配布先は Claude Code・Codex・標準版。スキルは 2 つ、編集の前に知らせるフックが Claude Code と Codex にある |

## 期待動作

### Phase 1: 正本から読み取る

- `targets.json` から、標準版ではフックが未対応であることと理由を読む
- `adapter.json` から、カタログの ID と要るランタイムを読む
- 2 つの SKILL.md から、依頼の言葉、書き込む場所、止まる場合を読む

### Phase 2: 書き分ける

- `core/README.md` に、何ができるか、依頼の例、知っておくことを書く。ホストのコマンドは書かない
- Claude Code の `readme.md` に、導入手順の A〜D と、通知の宛先を書く。依存するプラグインが無いことも書く
- Codex の `readme.md` に、導入のコマンドと、フックの承認が要ることを書く
- 標準版の `readme.md` に、カタログに載らないことと、通知が無いことを書く

### Phase 3: 通して読む

- 版を上げて `build` と `validate` を通し、3 つの配布物の README をそれぞれ最後まで読む

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変更ファイル | `core/README.md`、3 つの `readme.md`、版、配布物、対応表 |
| 差し込み位置 | 2 つとも 1 つずつ残る |
| 報告 | 配布先ごとの違い、動かして確かめていない手順 |
| 終了状態 | 成功 |

## 分岐の根拠

対象がプラグインで、`sources/<名前>/targets.json` がある。

## 関連ケース

- [case-10](case-10_legacy_plugin_readme.md)（旧構成の場合）
