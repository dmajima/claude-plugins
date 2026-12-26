# 調査結果の再検証と継続の評価ケース

[スキルの手順](../SKILL.md)の分岐ごとに、期待する振る舞いをまとめている。題材はすべて架空のもの。

## ケース一覧

| ケース | 内容 | 分岐の根拠 |
|---|---|---|
| [case-01](case-01_unchanged.md) | 根拠が変わっていない | 照合の結果が「nothing changed」 |
| [case-02](case-02_changed_evidence.md) | 根拠の一部が変わった | `changed` か `missing` の根拠に頼る主張がある |
| [case-03](case-03_several_candidates.md) | 候補が複数ある | 作業 ID がなく、題名から 1 つに決まらない |
| [case-04](case-04_resume_same_task.md) | 同じ問いの続き | 作業 ID が指定され、同じ問いが残っている |
| [case-05](case-05_report_without_ledger.md) | 台帳のない報告書の検証 | 台帳ではなく、文書が渡された |
| [case-06](case-06_edited_ledger.md) | 台帳が手で直されている | 台帳の内容と封印の値が合わない |
| [case-07](case-07_no_ledger_found.md) | 過去の調査が見つからない | 指定された調査の台帳が存在しない |
| [case-08](case-08_new_override.md) | 根拠は同じだが上書きが増えた | 引用した箇所は同じで、検索の結果だけが増えた |
| [case-09](case-09_several_candidates_non_interactive.md) | 候補が複数で、質問できない | `--non-interactive` で、対象が 1 つに決まらない |
| [case-10](case-10_non_interactive_affected.md) | 影響があったが、質問できない | `--non-interactive` で、根拠が変わっていた |
| [case-11](case-11_missing_and_ambiguous.md) | 根拠がなくなった、または 1 つに決まらない | `missing` か `ambiguous` の根拠がある |
| [case-12](case-12_by_hand.md) | 今と照合できない根拠 | 根拠が、機械で照合できない種類だけである |
| [case-13](case-13_no_node.md) | Node.js がない | 照合のスクリプトを動かせない |
| [case-14](case-14_finished_and_continue.md) | 回答済みの調査の続き | 続きを頼まれたが、問いに残りがない |
| [case-15](case-15_continued_elsewhere.md) | 続きの調査がある | 指定された台帳に、続きがある |
| [case-16](case-16_no_search_recorded.md) | 検索の記録がない値の結論 | 値の結論なのに、上書きを見つける検索が記録されていない |
| [case-17](case-17_extra_question.md) | 前の調査に問いを足す | 回答済みの調査に、新しい問いが足された |
| [case-18](case-18_same_words_elsewhere.md) | 同じ文が、別の条件の下に移った | 引用した文は同じだが、置かれた場所の意味が変わった |
| [case-19](case-19_neighbour_changed.md) | 引用した関数の、別の行が変わった | 引用した行は同じだが、同じ関数の別の行が変わった |
| [case-20](case-20_changed_elsewhere.md) | 同じファイルの離れた所が変わった | 引用した関数の外だけが変わった |
| [case-21](case-21_moved_file.md) | 根拠のファイルが移動した | 根拠のファイルの名前か置き場所が変わった |
| [case-22](case-22_copied_repository.md) | サーバーのリポジトリを調べた記録 | 調べた対象が、サーバーのリポジトリの複製である |
| [case-23](case-23_record_from_elsewhere.md) | クラウドで作った記録を受け取った | 台帳が、ほかの端末かクラウドで作られた |
| [case-24](case-24_searched_folder_is_gone.md) | 検索した範囲のフォルダがなくなった | 検索の範囲に当たるファイルが、1 つもない |
| [case-25](case-25_recorded_by_an_older_version.md) | 前の版のプラグインの記録 | 記録した版では、引用のまわりを残していない |
| [case-26](case-26_no_ledger_found_non_interactive.md) | 過去の調査が見つからず、質問できない | `--non-interactive` で、指定された調査の台帳がない |
| [case-27](case-27_edited_ledger_non_interactive.md) | 台帳が手で直されていて、質問できない | `--non-interactive` で、台帳が開けない |
| [case-28](case-28_follow_up_quick.md) | 前の調査についての軽い問い | 回答済みの調査に足された問いが、読めば分かる |
| [case-29](case-29_report_about_a_remote_repository.md) | 手元にないリポジトリについての報告を確かめる | 検証する文書の対象が、サーバーにしかない |
| [case-30](case-30_continue_a_copied_investigation.md) | 複製した調査の、変わった分を調べ直す | 調べ直す対象が、サーバーから複製したものである |
| [case-31](case-31_affected_when_continued.md) | 続きを始めたら、済んだ分も変わっていた | 残りのある調査で、済んだ主張の根拠も変わっていた |
| [case-32](case-32_line_next_to_it_changed.md) | 引用の隣の行だけが変わった | 引用した行と同じ関数は変わらず、隣の行だけが変わった |
| [case-33](case-33_file_not_searched.md) | 検索が読まないファイルが増えた | 検索が読まないファイルが増えた |
| [case-34](case-34_searched_files_changed_elsewhere.md) | 検索の行は同じで、ファイルのほかの所が変わった | 検索の結果は同じで、同じファイルの離れた所が変わった |
| [case-35](case-35_hidden_value_changed.md) | 伏せた値が変わった | 台帳に載せない値だけが変わった |
| [case-36](case-36_remarks_only.md) | コメントか空白だけが変わったように見える | 引用したファイルの、コメントか空白か見た目だけが変わったように見える |
| [case-37](case-37_hidden_value_not_comparable.md) | 伏せた値が変わったかを、比べられない | 伏せた値を含むファイルで、台帳をほかの端末から受け取った |
| [case-38](case-38_folder_has_uncommitted_changes.md) | 渡されたフォルダに、コミットされていない変更がある | 複製したフォルダのファイルが、コミットされずに変わっている |
| [case-39](case-39_secret_file_added.md) | 秘密を含みうるファイルが増えた | 前の調査のあとに、秘密を含みうるファイルが増えた |
| [case-40](case-40_repository_not_here.md) | 名前を付けたリポジトリが手元にない | 根拠のあるリポジトリが、記録した場所にない |
| [case-41](case-41_no_earlier_version.md) | 記録したときの版が残っていない | 変わったファイルの、記録したときの内容がコミットにない |
| [case-42](case-42_nobody_to_ask.md) | 質問できないのに、聞かないと決まらない所がある | `--non-interactive` で、利用者に聞くことでしか決まらない変化がある |
| [case-43](case-43_environment_file_found.md) | 環境変数のファイルに、探した語が増えた | `.env` に、探した語の行が増えた |
| [case-44](case-44_commit_not_in_history.md) | 引用したコミットが、今のブランチにない | 引用したコミットが、今のブランチの履歴にない |
| [case-45](case-45_codex_app_copy.md) | Codex のアプリで、複製を取り直す | 複製の取り直しに、通信の許可が要る |
| [case-46](case-46_cloud_recheck.md) | クラウドで照合する | 作業フォルダのない、使い捨ての環境で照合する |
| [case-47](case-47_unchanged_non_interactive.md) | 変わっていない。質問もできない | `--non-interactive` で、根拠が変わっていない |
| [case-48](case-48_document_non_interactive.md) | 台帳のない文書を、質問せずに検証する | `--non-interactive` で、台帳のない文書の検証を頼まれた |
| [case-49](case-49_foreign_address_non_interactive.md) | 渡された台帳のアドレスに、断りなくつながない | `--non-interactive` で、つなぐ先を利用者に確かめられない |
| [case-50](case-50_too_many_lines_now.md) | 検索に当たる行が多くなりすぎた | 前の検索をやり直せない |
| [case-51](case-51_pinned_version_asked.md) | 版を固定した調査を、その版について聞かれた | 引用が版に固定されていて、結論もその版について述べている |
| [case-52](case-52_pinned_version_asked_about_today.md) | 版を固定した調査を、今の版について聞かれた | 引用が版に固定されていて、今の版について聞かれている |
| [case-53](case-53_draft_after_a_change.md) | 根拠が変わったあとに、お客様への回答を頼まれた | 答えが頼る引用が変わったあとで、対外回答の下書きを頼まれた |

## 確かめ方

各ケースの「起動フレーズ」を入力し、期待動作と期待出力を人が照らし合わせる。終了状態の「成功」は、頼まれたことに答えたか、聞き返して返事を待っている状態、「停止」は、足りないものがあって答えを出さずに終えた状態を指す。照合の動きは[受付のスキルの実演](../../orchestrator-investigation/evals/demo.sh)でも見られる。
