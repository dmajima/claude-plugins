# Case 03: license-info.json 不在時に新規収集

## シナリオ

新規ユーザがプラグインを作成中。`license-info.json` がまだ存在しない。

## 入力

保存先は明示された合成データに限定し、設定保存と対象への適用は個別に許可を得た条件で検証する。両ホストを対象とする場合は双方のマニフェストを照合する。

ユーザ:
> 新規プラグイン `foo-toolkit` に MIT ライセンスを追加

事前状態:
- 合成リポジトリで明示された `<repo_root>/.agent/.local/plugins/extension-toolkit/license-info.json` が不在。現在年を2026年とする。

## 期待動作

1. 指定先だけで不在を検出。他の保存先は探索しない
2. テキスト対話で以下を順次収集:
   - `copyright_holder`: `Taro Yamada`
   - `copyright_year`: 現在年（システム日付）をデフォルト、ユーザが Enter で確定
   - `author`: デフォルトは `copyright_holder` と同値
   - `label`: デフォルト `Taro Yamada用`、ユーザが `個人用` に変更
3. **質問機能または会話** で「保存する / 一時利用のみ」を確認
4. ユーザが「保存する」を選択
5. `<repo_root>/.agent/.local/plugins/extension-toolkit/license-info.json` が Git 除外・未追跡でリンクを含まないことを確認して新規作成（親ディレクトリも自動作成）
6. `plugins/foo-toolkit/LICENSE` 生成 + `plugin.json.license = "MIT"`
7. 検証 PASS

## 期待出力

### license-info.json

```json
{
  "version": 1,
  "licenses": [
    {
      "id": "taro-yamada",
      "type": "MIT",
      "copyright_year": "2026",
      "copyright_holder": "Taro Yamada",
      "author": "Taro Yamada",
      "label": "個人用"
    }
  ]
}
```

## 失敗条件

- `質問機能または会話` を呼ばずに保存してしまう（保存可否は重要選択）
- `license-info.json` を `.gitignore` 対象でない場所に保存する
- 親ディレクトリ未作成でファイル書き込み失敗
- `--non-interactive` で `--copyright-holder` も有効な `--license-id` もないのに処理を続行

## 分岐の根拠

保存された候補がなく、著作権者・年・保存の可否を個別に確認する。

## 関連ケース

- [case-04 非対話モードでの直接適用](case-04_non_interactive.md)
