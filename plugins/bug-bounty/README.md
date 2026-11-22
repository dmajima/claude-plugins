# bug-bounty

自社が管理するサービス、または書面の承諾がある受託開発先の顧客の環境について、コード・依存関係・設定を診断し、根拠付きの指摘・修正案・修正後の再確認結果を報告書にまとめる防御用のプラグインです。本版（0.1.0）は本番と顧客の環境の動的確認に未対応です（本番は 0.2.0 で追加予定。予定であり約束ではありません）。

名称にかかわらず、報奨金制度（バグバウンティ）とは無関係です。自社の資産、または書面の承諾がある受託開発先の顧客の環境を対象にした防御目的の診断専用で、それ以外の第三者の資産への利用は想定していません。
診断結果は安全の証明ではありません。未検出は問題が無いことを意味せず、検出が誤りの場合もあります。
実行時の承認や入力は記録であり、診断の権限を与えるものではありません。管理者の承諾は利用者が別に得てください。
範囲外の宛先への送信は、プラグインの送信路が拒否します。それ以外の検査（対象への書き込みなど）は Claude Code のフックに依存し、設定・版・権限モードによっては働きません。

## このドキュメントについて

このファイルは **人間向けのリファレンス** です。Claude Code がスキル動作中に参照することはありません。

## 提供機能

| 機能 | 種別 | 説明 |
|-----|------|------|
| `/bug-bounty:audit` | コマンド | 診断一式（静的レビュー・依存と公開 CVE の照合・設定監査・IPA と事案に基づく観点・根拠付きの指摘と修正案・報告書） |
| `/bug-bounty:retest` | コマンド | 修正後の再確認（静的の再検査と、自身・自社の検証環境への読み取りだけの確認） |

## 導入手順

### 前提

| 要件 | 必須 | 用途 |
|------|------|------|
| Claude Code | 必須 | — |
| Python 3（標準ライブラリのみ） | 必須 | 診断のスクリプト（プラグインが venv を構築して使う） |
| git | 必須 | 対象リポジトリの読み取り |

プラグイン依存はありません（`plugin.json` の `dependencies` は空）。

### A. マーケットプレイス経由インストール（推奨）

```text
/plugin marketplace add dmajima/claude-plugins
/plugin install bug-bounty@dmajima-claude-plugins
```

### B. ローカル複製してインストール（オフライン・企業内環境向け）

```bash
git clone https://github.com/dmajima/claude-plugins <local-path>
cd <local-path>
git checkout main
```

```text
/plugin marketplace add <local-path>
/plugin install bug-bounty@dmajima-claude-plugins
```

### C. 自動更新の有効化

`~/.claude/settings.json` の `extraKnownMarketplaces` で `autoUpdate: true` を設定すると、セッション起動時に自動更新されます。

```json
{
  "extraKnownMarketplaces": {
    "dmajima-claude-plugins": {
      "source": { "type": "github", "repo": "dmajima/claude-plugins" },
      "autoUpdate": true
    }
  }
}
```

### D. 依存関係のインストール

依存関係なし。

## 使い方

```text
/bug-bounty:audit [target-path]
/bug-bounty:retest [finding-id]
```

## ファイル構成

```text
plugins/bug-bounty/
├── .claude-plugin/
│   └── plugin.json
├── README.md
└── LICENSE
```

## ライセンス

[MIT License](LICENSE) の下で配布されています。
