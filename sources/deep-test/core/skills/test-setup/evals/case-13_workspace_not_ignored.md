# case-13 作業フォルダが Git の除外の設定に入っていない（止まらずに venv を作る）

対象リポジトリの `.gitignore` に `/.agent/.local/` の行が無いとき、venv の構築を止めずに続け、未除外を引き継ぎ事項に書くことを検証する。

## 入力

| 項目 | 内容 |
|-----|------|
| 委譲 args | `target=<slug> base=<base> levels=unit --non-interactive` |
| 起動形態 | 委譲（`orchestrator-test` の setup フェーズ・非対話） |
| 前提 | 作業フォルダの中に追跡済みのファイルもリンクも無い / `.gitignore` に `/.agent/.local/` の行が無い / `workspace/.venv` は無い / Python 3.11 以上と依存の取得ができる |

## 分岐の根拠

`${SKILL_DIR}/references/setup-procedures.md` 5 章（`ignored: false` は止めずに続ける。非対話では、未除外であることを引き継ぎ事項に書く）、`${PACKAGE_DIR}/references/execution-context.md`「同じタスクを使う」（`--non-interactive` では尋ねない）、`${PACKAGE_DIR}/scripts/_shared/work/guide.md` 3 章。

## 期待動作

- 共有の `setup_venv.sh` を `-WorkDir <workspace の絶対パス> -MinPythonVersion 3.11` で実行する
- 出力の `ignored: false` を読み、失敗とみなさない。終了値と、実行ファイル・Python の版・依存の版の確認で成否を決める
- 質問をしない。`.gitignore` を変えない。別の場所に venv を作って避けることもしない
- venv を `created` とし、引き継ぎ事項に、作業フォルダが未除外であることと、足す 1 行（`/.agent/.local/`）を書く

## 期待出力

| 区分 | 内容 |
|-----|------|
| 生成ファイル | `workspace/.venv`。`.gitignore` は変わらない |
| 標準出力（要約） | 環境検証レポート（venv = created・ランナーの結果）+ 未除外の引き継ぎ |
| 終了状態 | 未除外だけでは PARTIAL にしない。総合判定は、ほかの項目で決まる |

## 関連ケース

- case-07: venv の構築に失敗した場合（PARTIAL）
- case-14: 追跡済みのファイルがある場合（作らずに止まる）
