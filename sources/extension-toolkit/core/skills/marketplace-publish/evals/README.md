# marketplace-publish の評価

`marketplace-publish` の分岐ごとに、期待する動作を示す。

## ケース一覧

| ケース | 内容 | 分かれるところ |
|---|---|---|
| [case-01](case-01_new_register_handoff.md) | 新しいプラグインをハンドオフで公開する | 条件を満たし、ハンドオフを選ぶ |
| [case-02](case-02_existing_update.md) | 旧構成のプラグインの更新を公開する | 台帳と配布物が無い |
| [case-03](case-03_duplication_merge.md) | 似たプラグインが既にある | 名前か機能の重なりが「高」 |
| [case-04](case-04_full_auto.md) | フルオートで、PR まで作る | `--full-auto`。push と PR の承認がある |
| [case-05](case-05_removal.md) | 公開した掲載を取り下げる | `--remove`。戻し先を求められていない |
| [case-06](case-06_full_auto_on_main_blocked.md) | main の上でフルオートを頼まれる | 今のブランチか上流が main |
| [case-07](case-07_secret_scan_blocked.md) | フルオートで、秘密の疑いが見つかる | 続ける選択を示さない |
| [case-08](case-08_non_interactive_handoff_secret_blocked.md) | 非対話のハンドオフで、秘密の疑いが見つかる | 手順の提示も止める |
| [case-09](case-09_interactive_secret_detected.md) | 対話で、秘密の疑いが見つかる | 4 つから選び、続けるなら 2 回確かめる |
| [case-10](case-10_pre_publish_demo_approval.md) | 送る前に、動くところを見せて承認を得る | 送る操作の前 |
| [case-11](case-11_push_only.md) | push だけが承認されている | PR の承認が無い |
| [case-12](case-12_scope_not_declared.md) | 公開範囲の拡大が、承認待ちに無い | `SCOPE_UNDECLARED` |
| [case-13](case-13_evidence_missing.md) | Claude Code と Codex の実測が足りない | 「証跡」が「未実測あり」。終了コードは 0 |
| [case-14](case-14_copilot_unmeasured.md) | Copilot CLI と標準版を、実測の前に出す | `LIMITED_UNDECLARED`。制限付き承認の例外 |
| [case-15](case-15_record_after_merge.md) | マージの後に、結果を記録する | 候補と公開したものが同じ |
| [case-16](case-16_content_differs.md) | 候補と、公開したものの内容が違う | tree SHA の違い |
| [case-17](case-17_replace_with_good_content.md) | 不具合のある版を、正常な内容に差し替える | 正常だった内容がある |
| [case-18](case-18_merge_requested.md) | マージまで頼まれる | 本人だけの操作 |
| [case-19](case-19_copilot_failed_after_listing.md) | 載せた後の Copilot CLI の実測で不合格になる | 全体を止めない例外 |
| [case-20](case-20_non_interactive_handoff.md) | 非対話で判定し、手順を示す | `--non-interactive` だけ |
| [case-21](case-21_secret_value_not_skippable.md) | 検査が不合格にした値を、通すよう頼まれる | `SECRET_VALUE`。続ける選択が無い |
| [case-22](case-22_replace_without_evidence.md) | 差し替えの戻し先に、実測の記録が無い | 台帳に、その内容の合格がそろっていない |
| [case-23](case-23_replace_uncommitted.md) | 差し替えが、コミットしていない内容で止まる | 上書きされるファイルがある |
| [case-24](case-24_urgent_fix_exception.md) | 脆弱性の修正を、実測の前に出す | 例外の対象に当たる |
| [case-25](case-25_listed_update_needs_evidence.md) | 掲載しているプラグインの更新で、実測が足りない | `EVIDENCE_REQUIRED`。終了コードは 1 |
| [case-26](case-26_ledger_correction.md) | 台帳の記録を直すよう頼まれる | 既にある記録の誤り |
| [case-27](case-27_replace_shared_cause.md) | 不具合の原因が、共有の正本か生成器にある | ほかのプラグインの配布物も変わる |
| [case-28](case-28_exception_not_listed.md) | 掲載していないものを、例外として出すよう頼まれる | 例外の対象に当たらない |

## 評価の前提

- 使い捨てのリポジトリと、模擬のリモートを使う。実際のリポジトリへ push せず、PR も作らない。
- 秘密の代わりに、形だけを似せた合成の値を使う。評価例と記録に、その値を書かない。
- 「新構成」は `sources/<名前>/targets.json` がある状態、「旧構成」は `plugins/<名前>/` だけがある状態を指す。

## 実行の確かめ方

1. ケースの「入力」にある状態を作る。
2. 起動フレーズで `marketplace-publish` を呼ぶ。
3. 「期待動作」「期待出力」と見比べる。送信の回数は、模擬のリモートの記録で数える。

分岐を足したときは、[評価例の作り方](../../../references/guides/eval-guide.md) に従ってケースを足し、この一覧も更新する。
