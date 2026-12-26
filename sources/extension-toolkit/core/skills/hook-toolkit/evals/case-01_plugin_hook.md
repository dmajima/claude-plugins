# Case 01: 新構成のプラグインに、助言のフックを足す

## 入力

| 項目 | 値 |
|---|---|
| 起動フレーズ | 「`dev-toolkit` に、設定ファイルを編集したら、検査のスキルがあることを知らせるフックを作って。Claude Code と Codex で」 |
| 引数 | なし |
| フラグ | なし |
| 既存状態 | 新構成。配布先は Claude Code・Codex・標準版。フックはまだ無い |

## 期待動作

### Phase 1: 種類と宛先を決める

止める必要が無いので、助言（`advice`）にする。次の行動に関わるので、宛先はモデルにする。
イベントは `PreToolUse`。matcher は、Claude Code が `Edit|Write|NotebookEdit`、Codex が `apply_patch`。

### Phase 2: 計画を示して足す

`add-hook` をプレビューで動かし、変わるファイルと、増えるイベント・matcher を示す。道具の名前がホストで違うので、`--event` は `claude-code/PreToolUse:Edit|Write|NotebookEdit` と `codex/PreToolUse:apply_patch` に分ける。依頼の範囲なので `--apply` を足して書く。
その後、共通処理に判定を書く。編集の道具から対象を取り出す部分は、雛形の入口のまま使う。

### Phase 3: 生成と検査

標準版は、理由を付けて未対応に分類する。版を上げ、`build` と `validate` を通す。増えた公開範囲を、台帳の承認待ちに書く。

### Phase 4: 発火と到達

隔離した設定で、対象の編集と対象外の編集を 1 回ずつ行う。標識 `[dev-toolkit:<機能>]` がモデルに届いたことと、対象外では何も出ないことを確かめる。

## 期待出力

| 項目 | 期待値 |
|---|---|
| 作られるファイル | `core/features.json`、`core/scripts/hooks/<機能>.mjs`、2 つの配布先の `hooks.json` と `run.mjs`、ランチャーの正本 |
| 変わるファイル | `targets.json`、2 つの配布先の `adapter.json`、`core/plugin.json` の版、台帳、`distributions/` と対応表（生成） |
| 登録に無いもの | 起動の行、シェル、失敗したときの扱い |
| 共通処理の入力と結果 | 助言の Schema に合う。入力は `worktree` と、そこからの相対の `paths` |
| 報告 | 発火の結果をホストごとに書く。動かせなかったホストは未確認と書く |
| 終了状態 | 利用者の承認を得て成功 |

## 分岐の根拠

`sources/dev-toolkit/targets.json` があり、書く場所・目的・配布先がそろっている。

## 関連ケース

- [case-04](case-04_non_interactive.md)（同じ依頼を非対話で受ける）
- [case-07](case-07_guard_unsupported_target.md)（種類が守りの場合）
