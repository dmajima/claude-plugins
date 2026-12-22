# Architecture Decision Records (maintenance/plugin-updater)

`maintenance` プラグインの `plugin-updater` スキル固有の設計判断記録（旧 `plugins-update` プラグインの ADR を継承し、ADR-PU-010 で統合決定）。プラグイン横断の規約は親マーケットプレイス側
（`extension-toolkit/references/architecture-decisions.md`）を参照。

実際の更新には [現在の手順](../SKILL.md) を使う。各記録には決定時点のホスト・スクリプト・コマンドを含む。現行の機能分担は [ADR-PU-010](adr-009-010.md) を参照する。

> ADR-PU-011〜014 の承認状況と改訂日は記録がないため、表では参照範囲を示す。
>
> **Status 管理規約**: 各 ADR の Status は冒頭表で `Accepted` / `Proposed` / `Superseded` の
> いずれかで管理する。`Superseded` は「Superseded by ADR-PU-XXX」のように後継 ADR を明示する。
> 既存 ADR を後継で置き換える場合、置き換え先 ADR の Context に「ADR-PU-XXX を superseded する」
> と明記する。Michael Nygard 形式（Context / Decision / Rationale / Trade-offs / Alternatives /
> Future Direction）を全 ADR で踏襲する。

| 番号 | タイトル | 状態 | 最終 CLI 仕様確認日 | 最終 Future Direction 改訂日 |
|------|---------|------|------------------|----------------------------|
| [ADR-PU-001](adr-001-002.md) | 単一プラグイン化（vs marketplace-toolkit への統合 / vs スキル化） | **Superseded by ADR-PU-010** | N/A | 2026-05-01 (v1.0.0) |
| [ADR-PU-002](adr-001-002.md) | 公式 CLI 委譲（vs 低レベル git 操作 / vs 内部実装）— **Trigger ADR** | Accepted | 2026-05-01 (v1.0.0) | 2026-05-01 (v1.0.0) |
| [ADR-PU-003](adr-003-004.md) | Phase A-0〜G 固定順序 | Accepted | 2026-06-05 | 2026-06-05 |
| [ADR-PU-004](adr-003-004.md) | 横断ルール SSOT 配置（cross-cutting-rules.md への分離） | Accepted | N/A | 2026-05-01 (v1.0.0) |
| [ADR-PU-005](adr-005-006.md) | exit code 一次判定 + Unknown 区分 | Accepted | 2026-05-01 (v1.0.0) | 2026-05-01 (v1.0.0) |
| [ADR-PU-006](adr-005-006.md) | サーキットブレーカー閾値と粒度 | Accepted | N/A | 2026-05-01 (v1.0.0) |
| [ADR-PU-007](adr-007-008.md) | 失敗対応の対話モデル | Accepted | N/A | 2026-05-01 (v1.0.0) |
| [ADR-PU-008](adr-007-008.md) | コマンドとスキルの責務分離（トリガー / 実作業） | Accepted | N/A | 2026-05-01 (v1.0.0) |
| [ADR-PU-009](adr-009-010.md) | installed_plugins.json をスコープ判定の SSOT に採用（Phase A-3） | Accepted | 2026-06-05 | 2026-06-05 |
| [ADR-PU-010](adr-009-010.md) | `maintenance` で保守機能を配布する | Accepted | N/A | 2026-12-14 |
| [ADR-PU-011](adr-011-015.md) | 旧配置の同期マッピング | 旧配置の記録 | N/A | 記載なし |
| [ADR-PU-012](adr-011-015.md) | 旧設定のスキーマ検証 | 旧配置の記録 | N/A | 記載なし |
| [ADR-PU-013](adr-011-015.md) | 旧配置のキャッシュ管理 | 旧配置の記録 | N/A | 記載なし |
| [ADR-PU-014](adr-011-015.md) | 起動時の対象確認 | 本文参照 | N/A | 記載なし |
| [ADR-PU-015](adr-011-015.md) | 全プロジェクト更新と `target` パラメータの導入（`scope` 廃止） | Accepted | 2026-06-05 | 2026-06-05 |

> **追従漏れ検知**: 「最終 CLI 仕様確認日」「最終 Future Direction 改訂日」列は ADR-PU-002（Trigger ADR）
> の改訂時に追従が必要な ADR を可視化するため。本表が SSOT。CLI 仕様変更時は ADR-PU-002 の
> 確認日を更新し、追従改訂が必要な他 ADR の改訂日も更新する。プラグインバージョンを括弧で付記する
> ことでリリース対応関係を追跡可能にする。
>
> **`N/A` の意味**: 「最終 CLI 仕様確認日」列の `N/A` は **CLI 仕様に直接依存しない ADR** を示す。
> ADR-PU-001（プラグイン配布単位）/ ADR-PU-004（SSOT 配置）/ ADR-PU-006（サーキットブレーカー
> 閾値）/ ADR-PU-007（対話モデル）/ ADR-PU-008（責務分離）は CLI のサブコマンド仕様変更とは独立した
> 設計判断のため、追従更新の対象外。CLI 仕様変更時に確認すべきは ADR-PU-002 / 003 / 005 のみ。
>
> **改訂日の更新基準**: 「最終 Future Direction 改訂日」列は **Future Direction 本文の改訂時のみ**
> 更新する。テーブル列追加・項目並び替え・誤字訂正等のメタ改訂はカウントしない。これにより
> 本表の最終確認日で追従の要否を判定する。
