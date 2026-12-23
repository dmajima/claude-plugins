# investigation

コードや仕様の調査に特化したプラグインです。仕様の確認、不具合の原因究明、影響範囲の洗い出し、変更履歴、技術の比較を、原本と照合した引用と確度を付けて答えます。

- **軽い質問にはすぐ答えます。** 読めば分かることは、場所を添えて会話で答え、ファイルは作りません
- **引用を書き写しません。** 引用はスクリプトが原本から取り出すため、行番号のずれや、実在しない引用が残りません
- **確度を自己申告しません。** 根拠、反証、別の見方の状態から計算します。「確定」になるのは、別の担当が否定を試みて、否定できなかったときだけです
- **洗い出しの漏れを減らします。** 検索のヒットを全件記録し、仕分けが終わるまで完了にしません。Shift_JIS と EUC-JP のファイルも検索します
- **後から確かめ直せます。** 日がたった調査の根拠を今のコードと照合し、影響を受ける結論を示します

## このドキュメントについて

このファイルは**人間向けのリファレンス**です。Claude Code と Codex は、スキルの動作中にこの README を参照しません。

## Codex CLI

対象カタログのリポジトリ直下で次のコマンドを実行します。

```sh
codex plugin marketplace add .
codex plugin add investigation@dmajima-codex-plugins
```

調べたいリポジトリで `$investigation:orchestrator-investigation` を選び、「送料無料になる条件を調べて」のように依頼します。

## Claude Code の導入手順

### A. マーケットプレイス経由インストール（推奨）

```text
/plugin marketplace add https://github.com/dmajima/claude-plugins
/plugin install investigation@dmajima-claude-plugins
```

### B. ローカル複製してインストール（オフライン・企業内環境向け）

```bash
git clone https://github.com/dmajima/claude-plugins <local-path>
```

```text
/plugin marketplace add <local-path>
/plugin install investigation@dmajima-claude-plugins
```

### C. 自動更新の有効化

`~/.claude/settings.json` に次の設定を加えると、セッションの開始時に更新されます。

```json
{
  "extraKnownMarketplaces": {
    "dmajima-claude-plugins": {
      "source": { "source": "github", "repo": "dmajima/claude-plugins" },
      "autoUpdate": true
    }
  }
}
```

設定しない場合は `/plugin update` で更新します。

### D. 依存関係

必須の依存プラグインはありません。次のプラグインがあれば、調査の前後をつなげられます。なくても調査はできます。

| プラグイン | 使う場面 | ない場合 |
|---|---|---|
| `connector` | チケットの内容を受け取る、承認後に結果を投稿する | 本文を貼り付け、投稿は自分で行う |
| `coding` | 調べた原因や影響範囲をもとに直す | 報告書を見て直す |
| `deep-test` | 再現と回帰のテストを作る | 報告書の発生条件をもとに作る |
| `project-harness` | 確定した事実を仕様書に反映する | 手で反映する |

> **同名プラグインとの競合について**: 別のマーケットプレイスに同名の `investigation` プラグインがある環境で両方を導入すると、`investigation:` の名前空間が重なり、同名のコマンドは片方しか使えません。どちらか一方だけを有効にしてください。

## 利用方法

自然な言葉で依頼するか、Claude Code では `/investigation:investigate` に続けて書きます。

| 知りたいこと | 依頼の例 |
|---|---|
| どうなっているか | 「送料無料になる条件を調べて」「このタグはどのページに出ている？」 |
| なぜ起きるか | 「注文確定で 500 エラーになる原因を特定して」 |
| どこまで及ぶか | 「Customer.Rank 列を消すと何が壊れるか洗い出して」 |
| どれを選ぶか | 「画像変換ライブラリは A と B のどちらがよいか」 |
| 今も正しいか | 「先週の送料の調査は今も正しい？」「この報告書を検証して」 |

### 深さ

自動で決まり、開始時に 1 行で伝えます。「ざっと」「しっかり」「徹底的に」、または `depth=quick`、`standard`、`deep` で変えられます。

