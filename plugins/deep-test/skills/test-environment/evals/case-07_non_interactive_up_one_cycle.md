<!-- TEST-ENVIRONMENT-EVAL-07-SENTINEL-v1 -->
# case-07 明示許可を受けた非対話での up（down までのワンサイクル完結を条件とする一時的副作用）

非対話モードで `action=up` が今回の起動・撤収と削除の許可がある場合のみ**許可**される分岐を検証する。up は「down までのワンサイクル完結」を条件とする一時的副作用として整理され（test-setup の「永続的副作用を作らない」原則とは区別）、health 到達 → endpoints / exec_forms 確定 → status 更新まで自動進行する。

## 入力

| 項目 | 内容 |
|-----|------|
| 委譲 args | `target=orderapp-web base=<base> action=up run-id=R20260719-140000 --non-interactive` |
| 起動形態 | 委譲（`orchestrator-test` の Phase 5 手順 0。全ゲート通過後・start-run 直前） |
| 前提 | provision 済み（`config_validated: true`・endpoints の health は `unknown`）。docker デーモン疎通 OK。`up --wait --wait-timeout 120` が成功し全サービス healthy 到達。今回の起動・停止と専用ボリューム・孤立コンテナの削除を本人が明示許可済み。作業 ID・対象・所有の照合に成功し、混在なし。 |

## 分岐の根拠

SKILL.md「実行モード判定」（非対話: up には明示許可が必要〔down までのワンサイクル完結を条件〕）・「action 分岐」（up = 全ゲート通過後・start-run 直前 = Phase 5 手順 0）、`${PACKAGE_DIR}/references/execution-policy.md` 9 章非対話既定値表（environment up = 起動許可を確認・ワンサイクル完結条件・永続的副作用は作らない）、`${SKILL_DIR}/references/environment-procedures.md` 8.1 章（up 手順）・9 章縮退表 8 行目（非対話モード = 明示許可のある up のみ）、`${PACKAGE_DIR}/references/yaml-schema-environment.md` 10 章（lifecycle のコマンド規約形）・11 章（status の更新）。

## 期待動作

- 今回の起動・専用資源の撤収と削除への明示許可を確認する。許可がなければ up せず停止する
- `docker version` 疎通 → `lifecycle.up_command`（コマンド規約形: up と同一 `-f` 群 + `-p {slug}-test` + `--env-file`）を実行する
- `--wait` は detached を含意するため `-d` を付けない。healthcheck 未定義サービスのみ curl（127.0.0.1）で補助確認する（固定スリープ禁止）
- health 到達を実測してから `status.state: healthy`・`endpoints[].health: healthy` に更新する（実測前に healthy と書かない）
- `exec_forms[]` の command_template / runner_hint を確定し、`status`（`last_action: up` / `last_run_id`）を更新する
- 返却に `start-run --environment` の材料（project 名・base URL）と、run 完了後は Phase 6 判定を経て down でワンサイクルを完結する旨を含める（up したまま放置しない前提の明示）
- performance レベルが scope に見込まれる場合は免責注記材料（コンテナ派生環境・性能非代表）を返却に含める

## 期待出力

| 区分 | 内容 |
|-----|------|
| 生成ファイル | environment.yaml の `status` 更新（`state: healthy`・`endpoints[].health: healthy`・`last_action: up`・`last_run_id`） |
| 標準出力（要約） | 環境構築結果サマリ（up 成功・endpoints / exec_forms・start-run --environment 材料・down までのワンサイクル完結の旨・免責注記材料〔該当時〕） |
| 終了状態 | 対象に対する実行許可を照合して up 完了・healthy 確定。テスト実行（test-run-*）はしないで返却 |

## 停止条件の反例

- 起動前または撤収直前に削除許可の撤回、別作業の資源の混在、所有不明を検出したら、該当操作を保留し理由を引き継ぐ。
- 失敗後や撤収後の一覧取得に失敗した場合は `unknown`、一部だけが稼働している場合は `degraded`。対象が残る場合は `down` と記録せず、残存・失敗理由を記録する。

## 関連ケース

- case-05 / case-06: up 失敗・health 未達の縮退（本ケースは成功系）
- case-02: unit のみで up 自体が不要となる対
- case-09: ワンサイクルの完結側（down）の手順
