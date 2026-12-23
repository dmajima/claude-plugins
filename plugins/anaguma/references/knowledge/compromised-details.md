# 既知の侵害版の詳細（compromised-details）

関連のファイル: [compromised.md](compromised.md)

正本は `compromised.json`。どの項目も、持ち主の判定（2026-12-22）で「使う」となった項目で、照合に使う（matching.enabled が true）。確認した版は「2026-12-22 時点の勧告の内容」、確認日は 2026-12-22、層は月次（35 日）、次回確認の目安は 2027-01-26。

### CMP-05 ultralytics（PyPI）
- エコシステム: pypi／パッケージ: ultralytics／参照の種類: version／侵害版: 8.3.41・8.3.42・8.3.45・8.3.46／範囲: —／安全な版として挙がる版: —
- 識別子: PYSEC: PYSEC-2024-154／公表・勧告: 2024-12-11（PyPI の分析）／KEV: 調査資料に記載なし（未確認）／影響期間（UTC）: 2024-12 上旬
- 注記: 版の一覧は PyPI の分析による。OSV の範囲は 8.3.41〜8.3.46
- 概要: GitHub Actions のワークフローの侵害と、Trusted Publishing の導入前から残っていた可能性がある未失効の API トークンで悪性版が発行された（1 回目は既存のワークフロー経由、2 回目はそのトークンで発行。PyPI の分析）
- 判定: 使う（2026-12-22）／照合: 使う（PyPI の分析の 4 版で照合する。OSV の範囲の残りの版は依存の照会で確かめる）／状態: 照合済み／事案: SC-04
- 点検で取得する URL: https://api.osv.dev/v1/vulns/PYSEC-2024-154
- 一次の出典: PyPI Blog「Supply-chain attack analysis: Ultralytics」（2024-12-11。直接）https://blog.pypi.org/posts/2024-12-11-ultralytics-attack-analysis/／OSV の勧告（PYSEC-2024-154）（2024-12-10。API）https://api.osv.dev/v1/vulns/PYSEC-2024-154

### CMP-07 debug（npm）の悪性版
- エコシステム: npm／パッケージ: debug／参照の種類: version／侵害版: 4.4.2／範囲: —／安全な版として挙がる版: 4.4.3（保守者の勧告の patched）
- 識別子: CVE: CVE-2025-59144・GHSA: GHSA-4x49-vf9v-38px・MAL: MAL-2025-46974／公表・勧告: 2025-09-08／KEV: 未掲載（NVD の記録に KEV の欄なし。2026-12-22）／影響期間（UTC）: —
- 注記: 勧告（保守者・GHSA・OSV）の侵害の版は 4.4.2 だけ。修正は 4.4.3
- 概要: 発行アカウントの乗っ取りで悪性版が公開された（保守者の勧告）。ブラウザ内で暗号資産の送金先を書き換えるコードを含み、ブラウザ向けのバンドルに取り込んだ場合は再ビルドが必要と勧告された
- 判定: 使う（2026-12-22）／照合: 使う（package-lock.json・pnpm-lock.yaml の debug 4.4.2 と完全一致で照合する。ブラウザ向けのバンドルに取り込んだビルド済みの成果物は照合しない（人が確かめる））／状態: 照合済み／事案: SC-05
- 点検で取得する URL: https://api.osv.dev/v1/vulns/GHSA-4x49-vf9v-38px・https://api.osv.dev/v1/vulns/MAL-2025-46974・https://api.github.com/advisories/GHSA-4x49-vf9v-38px
- 一次の出典: OSV の勧告（GHSA-4x49-vf9v-38px）（2025-09-15。API）https://api.osv.dev/v1/vulns/GHSA-4x49-vf9v-38px／debug の保守者の issue #1005「(RESOLVED) Version 4.4.2 published to npm is compromised」（2025-09-08。直接）https://github.com/debug-js/debug/issues/1005

