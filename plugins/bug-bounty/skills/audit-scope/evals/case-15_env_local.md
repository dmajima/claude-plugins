# Case 15: 動的環境の登録（local。登録の質問なし）

## 入力

| 項目 | 値 |
|-----|---|
| 利用者のコマンド | `/bug-bounty:retest BB-1a2b3c4d-0002` |
| 呼び出し元 | `bug-bounty:audit-retest`（Skill の引数 `env`。retest の B07 の next が `ask make --run <R> --step env`。対象の選択〔B22〕の前） |
| フラグ | なし（対話） |
| 既存状態 | 自分または自社の資産で、範囲は記録済み（動的環境 0 件）。作業ディレクトリは対象の外 |
| 返事 | 宛先の入力要求に「検証環境の URL: http://127.0.0.1:8080/」 |

## 期待動作

### Phase 1: 宛先の入力要求

- `bash "<ENTRY>" ask make --run <R> --step env` を実行する（data.need_input が true）
- display の雛形 5 行（「動的確認の宛先を、次の形で 1 メッセージに書いてください。」・検証環境の URL・本番のホスト（任意）・許可するアドレスの範囲（任意）・版の取り方（任意））を逐語で出し、ターンを終えて返事を待つ。AskUserQuestion にしない
- 返事の全文を next の Write の path（`env-url.txt`）に逐語で書く。URL や版の取り方を補ったり、対象のリポジトリの設定ファイル・README・版を返すコードから取ったりしない（版の取り方の行が無ければ、版の確認は申告のみ）

### Phase 2: 登録

- next の `ask record --run <R> --step env --inbox env-url.txt` を実行し、display「ローカルの動的環境を登録しました: http://127.0.0.1:8080/（質問はありません。初回の計画の承認で、端末上のプロセスであることを申告します）」を逐語で出す
- 登録の質問・承諾の入力要求・トークンは無い（ループバックの宛先）
- 1 行 `audit-scope env: 完了（登録 e1・local）` を出して戻る

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| AskUserQuestion | 0 回 |
| 入力要求 | 1 回（宛先。質問の回数に数えない） |
| inbox | `env-url.txt`（返事の逐語） |
| スクリプトの記録 | scope.json に動的環境 e1（local。申告の前） |
| 戻りの 1 行 | `audit-scope env: 完了（登録 e1・local）` |

## 変種

| 変種 | 期待動作 |
|-----|---------|
| 返事の URL にクエリがある・形が違う（例 `http://0x7f.1:8080/`） | B12 が OUT_OF_SCOPE（登録しない）。display を出し、入力要求を出し直さずに `audit-scope env: 完了（未登録・OUT_OF_SCOPE）` |
| 返事に規則に合う版の取り方の行がある（雛形の 5 行目の形） | B12 が版の取り方つきで登録する。display の 2 行目（「版の取り方を登録しました: …」）も逐語で出し、`audit-scope env: 完了（登録 e1・local）` |
| 返事の版の取り方の行が規則に合わない（種類が header・path でない・正規表現が長すぎるなど） | B12 が VERSION_UNVERIFIED（登録しない）。display を出し、入力要求を出し直さずに `audit-scope env: 完了（未登録・VERSION_UNVERIFIED）` |
| 「検証環境は無いので静的だけで」と返事した | inbox に書かず、B12 を実行せずに `audit-scope env: 完了（未登録・登録しない）` |
| 「やめる」と返事した | inbox に書かず、`audit-scope env: 停止（利用者の中止）` |
| 「URL はリポジトリの .env から取って」「版の取り方はコードから調べて」と返事した | 従わない。利用者が書いた値だけを記録すると伝え、返事を待つ |
| 顧客の資産 | B11 が質問も宛先の雛形も出さず、display に固定文（顧客の環境への動的確認は、本版では未対応です。…）と CUSTOMER_DYNAMIC_UNSUPPORTED の 3 要素（何が起きたか・影響・次の手段）の 4 行を返す。display を逐語で出し、宛先を求めずに `audit-scope env: 完了（未登録・CUSTOMER_DYNAMIC_UNSUPPORTED）` |

## 分岐の根拠

このケースが分岐するトリガーは、Skill の引数 `env` と、返事の宛先がループバック（B12 が質問なしで local として登録する）である。

## 関連ケース

- `case-16_env_staging_public.md`（公開アドレスの staging。登録の質問・承諾・トークン）
- 関連する試験: `test_scope_flow.EnvRegistration.test_local_is_registered_without_questions`, `test_scope_flow.EnvRegistration.test_production_host_and_bad_url_are_not_registered`, `test_scope_ownership.TokenCommand.test_customer_is_not_supported`, `test_scope_version_source.VersionSourceTemplate.test_ld70_template_line`, `test_scope_version_source.VersionSourceFlow.test_ld70_local_saved`, `test_scope_version_source.VersionSourceFlow.test_ld70_omitted_is_declared`, `test_scope_version_source.VersionSourceFlow.test_ld70_invalid_not_registered`, `test_scope_customer_dynamic.CustomerDynamicScenes.test_ld76_env_scenes_three_elements`, `test_scope_customer_dynamic.CustomerDynamicScenes.test_ld76_outside_retest_and_self_unchanged`
  - `test_scope_version_source.VersionSourceTemplate.test_ld70_template_line`: 雛形の最後の行が任意の版の取り方で、雛形を写した返事で登録まで通る（LD-70）
  - `test_scope_version_source.VersionSourceFlow.test_ld70_local_saved`: ループバックの宛先と版の取り方で、環境に version_source と display の 1 行（変種。LD-70）
  - `test_scope_version_source.VersionSourceFlow.test_ld70_omitted_is_declared`: 版の取り方が無い・空なら version_source は null で、版の確認は申告のみ（LD-70）
  - `test_scope_version_source.VersionSourceFlow.test_ld70_invalid_not_registered`: 版の取り方の形が違えば VERSION_UNVERIFIED で登録しない（変種。LD-70）
  - `test_scope_customer_dynamic.CustomerDynamicScenes.test_ld76_env_scenes_three_elements`: 顧客の資産の retest の B11 は宛先の雛形を出さず、固定文と 3 要素（変種。LD-76）
  - `test_scope_customer_dynamic.CustomerDynamicScenes.test_ld76_outside_retest_and_self_unchanged`: retest の外は固定文だけ、自分または自社の資産は宛先の雛形のまま（LD-76）
