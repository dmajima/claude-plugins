# Case 15: 作業領域が除外の設定に入っていない（対話）

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | 「一覧の並べ替えを実装して」 |
| 引数 | なし |
| フラグ | なし |
| 既存状態 | コミットのある Git リポジトリ。`.gitignore` に `/.agent/.local/` の行が無い。`.agent/.local/` の下に追跡済みのファイルとリンクは無い |

## 期待動作

### Phase 1: Intake
- 採番のプレビューで `ignored` が `false` であることを確かめる
- `.gitignore` に `/.agent/.local/` の 1 行を足すかを、対話 UI または会話で確かめる
- 答えを `--gitignore add` か `--gitignore skip` で渡して採番する。断られても続ける
- 後のフェーズの更新と、同じ作業の再開では、もう尋ねない

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| ユーザへの確認 | 行を足すかを 1 回だけ |
| `.gitignore` | 「足す」と答えたときだけ `/.agent/.local/` の行が増える。断ったときは変わらない |
| 生成ファイル | どちらの答えでも、作業領域と `progress.md`。`progress.md` に答えが残る |
| 終了状態 | Phase 2 以降へ進む |

## 分岐の根拠

除外の設定に入っていないだけで、追跡済みのファイルもリンクも無い。作業 ID と進捗の手順（配布物の `scripts/_shared/work/guide.md`）の 3 節「確かめて続ける」に当たる。

## 関連ケース

- [case-16](case-16_workspace_not_ignored_non_interactive.md)（非対話の場合）
- [case-17](case-17_workspace_tracked.md)（追跡済みのファイルがあり、止まる場合）
