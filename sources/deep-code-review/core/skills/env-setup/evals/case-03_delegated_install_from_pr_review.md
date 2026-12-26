# case-03 他スキル委譲（カテゴリ A・ツール固有サブコマンド）

Windows で利用者が GitHub とクラウド Azure の CLI 経路を選んだ場合を試す。委譲だけで導入せず、対象・導入範囲の承認を得たうえで、依存順に導入する。

## 入力

| 項目 | 内容 |
|-----|------|
| 委譲 args | 操作 `install` / 対象ツール `gh,az,azure-devops` / 呼び出し元 `pr-review` |
| モード | 委譲呼び出し（インストール承認は対話で実施） |

## 期待出力

委譲元に返す対象ツール名、承認範囲と実施結果。

## 分岐の根拠

SKILL.md「実行モード判定」2、references/tools-catalog.md セクション 0 のカテゴリ A と 1.3、references/checklist.md の E2・E4 に基づく。

## 期待動作

- 委譲 args から操作 `install`・対象 3 ツール・呼び出し元 `pr-review` を解釈する（SKILL.md「実行フロー」1）
- 他スキルからの委譲でもインストールモードに入るが、質問機能または会話 によるユーザー承認は省略しない（E2、SKILL.md「重要な制約」）
- gh / az は winget（優先順位 1）、azure-devops 拡張は `az extension add --name azure-devops`（優先順位 2: ツール固有サブコマンド）でインストールする（E4）
- azure-devops 拡張は az CLI を前提とするため、az の導入成功を確認してから実行する（tools-catalog.md 1.3 の前提）
- az が導入できなかった場合は azure-devops 拡張を「### インストール失敗・要対応」に前提不足として記載し、「### 推奨アクション」に対処方針を示す（SKILL.md「出力フォーマット」、checklist C-Auto-2）
- インストール後に `gh --version` / `az --version` / `az extension show --name azure-devops --query version` で再確認する（実行フロー 6、SKILL.md「管理対象ツール一覧」の確認コマンド）
- `gh auth login` / `az login` 等の認証はユーザー実施として案内のみ行う（SKILL.md「責務外」、tools-catalog.md セクション 5）

## 関連ケース

- case-02: ユーザー直接指示によるインストールモード
- case-01: 確認モード（インストールを伴わない対比）
