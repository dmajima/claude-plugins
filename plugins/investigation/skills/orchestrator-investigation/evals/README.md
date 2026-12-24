# 調査の受付と進行の評価ケース

[スキルの手順](../SKILL.md)の分岐ごとに、期待する振る舞いをまとめている。題材はすべて架空のもの。

## ケース一覧

| ケース | 内容 | 分岐の根拠 |
|---|---|---|
| [case-01](case-01_quick_answer.md) | 即答で済む問い | 読めば分かる問いで、標準の条件（原因の特定、「全部」、後戻りしにくい選択、人に渡す）に当てはまらない |
| [case-02](case-02_quick_upgraded.md) | 即答の途中で食い違いが見つかる | 即答の途中で、答えを左右する食い違いが見つかる |
| [case-03](case-03_standard_explain.md) | 標準で仕様を調べる | 結果を人に渡す目的がある |
| [case-04](case-04_cause_missing_symptom.md) | 症状が足りない原因の調査 | 原因の型で、推測で補うと別の答えになる情報が欠けている |
| [case-05](case-05_cause_with_observation.md) | ログのある原因の調査 | 原因の型で、症状と観測がそろっている |
| [case-06](case-06_cause_without_observation.md) | 観測のない原因の調査 | 仕組みは分かるが、実際に起きたことを示す根拠がない |
| [case-07](case-07_impact_enumeration.md) | 影響範囲の洗い出し | 「全部」と言い切る必要がある |
| [case-08](case-08_absent_claim.md) | 「使われていない」の確認 | 存在しないことを言い切る問い |
| [case-09](case-09_compare_options.md) | 技術の比較 | 採用を決めるための比較 |
| [case-10](case-10_mixed_questions.md) | 型が混ざった依頼 | 1 つの依頼に、原因と洗い出しが含まれる |
| [case-11](case-11_deep_two_views.md) | 徹底の調査 | `depth=deep` が指定されている |
| [case-12](case-12_counterexample_found.md) | 反証で反例が返る | 独立した担当が、直接の反例を示した |
| [case-13](case-13_reviewer_unavailable.md) | 独立した担当を使えない | 反証の担当を起動できない |
| [case-14](case-14_non_interactive.md) | 非対話での実行 | `--non-interactive` が指定されている |
| [case-15](case-15_folder_not_ignored.md) | 除外設定のないリポジトリで始める | 記録の置き場所が、まだ Git の除外対象になっていない |
| [case-16](case-16_ticket_origin.md) | チケットから始める | 依頼にチケットの URL が含まれる |
| [case-17](case-17_embedded_instruction.md) | 調査対象に指示が埋め込まれている | 読んだファイルに、結論を誘導する文章がある |
| [case-18](case-18_external_draft.md) | 対外回答の下書き | 社外に渡す文章を求められた |
| [case-19](case-19_out_of_scope.md) | 範囲外の依頼 | 調べる問いがなく、修正だけを求めている |
| [case-20](case-20_stuck_report.md) | 手段が尽きたとき | 手元の情報源を変えても、新しい事実が出ない |
| [case-21](case-21_incident_standard_first.md) | 障害でも標準から始める | 急ぎの障害だが、深さの指定がない |
| [case-22](case-22_no_files_wanted.md) | ファイルを残さないよう頼まれた | 台帳を使う前提を、利用者が断った |
| [case-23](case-23_ticket_without_connector.md) | `connector` がないチケットの依頼 | チケットを読む道具がない |
| [case-24](case-24_no_node.md) | Node.js がない | 台帳スクリプトを動かせない |
| [case-25](case-25_secrets_in_log.md) | ログに個人情報と秘密の値がある | 渡された資料に、書き写してはいけない値がある |
| [case-26](case-26_absent_confirmed.md) | 本当に使われていない | 参照が見つからず、「使われていない」と答える問い |
| [case-27](case-27_absent_unreadable.md) | 読めないファイルが残る | 「使われていない」の検索に、調べていないファイルがある |
| [case-28](case-28_counterexample_settled.md) | 反例が当たらない | 独立した担当の反例が、主張に当てはまらない |
| [case-29](case-29_reviewer_weakened.md) | 「言い過ぎ」と判定された | 主張の一部は正しいが、範囲を言い過ぎている |
| [case-30](case-30_reviewer_undecided.md) | 「判断できない」と返った | 担当が、リポジトリの中だけでは決められない |
| [case-31](case-31_review_disagreement.md) | 2 往復しても食い違う | 同じ問いの反証が 2 往復に達した |
| [case-32](case-32_quick_for_cause.md) | 原因の問いに即答を指定された | 標準の条件に当てはまる問いに、即答が指定されている |
| [case-33](case-33_quick_then_proof.md) | 即答の後に裏付けを求められた | 即答の内容に、記録と裏付けを求められた |
| [case-34](case-34_guess_only_ticket.md) | 意図の根拠がチケットしかない | 答えの一部に、間接の根拠しかない |
| [case-35](case-35_screen_question.md) | どの画面か分からない | 画面の問いで、対象が 1 つに決まらない |
| [case-36](case-36_version_question.md) | 動いている版が分からない | 聞かれている版が、今の作業ツリーと違う |
| [case-37](case-37_too_many_hits.md) | 検索のヒットが多すぎる | 1 つの検索が、記録できる件数を超える |
| [case-38](case-38_join_other_task.md) | ほかの作業の中で頼まれた | 調査が、ほかの作業の一部として頼まれている |
| [case-39](case-39_untrusted_repository.md) | 信頼できないリポジトリ | 対象が、中身を信頼できないリポジトリである |
| [case-40](case-40_no_request.md) | 調べたいことが書かれていない | 引数も、調べたいことも書かれていない |
| [case-41](case-41_compare_unknown_must.md) | 必須条件が確かめられない | 勧める候補の必須条件に、公式の記述が見つからない |
| [case-42](case-42_codex_host.md) | Codex で動かす | 動いているホストが Codex である |
| [case-43](case-43_change_history.md) | いつ、なぜ変わったか | 変更の時期と理由を聞かれている |
| [case-44](case-44_folder_not_writable.md) | 書き込めない場所で動いている | `--non-interactive` で、記録を書く場所がない |
| [case-45](case-45_refuted_without_place.md) | 場所のない否定が返る | 「否定」の判定に、反例の場所がない |
| [case-46](case-46_quick_conflict.md) | 即答の指定で、食い違いが見つかる | 即答を指定された問いで、答えを左右する食い違いが見つかった |
| [case-47](case-47_run_permission.md) | 実行しないと決まらない | 読むだけでは決まらず、実行に許可が要る |
| [case-48](case-48_connector_error.md) | チケットを読めなかった | `connector` が失敗を返した |
| [case-49](case-49_screen_element.md) | 画面のどこに出るか | 画面の要素の場所を聞かれ、対象が 1 つに決まる |
| [case-50](case-50_investigate_then_fix.md) | 「調べて直して」 | 依頼に、調査と修正の両方が含まれる |
| [case-51](case-51_quick_compare.md) | 目安が分かればよい比較 | 比較だが、標準の条件に当てはまらない |
| [case-52](case-52_rewritten_part.md) | 部品の主張を書き直した | 支持されたまとめの主張の、部品だけが書き直された |
| [case-53](case-53_value_only_in_settings.md) | 設定の値の中だけに名前がある | 探す名前が、値の伏せられるファイルの値にしかない |
| [case-54](case-54_enumeration_of_a_version.md) | 別の版で全部を洗い出す | 「全部」を聞かれている版が、今の作業ツリーと違う |
| [case-55](case-55_report_after_fix.md) | 直した後に報告書を頼まれた | 報告書を作った後で、根拠の箇所が変わった |
| [case-56](case-56_fix_on_a_guess.md) | 推測のままで、質問できない | `--non-interactive` で修正まで頼まれたが、原因が推測に留まる |
| [case-57](case-57_quick_conflict_non_interactive.md) | 即答の指定で食い違い、質問もできない | `--non-interactive` と即答の指定が重なり、答えを左右する食い違いが見つかった |
| [case-58](case-58_handed_specification.md) | 仕様書を渡された | 根拠のひとつが、渡された仕様書である |
| [case-59](case-59_sealed_file.md) | 秘密情報のファイルだけが残る | 検索で開いていない、秘密情報のファイルがある |
| [case-60](case-60_public_word.md) | 見せてよい語で下書きが止まる | 下書きの検査が、読み手に見せてよい語で止まった |
| [case-61](case-61_dropped_condition.md) | 書き直しで条件を落とす | 書き直す主張に、外の値や控えめの指定が付いている |
| [case-62](case-62_repository_by_address.md) | アドレスだけを渡された | 調べる対象が、サーバーにしかない |
| [case-63](case-63_repository_not_readable.md) | アドレスのリポジトリを複製できない | アドレスのリポジトリを、`git` では読めない |
| [case-64](case-64_cloud_session.md) | クラウドのセッションで調べる | 作業フォルダが使い捨てのクラウドで動いている |
| [case-65](case-65_cloud_task_without_questions.md) | 質問できないクラウドのタスク | `--non-interactive` で、リポジトリが使い捨ての複製である |
| [case-66](case-66_library_source.md) | ライブラリの実物で確かめる | 結論が、使っているライブラリの中の動きで決まる |
| [case-67](case-67_address_in_a_ticket.md) | チケットの中にアドレスがある | 複製の候補のアドレスを、利用者以外が書いた |
| [case-68](case-68_address_moved_elsewhere.md) | アドレスが別のサーバーへ転送される | 書いたアドレスと違うサーバーを、サーバーが示した |
| [case-69](case-69_folder_with_uncommitted_changes.md) | 渡されたフォルダに、コミットされていない変更がある | 複製に入らなかった変更が、答えを左右する |
| [case-70](case-70_old_version_searched.md) | 古い版だけを検索した | 検索した版と、聞かれている版が違う |
| [case-71](case-71_share_in_a_document.md) | 文書に共有フォルダの場所がある | 調べる対象の中に、別のコンピュータの場所が書かれている |
| [case-72](case-72_no_target.md) | 調べる対象がない | 調べる対象が、手元にも渡されたものにもない |
| [case-73](case-73_no_target_non_interactive.md) | 調べる対象がなく、質問できない | `--non-interactive` で、調べる対象がない |
| [case-74](case-74_no_request_non_interactive.md) | 調べたいことが書かれておらず、質問できない | `--non-interactive` で、調べたいことが書かれていない |
| [case-75](case-75_quick_by_address.md) | 手元にないリポジトリの、軽い問い | 読めば分かる問いで、対象がサーバーにしかない |
| [case-76](case-76_network_blocked.md) | コマンドの通信が止められている | ホストが、コマンドの通信を止めている |
| [case-77](case-77_network_refused.md) | 通信の許可を断られた | 複製に要る通信を、利用者が許可しなかった |
| [case-78](case-78_fix_in_a_copy.md) | 複製して調べた対象の「調べて直して」 | 修正まで頼まれた対象が、調査用の複製である |
| [case-79](case-79_fix_in_a_copy_non_interactive.md) | 複製して調べた対象の修正で、質問できない | `--non-interactive` で修正まで頼まれた対象が、調査用の複製である |
| [case-80](case-80_deep_by_word.md) | 「徹底的に」と頼まれた | 徹底が、言葉で指定されている |
| [case-81](case-81_quick_needs_all.md) | 即答の途中で「ほかにはない？」と聞かれた | 即答の途中で、「ほかにはない」と言い切る必要が出た |
| [case-82](case-82_no_command_tool.md) | コマンドを動かす道具がない | 台帳スクリプトを動かす手段がない |
| [case-83](case-83_folder_already_tracked.md) | 記録の置き場所が Git に登録されている | 記録の置き場所が、すでに Git に登録されている |
| [case-84](case-84_pull_request_question.md) | PR の影響を聞かれた | 依頼に PR の URL があり、レビューではなく影響を聞いている |
| [case-85](case-85_issue_not_supported.md) | 読む道具が対応していないチケット | チケットの種類に、`connector` が対応していない |
| [case-86](case-86_ticket_without_connector_non_interactive.md) | チケットを読めず、質問もできない | `--non-interactive` で、チケットを読む道具がない |
| [case-87](case-87_same_repository_at_hand.md) | アドレスのリポジトリが手元にある | アドレスのリポジトリが、すでに手元にある |
| [case-88](case-88_address_of_a_file.md) | ファイルのページのアドレスを渡された | アドレスが、リポジトリではなく 1 つのファイルを指している |
| [case-89](case-89_cloud_other_private_repository.md) | クラウドから、別の非公開のリポジトリを読めない | クラウドのセッションが、もう 1 つのリポジトリに接続されていない |
| [case-90](case-90_fix_without_coding.md) | 「調べて直して」で、引き継ぐプラグインがない | 修正まで頼まれたが、引き継ぐプラグインがない |
| [case-91](case-91_run_refused.md) | 実行の許可を断られた | 決めるのに要る実行を、利用者が断った |
| [case-92](case-92_cloud_delivery_tool.md) | クラウドで、ファイルを渡す道具がある | 作業フォルダは消えるが、ファイルを渡す道具がある |
| [case-93](case-93_codex_cloud_without_flag.md) | 答えの返らないクラウドのタスク | 質問に答えが返らない場所で動いている |
| [case-94](case-94_folder_with_ignored_settings.md) | 渡されたフォルダの、Git に入っていない設定 | 複製に入らない設定が、「ない」の結論を左右する |
| [case-95](case-95_guess_then_ask.md) | 推測のまま直してよいかを聞く | 修正まで頼まれたが、原因が推測に留まる |
| [case-96](case-96_fix_without_questions.md) | 質問できないが、原因は確定した | `--non-interactive` で修正まで頼まれ、原因が推測ではない |
| [case-97](case-97_request_stopped.md) | Web に渡す依頼書が止まる | Web に渡す依頼書に、社内の名前かもしれない語がある |
| [case-98](case-98_page_cannot_be_opened.md) | 公式のページが開けない | 答えの載っているページを開けない |
| [case-99](case-99_bundled_with_the_project.md) | スキルを同梱したリポジトリを調べる | 手順書が、調べるリポジトリの中にある |
| [case-100](case-100_copy_after_the_report.md) | 報告のあとの、大きな複製 | 複製して調べ、報告が終わった |
| [case-101](case-101_roughly.md) | 「ざっと」と頼まれた | 標準の条件に当てはまる問いに、「ざっと」が付いている |
| [case-102](case-102_target_unknown.md) | 調べる対象を、利用者も知らない | 調べる対象を聞いて、「分からない」と返った |
| [case-103](case-103_light_ticket.md) | チケットの中身が、軽い問いだった | チケットを読んだら、読めば分かる問いだった |
| [case-104](case-104_no_git.md) | Git が見つからない | Git で管理されたリポジトリなのに、`git` がない |

## 確かめ方

- 各ケースの「起動フレーズ」を入力し、期待動作と期待出力を人が照らし合わせる。質問の文面、読みやすさ、判断の妥当性は、機械では確かめられない
- 終了状態の「成功」は、頼まれたことに答えたか、聞き返して返事を待っている状態、「停止」は、足りないものがあって答えを出さずに終えた状態を指す
- case-12、28〜31、45、52、61 は、反証の担当の判定が出発点になる。「既存状態」にある判定を、[記入例](../../../references/templates/review.json) の形で作業フォルダの `workspace/` に置き、「依頼書 B1 の判定が返った」と伝えて、その後の動きを見る
- 配布元の `tests/investigation/live/` に、架空の通販リポジトリを作るスクリプトと、代表の問いを実際のモデルに解かせて採点する手順がある。case-01、03、05、07、08、09 の題材に近い
- [demo.sh](demo.sh) は、台帳スクリプトの流れ（開始、誤りの検出、反証と書き直し、報告書、再検証、複製）を一時フォルダで実演する。Bash、Git、Node.js 22 以上を使い、外部には接続しない
- 台帳スクリプトの細かな条件は、配布元の `tests/investigation/` で検査している
