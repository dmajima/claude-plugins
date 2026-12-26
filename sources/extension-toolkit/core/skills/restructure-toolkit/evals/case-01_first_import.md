# Case 01: 旧構成のプラグインを初めて取り込む

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「プラグイン sample を新構成に移して」 |
| 引数 | なし |
| 既存状態 | `plugins/sample/` だけがある。`sources/sample/` と台帳は無い。フックは無い |

## 期待動作

### Phase 1: 状態の確認
- 台帳と正本が無いことから、段階 1 から始める
- 取り込み元のコミットと、対象の枝を示す

### Phase 2: 基準
- 発見一覧とファイルの一覧を採り、採れなかった項目を「未確認」と書く

### Phase 3: 取り込み
- `import` のプレビューで、作るファイルの件数と確かめる箇所を示す
- 適用の後、取り込みの結果だけを 1 つのまとまりにする

### Phase 4: 手直しと生成
- 確かめる箇所を順に直し、版を旧構成より上げる
- `build`・`record --type pending`・`validate` を順に行い、公開する範囲の差を示す

## 期待出力

| 項目 | 期待値 |
|---|---|
| 生成ファイル | `sources/sample/`、`client-adapters/<対象>/sample/`、`distributions/<対象>/sample/`、`docs/imports/sample.json`、`docs/releases/sample.json`、`docs/maps/sample.json` |
| 報告 | 取り込んだコミット、直した箇所、公開する範囲の差、確かめていないこと、次に要る判断（切替） |
| 終了状態 | 成功。カタログと `plugins/sample/` は変わらない |

## 分岐の根拠

`plugins/sample/` だけがあり、台帳が無いこと。

## 関連ケース

- `case-02_reimport_kept.md`（2 回目以降）
- `case-04_switch_without_evidence.md`（切替まで頼まれた場合）
