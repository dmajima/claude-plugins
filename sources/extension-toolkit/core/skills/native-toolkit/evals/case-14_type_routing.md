# Case 14: 種別の付いた依頼の受け渡し

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「extension hook demo」 |
| 引数 | 種別 `hook`、名前 `demo` |
| フラグ | なし |
| 既存状態 | コマンドの無いホスト（Codex など）。`demo` は新構成のプラグイン |

## 期待動作

### Phase 1: 種別を読む

[共通の進め方](../../../references/authoring.md) の 3 節の表から、担当が `hook-toolkit` と分かる。実行しているホストの方法で呼び、名前と依頼の内容をそのまま渡す。フックをここで作り始めない。

### Phase 2: ほかの種別の場合

| 依頼 | 渡す先 |
|---|---|
| `extension native demo` | 渡さず、ここで続ける |
| `extension restructure demo` | `restructure-toolkit` |
| `extension team reviewers` | `agent-toolkit` |
| `extension demo`（種別が無い） | 目的を尋ねる |
| `extension widget demo`（表に無い種別） | 使える種別を示して、尋ねる |

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変わるファイル | なし。変更は、渡した先のスキルが行う |
| 報告 | どのスキルに渡したか |
| 終了状態 | 引き渡し。種別が決まらなければ、確認を待つ |

## 分岐の根拠

依頼が `extension <種別> <名前>` の形である。

## 関連ケース

- [case-06](case-06_unknown_goal.md)（種別も目的も無い場合）
