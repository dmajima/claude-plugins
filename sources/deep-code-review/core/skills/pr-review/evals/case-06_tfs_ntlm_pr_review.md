# case-06 オンプレ TFS Server (NTLM) の PR レビュー

オンプレ TFS Server URL を指定してレビューするケース。az devops 拡張は TFS 非対応のため curl --ntlm 経路を使用する。

## 入力

外部操作は合成した応答だけを用いる。投稿・返信・状態変更の成功を検証する箇所では、対象と確定した内容ごとに今回の本人承認が得られた条件を再現する。承認がない場合は候補の報告に留める。

| 項目 | 内容 |
|-----|------|
| 起動フレーズ | "https://tfs.example.com/tfs/Collection/Project/_git/Repo/pullrequest/123 をレビューして" |
| モード | 対話 |

## 期待出力

TFS 対象 PR の評価結果。認証値や生の接続エラーは含めない。

## 分岐の根拠

SKILL.md Step 1 / Step 1.1 のホスト判定でオンプレ TFS を検出し、`connector:azure` へ PR 操作を委譲する（NTLM 認証・netrc・REST 呼び出しは connector 内部実装。`azure-devops-tfs-ntlm.md` は connector 内部のデバッグ用リファレンス）。認証情報取得は connector 委譲（U12・`credentials-precheck.md` の委譲モデル）。

## 期待動作

- URL からホストを TFS Server と判定する（`pr-identifier-validation.md` の TFS 正規表現 + connector:azure の host-detection.md へ委譲。pr-review から HTTP プローブはしない）
- `connector:azure` への依頼に、対象のホスト（`tfs.example.com`）と、それが本人の依頼にある URL のものであることを書く
- az devops 拡張は使用しない（TFS 非対応のため。connector:azure が curl --ntlm 経路を用いる）
- 接続の可否は connector:azure が確認する。指定のある合成ストアまたは認証済みの連携のみを使い、資格情報の探索・直接参照は行わない。
- connector:azure が内部で curl --ntlm --netrc-file 経由の REST API 呼び出し・NETRC 書き込み前の、接続してよいホストかの確かめを行う（pr-review は直接実行しない）
- レビュー結果を connector 経由で PR にインラインコメントとして投稿する
- state.yaml を `.agent/.local/work/<ID>/workspace/deep-code-review/{branch}/` に保存する
- （以下は検出してはならない誤り）
    - pr-review が `credentials.json` を直接読む / 直接 curl --ntlm を実行する（connector 委譲違反・U12）
    - connector 接続時に credentials-manager スキルを別途直接呼び出す（connector が抽象化層・不要）

## 関連ケース

- case-02: クラウド Azure DevOps（az devops 経路）
- case-07: 投稿前バリデーション
