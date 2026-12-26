# ホスト固有の項目、制限、公開する配布先

プラグインに入れるスキルで、配布先ごとに違うことの書き方。SKILL.md の本文は、全ての配布物で同じになる。

## 1. frontmatter を分ける

| 項目 | 書く場所 |
|---|---|
| `name`・`description`・`license`・`compatibility`・`metadata` | 正本の SKILL.md |
| それ以外（ホスト固有の項目） | `client-adapters/<対象>/<プラグイン>/skills/<スキル>.json` |

正本の SKILL.md にホスト固有の項目を書くと、`SKILL_FIELD` で不合格になる。アダプターには、足す項目だけを書く。

```json
{
  "formatVersion": 1,
  "frontmatter": {
    "argument-hint": "<対象のディレクトリ>",
    "allowed-tools": "Read, Grep"
  }
}
```

- 重ねられる項目は、ホストで違う。[生成先ごとの表記](../../../references/notation.md) の表で確かめる。Codex と標準版には、重ねる項目が無い。
- 同じ項目でも、ホストで働きが違う。`allowed-tools` は、Copilot CLI では確認なしの許可になる。どのホストでも、道具を足すと公開範囲の拡大として数えられる。
- `arguments` で引数に名前を付けると、`$<名前>` の形も Claude Code が本文で置換する。本文にその形があれば `HOST_EXPANSION` で不合格になる。

## 2. 制限を宣言する

制限を付けるスキルは、`targets.json` の `restrictions` に種類を書き、表せる配布先のアダプターに項目を重ねる。

| 種類 | 意味 | Claude Code | Copilot CLI | Codex・標準版 |
|---|---|---|---|---|
| `internal` | 利用者が直接起動しない。ほかのスキルから呼ぶ | `user-invocable: false` | `user-invocable: false` | 表せない |
| `manual` | モデルが自分の判断で起動しない | `disable-model-invocation: true` | `disable-model-invocation: true` | 表せない |
| `deny-tools` | 決めた道具を使わせない | `disallowed-tools` に道具を並べる | 表せない | 表せない |

表せない配布先には、そのスキルを出さない。説明文に「内部用」と書くだけの出し方は、制限にならない。

```json
{
  "skills": ["inspect", "collect"],
  "restrictions": { "collect": ["internal"] },
  "targets": {
    "codex": {
      "required": ["skill:inspect"],
      "unsupported": { "skill:collect": "直接の起動を止める指定を表せない" }
    },
    "claude-code": { "required": ["skill:inspect", "skill:collect"] }
  }
}
```

（例では、ほかのキーと配布先を省いている）

| 理由コード | 状態 | 直し方 |
|---|---|---|
| `RESTRICTION_UNEXPRESSED` | 宣言があるのに、制限を重ねずに出そうとしている | アダプターに項目を足す。表せない配布先なら、未対応に分類する |
| `RESTRICTION_UNDECLARED` | アダプターに制限の項目があるのに、宣言が無い | `restrictions` に宣言する。制限が要らないなら、項目を消す |

制限を外す変更は、公開範囲の拡大になる。未対応にした配布先で、そのスキルを呼び出す側の手順が成り立つかも確かめる。

## 3. 公開する配布先を選ぶ

- `add-skill` は、指定が無ければ、そのプラグインの全ての配布先を必須に分類する。
- 一部の配布先だけに出すときは `--target` で指定する。残りは未対応になり、理由には決まった文が入る。README にそのまま出るので、実際の理由に書き換える。
- 正本に置いたまま公開しないスキルは、`skills` の一覧に書かない。出力されず、`SKILL_UNLISTED` の報告だけが出る。
- 一部の配布先に出さないスキルへは、プラグインの README、ほかのスキルの本文、共通の資料からリンクしない。出さない配布先でリンクが切れて不合格になるので、名前だけを書く。
- 後から配布先を足すと、公開範囲の拡大になる。

必須・任意・未対応の使い分けは [公開する範囲とアダプター](../../plugin-toolkit/references/scope-and-adapters.md) の 2 節にある。

## 4. 発見一覧と合わせる

発見一覧は、導入したホストが見つけて並べるスキルの一覧。`targets.json` の分類と、次の 2 段で合わせる。

1. 生成した `distributions/<対象>/<プラグイン>/skills/` の直下が、その配布先の必須と任意のスキルに一致する。
2. 導入したホストの一覧が、1 と一致する。足りなければ、同じ名前の別のスキルが先に見つかっていないか、別のカタログから導入していないかを確かめる。

2 は実機でしか確かめられない。確かめていなければ、未確認と伝える。
