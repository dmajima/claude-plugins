# Case 60: 画面の登録（対話）

## 入力

隔離した Git ルートの合成ファイルで再現し、利用者の案件と設定には触れない。外部には接続しない。

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「S001_login の画面設計書を仕様に結び付けて管理したい」 |
| 引数 | 画面 ID `S001_login` |
| フラグ | なし（対話） |
| 既存状態 | 構成仕様 2.0 のハーネスがあり、画面の台帳はない。`.agent/references/specs/login-screen.md`、`specs/screens/S001_login.md`、`mocks/S001_login.html` と `S002_reset.html` がある |

## 期待動作

### Phase 1: 対象の確認
- `S001_login` の主仕様が `specs/login-screen.md` でよいかを確かめる。ほかに見つかった `S002_reset` は候補として示すだけにする

### Phase 2: 登録
- `register --screen S001_login=specs/login-screen.md` をプレビューし、作る台帳と画面一覧、主仕様・親の索引に加わる行、構成仕様の版が `2.1` になることを示す
- 確認を得てから `--apply --expect` を付けて適用する。画面設計書のリンクは、差分を確認した場合だけ `--link` で加える

### Phase 3: 結果
- `S001_login` のモックが「未照合」であることと、見比べて記録する手順を伝える
- 同期の基準・閾値と、主仕様の `status` を変えない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | `.agent/references/design/screens.json`、`.agent/references/design/README.md` |
| 変更ファイル | 主仕様の管理欄、`.agent/references/README.md` の 1 行、`.sync-state.json` の版。確認を得た場合だけ画面設計書の管理欄 |
| 外部への接続 | なし |
| 標準出力（要約） | 登録した画面、未照合のモック、未登録の候補 |
| 終了状態 | 成功 |

## 分岐の根拠

利用者が選んだ画面だけを登録する。作業 ID がなくても、登録と検査はできる（[画面管理仕様](../../../references/screen-spec.md)の節 7.2）。

## 関連ケース

- [case-61](case-61_register_non_interactive.md): 非対話
- [case-11](case-11_prepare_layout.md): 配置の準備だけの依頼
