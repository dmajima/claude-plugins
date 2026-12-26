---
name: credentials-reader
description: "非機密の別名で本人が登録有無を調べる手順を示す。明示された既存 JSON 保管先では一覧と有無の確認に限る。「認証情報の登録を確認」「保存した別名の有無を確認」「既存JSONの登録一覧」で使う。Use when previewing a credential presence check. SKIP when changing credentials (credentials-manager) or displaying secrets."
compatibility: 手順のプレビューに Python 3.11 以上、その環境の準備と作業の記録に Node.js 24 以上・Git 2.25 以上・Bash 4 以上が要る。
---

# 認証情報の有無を確認する手順

## 責務

非機密の別名で本人が登録有無を調べる手順を示す。明示された既存 JSON 保管先では一覧と有無の確認に限る。

## 責務外

登録内容の変更、値の表示、外部サービスへの自動適用。

## トリガー条件

「認証情報の登録を確認」「保存した別名の有無を確認」「既存JSONの登録一覧」のような明示依頼。

## 実行モード判定

`manage` から一覧や有無確認を委譲された場合も読み取りだけに限る。変更依頼は対象と操作を再確認した管理手順へ渡す。

- 通常は下記の OS 保管先の手順を使う。実値を会話に求めない。実値を受け取った場合は再掲・記録・処理せず停止する。
- 利用者が既存の JSON 保管先と操作を明示した場合だけ [専用手順](references/claude-store.md) を使い、ここで分岐する。委譲された場合、`Claude Code の既存 JSON 保管先` に続く部分を操作として解釈する。OS 用の別名やプレビューは不要。コマンドや他スキル経由でも元の依頼範囲を確認する。フック通知・通信の依頼・候補の検出だけでは旧保管先を選択しない。
- どのホストでも、旧保管先・個人設定を自動探索しない。旧保管先の依頼を処理できない場合は停止し、別の保管先に切り替えない。データと承認を移行しない。

## 前提

[local-vault の共通手順](../../references/local-vault.md) を優先する。利用中のホスト、操作、機密を含まない別名だけを確認する。ホストの値は [ホスト別の補足](../../references/host.md) にある。別のホストや保管先の認可・登録内容を引き継がない。

## 実行フロー

1. 準備済みの仮想環境で、スキルから [local_vault.py](../../scripts/local_vault.py) を解決し、共通手順の `status` をプレビューする。環境がなければ利用者向けに手順を示す。
2. 有無の判定は実際に OS から値を読み込む。エージェントは `--apply` を実行せず、利用者が自身の非公開端末で `present` を確認する方法を伝える。プレビューだけで登録の有無を断定しない。
3. 一覧・値の表示やコピー・URL への自動適用は行わない。登録・更新・削除を明示された場合は [credentials-manager](../credentials-manager/SKILL.md) のプレビューへ進む。

## 引き継ぎ

対象作業がある場合だけ `.agent/.local/work/<ID>/progress.md` の目的・次の作業を照合する。記録は「プレビュー済み」「本人確認待ち」などの工程に限る。別名・URL・値の断片・入力ログ・保管先の内容を残さない。再開時には現ホストで対象と権限を再確認する。

再開と記録の更新は、[作業 ID と進捗の手順](../../scripts/_shared/work/guide.md) に従い、主担当だけが行う。

## 重要な制約

会話、履歴、作業の進捗に秘密値を記録しない。

## 参照

- [OS 保管先の操作](../../references/local-vault.md)
- [ホスト別の補足](../../references/host.md)
- 自動の通知（`[credentials-manager:…]`）の意味を確かめるときだけ読む: [検出する範囲](../../references/detection.md)
- 既存の JSON 保管先が明示されたときだけ読む: [参照の手順](references/claude-store.md)、[保管場所と検査](../credentials-manager/references/operations.md)、[有無確認と一覧](references/retrieve.md)、[送信先の確認](references/auto-match.md)、[管理への引き継ぎ](references/handoff.md)、[参照時の制約](references/security.md)、[完了前チェック](../../references/completion-checklist.md)
