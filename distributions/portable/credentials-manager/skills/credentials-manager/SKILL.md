---
name: credentials-manager
description: "OS 保管先の本人操作をプレビューする。明示された既存 JSON 保管先では管理と修復の手順を示す。「認証情報を登録したい」「保存済みの項目を更新して」「認証情報を修復」で使う。Use when planning credential changes or JSON store repair. SKIP when checking presence (credentials-reader) or requesting secret values."
compatibility: 手順のプレビューに Python 3.11 以上、その環境の準備と作業の記録に Node.js 24 以上・Git 2.26 以上・Bash 4 以上が要る。
---

# 認証情報の管理手順を確認する

## 責務

OS 保管先の本人操作をプレビューする。明示された既存 JSON 保管先では管理と修復の手順を示す。

## 責務外

秘密値の入力代行、他ホストへの移送、自動適用。

## トリガー条件

「認証情報を登録したい」「保存済みの項目を更新して」「認証情報を修復」のような明示依頼。

## 実行モード判定

`manage` の依頼では有無・一覧の確認と登録・変更・削除・修復を分け、操作名と対象だけを選択画面または会話で確認する。本人が明示した JSON 保管先の操作だけが対象。OS の保管先とは混ぜない。

- 通常は下記の OS 保管先の手順を使う。実値を会話に求めない。実値を受け取った場合は再掲・記録・処理せず停止する。
- 利用者が既存の JSON 保管先と操作を明示した場合だけ [専用手順](references/claude-store.md) を使い、ここで分岐する。委譲された場合、`Claude Code の既存 JSON 保管先` に続く部分を操作として解釈する。OS 用の別名やプレビューは不要。コマンドや他スキル経由でも元の依頼範囲を確認する。フック通知・通信の依頼・候補の検出だけでは旧保管先を選択しない。
- どのホストでも、旧保管先・個人設定を自動探索しない。旧保管先の依頼を処理できない場合は停止し、別の保管先に切り替えない。データと承認を移行しない。

## 前提

[local-vault の共通手順](../../references/local-vault.md) を優先する。利用中のホスト、操作、機密を含まない別名だけを確認する。ホストの値は [ホスト別の補足](../../references/host.md) にある。別の領域や保管先の認可・登録内容を引き継がない。

## 実行フロー

1. 新規登録は `save`、更新は `update`、削除は `delete` に対応する。操作や別名が不明なら確認する。有無だけの確認は [credentials-reader](../credentials-reader/SKILL.md) を使う。
2. 準備済みの仮想環境で、スキルから [local_vault.py](../../scripts/local_vault.py) を解決して共通手順のプレビューだけを実行する。仮想環境がなければ利用者向けに手順を提示する。
3. 保管先を開いていないことと、利用者が自身の非公開端末で行う操作を伝える。削除は復元できない。エージェントは `--apply` を実行せず、登録済み・変更済み・削除済みとも報告しない。

## 引き継ぎ

対象作業がある場合だけ `.agent/.local/work/<ID>/progress.md` の目的・次の作業を照合する。記録は「プレビュー済み」「本人確認待ち」などの工程に限る。別名・URL・値の断片・入力ログ・保管先の内容を残さない。再開時には現ホストで対象と権限を再確認する。

再開と記録の更新は、[作業 ID と進捗の手順](../../scripts/_shared/work/guide.md) に従い、主担当だけが行う。

## 重要な制約

会話、履歴、作業の進捗に秘密値を記録してはならない。

## 参照

- [OS 保管先の操作](../../references/local-vault.md)
- [ホスト別の補足](../../references/host.md)
- 規則のひな形を置く依頼のときに読む: [ホスト別の補足](../../references/host.md)。置く手順が無いホストでは、そう伝えて止まる
- 自動の通知（`[credentials-manager:…]`）の意味を確かめるときだけ読む: [検出する範囲](../../references/detection.md)
- 既存の JSON 保管先が明示されたときだけ読む: [管理の手順](references/claude-store.md)、[操作の仕様](references/operations.md)、[書き込み時の制約](references/security.md)、[完了前チェック](../../references/completion-checklist.md)
