# case-08 toggle on

skill-router スキルが `skill-router を再有効化して` 系の依頼に対し、`/router-toggle on` を案内する正例。case-03 の裏返しケース。

## 入力

| 項目 | 内容 |
|-----|------|
| 起動フレーズ | "skill-router を再有効化して" |
| 既存状態 | `<base>/disabled` フラグが少なくとも 1 つの解決階層に存在（OFF 状態） |
| モード | 対話 |

## トリガープロンプト

```text
skill-router を再有効化して
```

## 期待動作

| Phase | 動作 |
|-------|------|
| 1 | skill-router スキルが起動する（high 帯） |
| 2 | `/router-toggle on` を案内、または直接実行 |
| 3 | 3 階層すべて（`${CLAUDE_PLUGIN_DATA}` / `<repo>` / `~`）の `disabled` ファイルを順次削除 |
| 4 | 削除した数をユーザに提示 |
| 5 | 「次回 UserPromptSubmit から有効化されます」を補足 |

## 期待出力

| 出力 | 内容 |
|-----|------|
| 標準出力 | `skill-router toggled ON (cleared N flag(s))`（N は削除した階層の数。0 のこともある） |
| 副作用 | 全階層の `disabled` ファイル削除（存在した分のみ） |
| べき等動作 | 既に ON 状態（`disabled` 不在）でも何もエラーにならず ON を維持 |
| 追跡済み | どれか 1 つの階層のフラグが追跡されているなら、どの階層のフラグも削除せず、終了コード 1 で理由を示す |
| 途中がリンクの階層 | その階層のフラグは、推薦の側も見ないので、数えない。使う階層が残っていれば再開する。1 つも無ければ終了コード 1 |

## 分岐の根拠

`commands/router-toggle.md` の有効化処理と `scripts/lib/places.mjs` の `findPlaces()`（フラグを探す 3 階層）。フックは 3 階層を OR 条件で参照するため、再有効化時には全階層を順次削除する必要がある（`/router-toggle off` で `${CLAUDE_PLUGIN_DATA}` に作られたフラグを `~` 階層の確認だけでは消せない）。

## 関連ケース

- `case-03_disable` — 無効化（`/router-toggle off`）正例（裏返し関係）
- `case-02_status` — トグル状態確認

## 備考

- 同義表現として「ルーティングを戻して」「router を ON にして」「skill-router 復活させて」等もカバー
- べき等性の検証: 同じ `on` を複数回実行してもエラーにならない
- 永続的に無効化したい場合は `enabledPlugins` から外すことを案内するのも親切
