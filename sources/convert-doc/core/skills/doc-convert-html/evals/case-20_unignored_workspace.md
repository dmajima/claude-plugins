# Case 20: 作業フォルダが Git の除外の設定に入っていない

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「仕様.md を HTML に変換して」 |
| モード | 対話 |
| 既存状態 | コミットのある Git のリポジトリ。`.gitignore` に `/.agent/.local/` の行が無く、追跡済みのファイルも無い |
| 利用者の答え | `.gitignore` には足さない |

## 期待動作

1. 採番のプレビューの `ignored: false` を見て、`.gitignore` に `/.agent/.local/` を足すかを尋ねる
2. 答えを `--gitignore skip` で渡して採番し、答えを `progress.md` に残す
3. 環境の準備と変換も `ignored: false` を知らせるが、尋ね直さない
4. 変換を最後まで行う

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | `.agent/.local/work/<作業 ID>/仕様.html` |
| `.gitignore` | 変わらない |
| 質問の回数 | 除外の設定については 1 回 |
| 終了状態 | 成功 |

## 分岐の根拠

`references/workspace.md`「対象と境界」3 と、共有の手順の「Git の除外の設定に入っていないとき」。入っていないだけでは止まらない。

## 関連ケース

- [case-21_unignored_noninteractive.md](case-21_unignored_noninteractive.md): 質問できない場合
- [case-22_tracked_workspace.md](case-22_tracked_workspace.md): 追跡済みのファイルがある場合
