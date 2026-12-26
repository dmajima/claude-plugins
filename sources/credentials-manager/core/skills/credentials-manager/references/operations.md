# 管理操作仕様（save / update / delete / repair）

既存の JSON 保管先が明示された場合の専用資料。どのホストでも同じ保管先を使う。OS 保管先のプレビューは [共通手順](../../../references/local-vault.md) を使う。

[既存ストアの手順](claude-store.md) の書き込み操作を定義する。有無の確認と一覧は [credentials-reader](../../credentials-reader/SKILL.md) を使う。

## 1. ストアファイル形式

`credentials.json`（JSON / UTF-8 / BOM なし）:

```json
{
  "credentials": {
    "<credential-name>": {
      "type": "api_key | token | password | custom",
      "value": "<the secret value>",
      "description": "What this credential is for",
      "urls": ["https://api.example.com/v1/orders"],
      "domains": ["api.example.com"],
      "auth_method": "header:Authorization:Bearer",
      "created_at": "ISO 8601 timestamp",
      "updated_at": "ISO 8601 timestamp"
    }
  }
}
```

### フィールド

| フィールド | 必須 | 内容 |
|----------|-----|------|
| `type` | 必須 | `api_key` / `token` / `password` / `custom` |
| `value` | 必須 | 秘密値（フル文字列） |
| `description` | 必須 | 用途の説明（人間可読） |
| `urls` | 任意 | 旧形式の URL 指定。ワイルドカードを利用許可に使わない |
| `domains` | 任意 | 関連ドメイン。ホストだけの一致で認証情報を送らない |
| `auth_method` | 任意 | 旧形式の方式。クエリで秘密値を送信しない |
| `created_at` / `updated_at` | 必須 | ISO 8601 タイムスタンプ |

### 保管場所と検査

- プロジェクトを明示した場合は `<repo_root>/.claude/.local/plugins/credentials-manager/credentials.json`、ユーザー領域を明示した場合は `~/.claude/.local/plugins/credentials-manager/credentials.json` だけを対象にする。パスが曖昧、途中にリンクがある、他者がアクセス可能、または保管先が不明な場合は停止する。別スコープへの切替は行わない。
- リポジトリ内の保管先は `git check-ignore --no-index` でディレクトリ、対象ファイルと退避先の実効除外を確認する。`git ls-files -- .claude/.local/` が空であることも必要。除外・追跡状況を確認できない場合は処理を停止する。設定や追跡状態を自動で変更しない。
- [安全上の制約](security.md) を適用し、利用者自身が非公開端末で信頼できる管理機能を使う。このプラグインには旧 JSON の非表示入力用プログラムがない。条件を満たせない場合は保管先を開かない。識別名以外の値を会話で受け付けない。

## 2. 保存（save）

未登録の識別名のみ。既存名・重複したキーがあれば停止する。保存内容と保管先を本人が確認し、秘密値は端末の非表示入力に限定する。登録日時と更新日時を設定し、既存ファイルの文字コード・改行を維持する。

## 3. 編集（update）

識別名が完全一致する 1 件が対象。更新する項目を確認し、値を含まない差分だけを示す。承認後に状態が変わっていたら停止する。登録日時は維持し、更新日時だけを変更する。

## 4. 削除（delete）

識別名と範囲を確認し、完全一致 1 件の場合のみ対象を提示する。引数で指定された場合も、実行直前に利用者が対象を明示承認する。拒否・無応答・不一致の場合は何もしない。

## 5. 修復（repair）

破損を検知しても自動処置しない。本人が修復を依頼した場合のみ、上書きしない退避先と Git 除外を確認する。`credentials.json.bak.<timestamp>` に保全して検証し、失敗時は中止する。復元を優先し、空ストアの初期化は損失範囲を説明して別に明示承認を得た場合だけ行う。非対話では操作しない。

参照スキルとの境界は [credentials-reader](../../credentials-reader/SKILL.md) の引き継ぎの資料に従う。対象や操作を確定できない場合、会話への秘密入力で代替しない。
