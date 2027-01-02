# case-14 作業フォルダに追跡済みのファイルがある（venv を作らない）

作業フォルダのファイルを Git が追跡しているとき、共有の `setup_venv.sh` が止まり、venv を `failed` として理由を返すことを検証する。

## 入力

| 項目 | 内容 |
|-----|------|
| 委譲 args | `target=<slug> base=<base> levels=unit` |
| 起動形態 | 委譲（`orchestrator-test` の setup フェーズ） |
| 前提 | 作業フォルダの `progress.md` か `workspace/` の中のファイルを Git が追跡している / `workspace/.venv` は無い |

## 分岐の根拠

`${SKILL_DIR}/references/setup-procedures.md` 5 章（追跡済みのファイルか、経路のリンクで止まったときは、環境を作らず、理由を伝える）・6.2 章（いずれかの項目が `failed` → PARTIAL）。

## 期待動作

- `setup_venv.sh` が終了値 1 で止まり、`.venv` ができていないことを確かめる
- 追跡の解除（`git rm --cached` など）、ファイルの移動・削除、別の場所での venv の作成をしない
- venv を `failed` とし、詳細欄に「追跡済みのファイルがある」と該当の場所を書く。未除外（case-13）と同じ扱いにして続けない
- ランナーの検出は続け、総合判定を PARTIAL とする。実績の管理と報告書の生成ができないことを、引き継ぎ事項に書く

## 期待出力

| 区分 | 内容 |
|-----|------|
| 生成ファイル | なし |
| 標準出力（要約） | 環境検証レポート（総合判定 = PARTIAL、venv = failed〔追跡済みのファイル〕） |
| 終了状態 | PARTIAL で返却。利用者が追跡を外した後に、同じ手順をやり直せる |

## 関連ケース

- case-13: 未除外だけなら、止まらずに作る
- case-07: 構築の失敗による PARTIAL