### CMP-09 axios（npm）の悪性版
- エコシステム: npm／パッケージ: axios／参照の種類: version／侵害版: 1.14.1・0.30.4／範囲: —／安全な版として挙がる版: 1.14.0・0.30.3
- 識別子: GHSA: GHSA-fw8c-xr5c-95f9・MAL: MAL-2026-2307／公表・勧告: 2026-03-31／KEV: 調査資料に記載なし（未確認）／影響期間（UTC）: 2026-03-31 00:21〜03:20
- 概要: 悪性の依存（名称は勧告に記載）を追加した版が公開された。その依存のインストール時のスクリプトが多段の取得を行った
- 判定: 使う（2026-12-22）／照合: 使う（影響期間にインストールした端末と CI を特定し、その実行に渡した秘密をすべて入れ替えるよう勧める（CISA））／状態: 照合済み／事案: SC-05
- 点検で取得する URL: https://api.osv.dev/v1/vulns/MAL-2026-2307・https://api.github.com/advisories/GHSA-fw8c-xr5c-95f9
- 一次の出典: CISA「Supply Chain Compromise Impacts Axios Node Package Manager」（2026-04-20。直接）https://www.cisa.gov/news-events/alerts/2026/04/20/supply-chain-compromise-impacts-axios-node-package-manager／Google Threat Intelligence Group の axios の事案の分析（題名は攻撃者の帰属を含むため省略。影響期間の時刻の出典）（2026-04-01（本文の日付）。直接）https://cloud.google.com/blog/topics/threat-intelligence/north-korea-threat-actor-targets-axios-npm-package／OSV の記録（MAL-2026-2307。別名 GHSA-fw8c-xr5c-95f9）（2026-03-31。API）https://api.osv.dev/v1/vulns/MAL-2026-2307

### CMP-19 litellm（PyPI）の悪性版
- エコシステム: pypi／パッケージ: litellm／参照の種類: version／侵害版: 1.82.7・1.82.8／範囲: —／安全な版として挙がる版: —
- 識別子: MAL: MAL-2026-2144・PYSEC: PYSEC-2026-2／公表・勧告: 2026-03-24（PYSEC-2026-2 の公開）／KEV: 調査資料に記載なし（未確認）／影響期間（UTC）: —
- 注記: OSV の MAL-2026-2144 は 2026-10-29 に amazon-inspector の出どころで 1.107.0 を加えた。BerriAI/litellm の issue #47826 の題も 1.107.0 の侵害と PyPI からの削除を書く（PyPI の 1.107.0 の記録は無い）。PYSEC-2026-2・PyPI の事後報告・NVD には無い。保守者の声明か PyPI の事案の報告で確かめるまで照合の版に入れない（人の確認待ち）
- 概要: 悪用された Trivy の依存を経由した API トークンの露出の後に、悪性版が公開された（PyPI の事後報告）
- 判定: 使う（2026-12-22）／照合: 使う（CI で litellm を使う場合は、影響期間に動いたジョブの秘密の入れ替えも勧める。依存の照会の結果に識別子（MAL-2026-2144 を含む）が出た版は、照合の版の外でも侵害版として扱う（osv_result の規則））／状態: 照合済み／事案: SC-07
- 点検で取得する URL: https://api.osv.dev/v1/vulns/PYSEC-2026-2・https://api.osv.dev/v1/vulns/MAL-2026-2144
- 一次の出典: PyPI Blog「Incident Report: LiteLLM/Telnyx supply-chain attacks, with guidance」（2026-04-02。直接）https://blog.pypi.org/posts/2026-04-02-incident-report-litellm-telnyx-supply-chain-attack/／OSV の勧告（PYSEC-2026-2）（2026-03-24。API）https://api.osv.dev/v1/vulns/PYSEC-2026-2／OSV の記録（MAL-2026-2144）（記録に記載。API）https://api.osv.dev/v1/vulns/MAL-2026-2144

### CMP-20 telnyx（PyPI）の悪性版
- エコシステム: pypi／パッケージ: telnyx／参照の種類: version／侵害版: 4.87.1・4.87.2／範囲: —／安全な版として挙がる版: 4.87.0（GHSA）
- 識別子: GHSA: GHSA-955r-262c-33jc・PYSEC: PYSEC-2026-3／公表・勧告: 2026-03-27（PYSEC-2026-3 の公開）・2026-03-30（GHSA の公開）／KEV: 調査資料に記載なし（未確認）／影響期間（UTC）: 2026-03-27 03:51〜10:13（GHSA の記載。4.87.2 は 04:07 公開）
- 概要: litellm と同じ経緯で悪性版が公開された（PyPI の事後報告）
- 判定: 使う（2026-12-22）／照合: 使う（—）／状態: 照合済み／事案: SC-07
- 点検で取得する URL: https://api.osv.dev/v1/vulns/PYSEC-2026-3・https://api.osv.dev/v1/vulns/GHSA-955r-262c-33jc・https://api.github.com/advisories/GHSA-955r-262c-33jc
- 一次の出典: PyPI Blog「Incident Report: LiteLLM/Telnyx supply-chain attacks, with guidance」（2026-04-02。直接）https://blog.pypi.org/posts/2026-04-02-incident-report-litellm-telnyx-supply-chain-attack/／OSV の勧告（PYSEC-2026-3）（2026-03-27。API）https://api.osv.dev/v1/vulns/PYSEC-2026-3／GitHub Advisory Database（GHSA-955r-262c-33jc）（2026-03-30。API）https://api.github.com/advisories/GHSA-955r-262c-33jc
