# Case 04: README 同期のみ

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | "マーケットプレイス README を最新化" |
| 引数 | `--host claude --sync-readme` |
| フラグ | `--sync-readme` |
| 既存状態 | `marketplace.json` あり、各プラグインの `plugin.json` 存在、README は手動更新が古いまま |

## 期待動作

### Phase 1: モード判定

`--sync-readme` 検出 → **README 同期モード**。

### Phase 2: marketplace.json + 各 plugin.json 読込

```python
mp = read_json("./.claude-plugin/marketplace.json")
for entry in mp["plugins"]:
    pj = read_json(f"./{entry['source']}/.claude-plugin/plugin.json")
    versions[entry["name"]] = pj["version"]
```

### Phase 3: 既存表の版同期

[`../references/readme-sync.md`](../references/readme-sync.md) のロジックに従い、`README.md` の既存表で掲載済みの行を特定し、版だけを同期する。共通表では備考と両ホストのコマンドを維持する。

| 列 | 値 |
|---|----|
| プラグイン名 | `marketplace.json` の各エントリ |
| 説明 | 既存の記載を保持 |
| バージョン | 各 `plugin.json` の `version`（最新化） |
| インストール | 固定形式 |

### Phase 4: 必須セクション補完

README に必須セクションが欠落している場合、テンプレートから補完:

| 欠落項目 | 補完元 |
|--------|--------|
| マーケットプレイスの追加方法（A: URL / B: ローカル複製）| `templates/marketplace/README.md` |
| 自動更新の有効化 | 同上 |

補完時はユーザに通知（差分提示）。

### Phase 5: 検証

| 項目 | 動作 |
|-----|------|
| Claude Code の導入コマンドがある行数とカタログの件数が一致 | 必須 |
| バージョン列が `plugin.json` と一致 | 必須 |
| 必須セクション存在 | 必須 |

### Phase 6: 引き渡し

```text
マーケットプレイス README を同期しました。

更新内容:
- プラグイン一覧の {N} 行を同期
- バージョン列: {変更プラグイン一覧}
- 補完したセクション: {あれば一覧}

次のステップ:
- 内容を確認後、コミット
```

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 変更ファイル | `README.md` |
| 標準出力 | 同期完了 + 差分プレビュー |
| 終了状態 | 成功 |

## 分岐の根拠

`--sync-readme` フラグのみ → README のみ同期、`marketplace.json` 編集なし。

## 関連ケース

- `case-02_add_plugin.md`（追加時に自動同期）
- `case-03_remove_plugin.md`（削除時に自動同期）
