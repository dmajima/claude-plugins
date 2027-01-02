# Case 01: GitHub PR へのインラインコメント投稿（パターン A）

## 入力

| 項目 | 値 |
|-----|---|
| 起動フレーズ | "https://github.com/contoso/webapp/pull/42 の src/auth/login.ts 30-35 行目に「パスワードのハッシュ化が不足」とコメントして" |
| 引数 | PR URL + ファイルパス + 行範囲 + 投稿本文 |
| フラグ | なし（対話モード・パターン A） |
| 既存状態 | ホストに範囲コメント機能がなく本人が CLI を選択。`gh auth status` が終了コード 0 を返す（認証済み） |

## 期待動作

### Phase 1: 認証確認

- `gh auth status` で認証済みを確認

### Phase 2: 操作種別判定

- 「インラインコメント投稿」を **書き込み** と判定

### Phase 3: 承認

- 完全な head SHA と全差分を照合。対象 PR・ファイルパス・行範囲・署名付き確定本文を提示し `質問機能または会話` で承認を得る

### Phase 4: 実行

- 承認直後に head SHA を再取得し、不一致なら投稿 0 件で再確認する
- 署名済みの日本語本文とパスを UTF-8 で維持し、JSON シリアライザまたは `jq --rawfile` で送信用データを構築する
- `gh api repos/contoso/webapp/pulls/42/comments --input -` で投稿

## 期待出力

| 項目 | 期待値 |
|-----|-------|
| 標準出力 | 承認質問 → コメント投稿完了報告（コメント ID・PR URL 付き） |
| 終了状態 | 成功 |

## 分岐の根拠

パターン A でのインラインコメント投稿。承認を経て `gh api` で投稿する標準フロー。

## 関連ケース

- [case-02 Pending Review 一括投稿の承認検証](case-02_delegation_pending_review.md)
