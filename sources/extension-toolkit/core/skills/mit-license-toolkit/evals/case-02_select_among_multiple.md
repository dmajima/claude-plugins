# Case 02: license-info.json に複数エントリ存在し 質問機能または会話で選択

## シナリオ

複数のクライアントワークを 1 つのリポジトリで管理しており、`license-info.json` に 2 件のエントリが登録されている。

## 入力

保存先は明示された合成データに限定し、設定保存と対象への適用は個別に許可を得た条件で検証する。両ホストを対象とする場合は双方のマニフェストを照合する。

ユーザ:
> `acme-toolkit` プラグインに MIT ライセンスを追加

事前状態:
- `license-info.json` に 2 件:
  ```json
  {
    "version": 1,
    "licenses": [
      { "id": "personal", "type": "MIT", "copyright_year": "2026", "copyright_holder": "Taro Yamada", "author": "Taro Yamada", "label": "個人プロジェクト用" },
      { "id": "acme", "type": "MIT", "copyright_year": "2026", "copyright_holder": "Acme Corporation", "author": "Acme Corporation", "label": "Acme 社プロジェクト用" }
    ]
  }
  ```
- `plugins/acme-toolkit/` 配下に LICENSE / `plugin.json.license` なし

## 期待動作

1. `license-info.json` を解決、`licenses[]` 2 件を検出
2. `質問機能または会話` で利用エントリを選択（選択肢ラベルは `label`、description に holder + year）
   - 選択肢: `個人プロジェクト用` / `Acme 社プロジェクト用` / `新規追加` / `キャンセル`
3. ユーザが「Acme 社プロジェクト用」を選択
4. `plugins/acme-toolkit/LICENSE` を生成（`Copyright (c) 2026 Acme Corporation`）
5. `plugin.json.license = "MIT"` 設定
6. 検証 PASS、`readme-toolkit` / `marketplace-publish` への接続案内

## 期待出力

選択した識別子に対応する著作権者と年を記載した LICENSE、両対応なら双方の license が MIT。

## 失敗条件

- 自動適用してしまう（複数あるときは選択 UI 必須）
- 選択肢の名称や著作権者を示さず、番号だけで選択させる
- 選択肢に「キャンセル」が含まれない（重要選択は中止可能であるべき）

## 分岐の根拠

指定された保存先に複数候補があり、利用者が識別子を選択するまで確定できない。

## 関連ケース

- [case-03 license-info.json 不在時に新規収集](case-03_collect_when_absent.md)
