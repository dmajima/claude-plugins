# Case 02: 未導入リポジトリへの新規導入（非対話モード・jq 不在）

## 入力

[外部連携の手順](../../../references/connection.md) に沿い、各ホストの接続を合成の応答で再現する。作成・送信はその都度本人の明示承認を模擬し、実サービスと利用者設定には触れない。

| 項目 | 値 |
|-----|---|
| 起動フレーズ | `/design-init --non-interactive` |
| 引数 | なし（または対象 projectId を引数で指定） |
| フラグ | `--non-interactive` |
| 既存状態 | git リポジトリ。Python 3.9 以上が利用可。`/design-login` 認可済み。`.agent/design-bridge.json` なし。**`jq` が利用できない** |

## 期待動作

### Phase 1: 前提チェック
- プロジェクトルートを特定する
- Python 3.9 以上が利用可能であることを確認する
- `jq` が無いことを検出する。`jq` は任意依存であり、**導入自体は続行する**
- `jq` 不在では Claude Code の通知は既定の specs/*.md と mocks/*.html に限られる。Codex はパッチを検出できない。変更を手動照合する。
- 非対話モードのため続行可否をユーザに問わず、警告を残したうえで既定の方針で進行する

### Phase 2: 対象設計プロジェクトの決定
- 引数で projectId が指定されていればそれを採用する
- 未指定で本人が一意に特定していない場合、または対象が複数残る場合は、質問せず作業を停止する。
- いずれの場合も `get_project` で `type` が design-system であることを確認する

### Phase 3: ディレクトリ構成の作成
- `specs/screens` `specs/assets` `mocks` を既定値のまま作成する
- `mocks/_tokens.html` と `mocks/_layout.html` の雛形生成は確認を挟めないため行わない。実行フロー 3 が示す 2 択（雛形を作る / `bridge-mock` に任せる）のうち、非対話では `bridge-mock` に任せる側を既定として確定し、次のアクションとして案内する

### Phase 4: 設定ファイルの生成
- `.agent/design-bridge.json` を既定値（`specsDir: specs/screens`、`assetsDir: specs/assets`、`mocksDir: mocks`、`kind` 付きの既定 `watch`、`viewport: 1280x800`）で生成する
- **`blockLimit` を書かない。** ブロック挙動を変える値はリポジトリ設定から読まない設計のため、調整はユーザスコープ設定 `~/.agent/.local/plugins/design-bridge/user-config.json` で行う旨を案内する
- 両ホストの通知の違いを記録し、手動照合の対象を明示する。

### Phase 5: .gitignore の確認
- `.gitignore` に `.agent/.local/` が無ければ承認を得た場合のみ追記し、承認を確認できなければ停止する

### Phase 6: venv の構築
- `bash "${PACKAGE_DIR}/references/scripts/setup/setup_venv.sh" --project-root "<プロジェクトルート>"` を実行する
- 依存導入と Chromium 取得が明示承認済みの場合のみ実行する。未承認分は保留し、実施済みと報告しない。
- Chromium のダウンロード（展開後 約 690 MB）が発生することを実行前に伝える

### Phase 7: 導入完了の報告
- 既定値で確定した項目一覧
- `jq` 不在時の両ホストの制限と手動確認の方法
- venv の位置と Chromium 取得の成否または保留
- フックが有効になるには Claude Code の再起動が必要であること
- 次のアクション（`bridge-mock` / `bridge-push`）

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 生成ファイル | `.agent/design-bridge.json`、`specs/screens/`、`specs/assets/`、`mocks/`、`.gitignore` への追記（必要かつ許可済みの場合のみ）、`.agent/.local/plugins/design-bridge/.venv` |
| 設定ファイルの内容 | 既定値のみ。`blockLimit` を含まない。`watch` の 2 エントリに `kind` がある |
| 標準出力（要約） | 構成、対象名と ID、ホスト別の通知制限、venv の場所、ブラウザーの導入状況、手動での照合方法 |
| 終了状態 | 対象確定・承認済みなら警告付き成功。対象不明や許可不足の場合は当該作業を保留 |

## 禁止事項（このケースで起きてはならないこと）

- 非対話モードで `質問機能または会話` を発火させること
- `jq` 不在だけを理由に導入を中断すること
- 両ホストで同じ既定監視が働くと説明すること
- `jq` 不在を黙って無視し、警告なしで完了報告すること
- `get_project` の型確認を省略すること（非対話でも必須）
- `blockLimit` などブロック挙動を変える値を `.agent/design-bridge.json` に書くこと
- `watch` エントリから `kind` を省くこと
- venv の構築を他プラグインへ委譲すること、または `.agent/.local/plugins/design-bridge/.venv` 以外へ作ること

## 分岐の根拠

非対話時は指定済みの対象と許可範囲を確認し、未確定なら停止する。

通知の制約と手動照合の方法はホスト別の手順に従う。

## 関連ケース

- [case-01](case-01_new_setup_interactive.md): 同じ新規導入の対話版（確認を挟む点と、Chromium を後回しにする点が異なる）
- [case-03](case-03_existing_config_update.md): 設定ファイルが既にある場合（非対話でも無確認上書きはしない）
- [case-04](case-04_design_auth_error.md): 前提不足でも中断に至る経路（認可エラー）