| 深さ | 主な用途 | 残るもの |
|---|---|---|
| 即答 | 読めば分かること | なし（会話だけ） |
| 標準 | 原因、洗い出し、比較、人に渡す答え | 台帳と報告書。独立した反証 1 回 |
| 徹底 | 実害のある障害、セキュリティ、求められたとき | 同上。見方の違う反証 2 回と、別の原因の検討 |

### 確度の読み方

| 確度 | 意味 |
|---|---|
| 確定 | 直接の根拠があり、別の担当が否定を試みて否定できなかった |
| 有力 | 直接の根拠はあるが、確定の条件に足りない。何が足りないかを示す |
| 推測 | 直接の根拠がない。確かめ方を示す |
| 否定 | 反証が成り立った |

確定でも、間違いがないことの保証ではありません。引用の読み取りと検索語の選び方は、機械では確かめられないためです。

### 報告書

標準以上では、調べたリポジトリの `.agent/.local/work/<作業ID>/report.md` に報告書を残します。「お客様への回答に使える形で」と頼むと、対外回答の下書き（`report-external.md`）も作ります。下書きは、内容と社内の情報が残っていないことを確かめてから使ってください。

## 動作要件

| 必要なもの | 用途 |
|---|---|
| Node.js 22 以上 | 台帳スクリプト。なければ、引用の照合なしで会話で答えます |
| Git | リポジトリの調査。Git 管理外のフォルダも調べられます |
| `.agent/.local/` の除外設定 | 作業フォルダをコミットに混ぜないため。初回に、追加してよいかを確認します |
| Web の検索と取得（任意） | 公式資料の確認 |

外部への送信、対象のコードの変更、DB への接続は行いません。Web で調べるときの検索語には、社内の名称を入れないように作られています。

## 提供機能

| 名前 | 種別 | 内容 |
|---|---|---|
| `orchestrator-investigation` | スキル | 調査の受付と進行 |
| `recheck-findings` | スキル | 過去の調査の再検証と継続、報告書の検証 |
| `/investigation:investigate` | コマンド | 上の 2 つへの入口（Claude Code） |
| `claim-refuter` | 担当 | 主張を否定しようと試みる。リポジトリの読み取りだけを行う |
| `rival-analyst` | 担当 | 症状だけを見て、別の原因を挙げる |
| `source-researcher` | 担当 | 公式資料を確かめる。リポジトリは読まない |

## ファイル構成

```text
investigation/
├── .claude-plugin/plugin.json
├── .codex-plugin/plugin.json
├── agents/                       # 担当の定義
├── commands/investigate.md
├── references/
│   ├── workflow.md               # 標準・徹底の流れ
│   ├── confidence.md             # 根拠と確度の規則
│   ├── ledger.md                 # 台帳の項目と操作
│   ├── roles.md report.md handoff.md safety.md
│   ├── types/                    # 問いの型ごとの手順
│   ├── sources/                  # 情報源ごとの探し方
│   ├── templates/                # 台帳に渡す JSON の例
│   ├── hosts/                    # ホストで異なる操作
│   └── scripts/                  # 台帳スクリプト
└── skills/
    ├── orchestrator-investigation/
    └── recheck-findings/
```

## 仕組み

```mermaid
flowchart LR
    Q[問い] --> E[根拠の場所を書く]
    E --> L[(台帳)]
    S[検索] -->|全件| L
    L -->|依頼書| R[独立した担当の反証]
    R -->|判定と反例| L
    L -->|計算| C[確度]
    L -->|生成| D[報告書]
    L -->|後日の照合| K[影響を受ける結論]
```

AI が台帳に書くのは、根拠の場所、読み取った事実、主張と根拠の関係です。引用、確度、報告書はスクリプトが作ります。反証の依頼書には、調べた本人の確度や読み取りを載せません。

リポジトリを読む担当は外部に接続せず、Web を読む担当はリポジトリを読みません。外部のページに仕込まれた指示で、コードが持ち出される経路を断つためです。

## ライセンス

[MIT License](LICENSE) の下で配布しています。
