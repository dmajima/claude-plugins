<!-- ルートの README.md の雛形。{ } を埋め、使わないホストの節を消す。写したら、この行を消す。
     一覧の行と、配布先ごとの対応する版の表は、register と sync-readme が書く。見出しと表の 1 行目は変えない。 -->
# {marketplace-name}

{何のための、誰に向けたマーケットプレイスかを 1〜2 文で書く}

## このドキュメントについて

人向けの案内。掲載の定義は、Claude Code が `.claude-plugin/marketplace.json`、Codex が `.agents/plugins/marketplace.json`、GitHub Copilot CLI が `.github/plugin/marketplace.json` にある。

## プラグイン一覧

先に [マーケットプレイスを登録](#マーケットプレイスの追加方法) し、使うものだけを入れる。

| プラグイン | 説明 | バージョン | Codex CLI での導入 | Claude Code での導入 | 備考 |
|---|---|---|---|---|---|

## マーケットプレイスの追加方法

正規のリポジトリは {marketplace-url}。登録した後に、一覧の登録先がこの場所であることを確かめる。

### Claude Code

```text
/plugin marketplace add {owner}/{repo}
/plugin marketplace list
```

### Codex

```sh
codex plugin marketplace add {owner}/{repo}
codex plugin marketplace list
```

### GitHub Copilot CLI

```sh
copilot plugin marketplace add {owner}/{repo}
```

### 手元に複製して使う

公開のリポジトリに届かない環境では、複製したフォルダを登録する。版を固定するときは、登録の前にタグへ切り替える。

```sh
git clone {marketplace-url} <複製した場所>
git -C <複製した場所> checkout <タグ>
```

登録のコマンドの `{owner}/{repo}` を、`<複製した場所>` に置き換える。

## 自動更新（Claude Code）

`~/.claude/settings.json` でカタログの `autoUpdate` を `true` にすると、起動したときに更新される。設定しない場合は `/plugin update` で更新する。

```json
{
  "extraKnownMarketplaces": {
    "{claude-catalog}": {
      "source": { "source": "github", "repo": "{owner}/{repo}" },
      "autoUpdate": true
    }
  }
}
```

## 依存するマーケットプレイス

{別のカタログへの依存を許可しているときだけ書く。無ければ、この節を消す}

| カタログ | 使うプラグイン | 登録のコマンド |
|---|---|---|
| `{dependency-catalog}` | {依存を宣言しているプラグイン} | `/plugin marketplace add {dependency-owner}/{dependency-repo}` |

## 直す人へ

1. 正本（`sources/<名前>/` と `client-adapters/<対象>/<名前>/`）を直し、配布物を作り直す。`distributions/` は手で直さない。
2. カタログと、上の一覧を合わせる。版の表は生成されるので、手で直さない。
3. リポジトリ全体の検査に合格してから、1 つの変更としてまとめる。

## ライセンスと連絡先

{リポジトリのライセンス、問い合わせ先。各プラグインのライセンスは、それぞれの README にある}
