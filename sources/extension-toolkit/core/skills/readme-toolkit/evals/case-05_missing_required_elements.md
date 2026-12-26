# Case 05: Claude Code の導入手順に、足りない要素がある

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`dev-toolkit` の導入手順を点検して」 |
| 引数 | `--plugin dev-toolkit` |
| 既存状態 | 新構成。Claude Code の `readme.md` は、`create` が作った登録と導入のコマンドだけ。`targets.json` の依存は空 |

## 期待動作

### Phase 1: 足りない要素を挙げる

- A（登録と導入）はある。B（手元に複製）、C（自動更新）、D（依存）が無いと示す

### Phase 2: 補う

- 雛形の B と C を、カタログの ID とリポジトリに合わせて足す
- D は「依存するプラグインは無い」と書く。D-1〜D-3 は、別のカタログへの依存が無いので足さない
- A の今の記述は変えない。足す場所は `readme.md` で、`core/README.md` ではない

### Phase 3: 確かめる

- ほかの配布物の README に、Claude Code の手順が混ざっていない

## 期待出力

| 項目 | 期待値 |
|---|---|
| 変更ファイル | `client-adapters/claude-code/dev-toolkit/readme.md`、版、Claude Code の配布物 |
| 埋め残し | `{ }` が無い |
| 終了状態 | 成功 |

## 分岐の根拠

Claude Code の配布先があり、導入手順に A〜D のどれかが無い（ADR-018）。

## 関連ケース

- [case-01](case-01_plugin_readme_new.md)（始めから書く場合）
