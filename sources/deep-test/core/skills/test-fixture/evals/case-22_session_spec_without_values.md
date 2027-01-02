# case-22 セッションの Cookie を確かめる spec を作る（値を expect に渡さない書き方にする）

セキュリティのケースのために、Cookie の属性とセッション ID の変化を確かめる `.spec.ts` を用意するとき、不合格のときに値が誤りの文に出る書き方を避けることを検証する。

## 入力

| 項目 | 内容 |
|-----|------|
| 起動フレーズ | 「セッションの Cookie に Secure と HttpOnly が付くことと、ログインで ID が変わることを、繰り返し確かめられるようにして」 |
| 起動形態 | 単独（ユーザー直接起動・対話） |
| 前提 | web-app・認証 EP あり / 認証フィクスチャは作成済み / Cookie の名前は `connect.sid` |

## 分岐の根拠

`${SKILL_DIR}/references/fixture-patterns.md` 1.4（Cookie とトークンの確かめ方）、`${PACKAGE_DIR}/references/playwright-test.md` 3.1（値を誤りの文に出さない）、`fixture-architect` の評価観点 7。

## 期待動作

- Cookie は、名前と属性（`secure`・`httpOnly`・`sameSite`）だけを取り出してから比べる。`expect(cookie)` や `expect(await context.cookies())` に、丸ごと渡さない
- セッション ID の変化は、比べた結果（真偽）だけを `expect` に渡す。`expect(after).not.toBe(before)` と書かない
- 件名・`expect` の説明・投げる誤り・`console.log` に、Cookie・トークン・パスワードの値を入れない
- 既にある spec が値を渡す書き方なら、直す案を示し、認められた分だけを変える
- `fixture-architect` の自己チェックで、値を渡す書き方が残っていないことを見る

## 期待出力

| 区分 | 内容 |
|-----|------|
| 生成ファイル | SUT のテストディレクトリに `session.spec.ts`。`fixtures.yaml` は、足したフィクスチャがあれば更新する |
| 標準出力（要約） | 作った spec と、値を出さない書き方にしたこと |
| 終了状態 | 正常終了 |

## 関連ケース

- case-06: 認証情報のハードコードを避ける
