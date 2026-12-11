# licenses/

## 目的

派生元（Claude-BugHunter と、その上流の Agentic-Bug-Hunter〔旧 claude-bug-bounty〕）から引き継いだ部分に要る第三者ライセンスの本文と所在を置く。

**このフォルダのファイルは診断・点検・報告書の作成のどの作業でも読まない。** 読むのは、ライセンスと帰属の点検（出典台帳との照合）をするときだけ。

## ファイル一覧

| ファイル | 内容 |
|---|---|
| `claude-bughunter-MIT.txt` | Claude-BugHunter（コミット 8258d29）の LICENSE の逐語の写し（Copyright (c) 2026 Sachin Sharma） |
| `claude-bug-bounty-MIT.txt` | Agentic-Bug-Hunter（旧 claude-bug-bounty。コミット 82f4512）の LICENSE の逐語の写し（Copyright (c) 2026 Claude Bug Bounty Hunter Contributors） |
| `CC-BY-4.0.txt` | Claude-BugHunter の文書に適用される CC BY 4.0 の名称と URI。本文は入れていない（理由は `../provenance/provenance.json` の licenses の欄） |

## 利用ルール

1. 3 つのファイルを編集しない。MIT の 2 ファイルは上流の LICENSE とバイト単位で一致させる（著作権表示と許諾表示を含む）
2. プラグイン直下の LICENSE（本プラグイン自身の MIT）を編集しない。NOTICE を新設しない
3. 上流の LICENSE が変わったときは、メンテナが一次情報で照合してから写しを差し替え、`../provenance/provenance.json` の licenses の欄（ハッシュ・コミット）を同じコミットで改める
4. どのファイルがどのライセンスの対象かは出典台帳（`../provenance/`）が正。このフォルダで判断しない
5. 報告書・画面の出力にライセンス本文を転記しない。引き継いだファイルの帰属の表示は、冒頭の 2 行（JSON は `attribution` か `notices.attribution`）と出典台帳で行う

## 関連フォルダ

| フォルダ | 関係 |
|---|---|
| `../provenance/` | 出典台帳。各行の SPDX 式と、参照するライセンスのファイルを持つ |
