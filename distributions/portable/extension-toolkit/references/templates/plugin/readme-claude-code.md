<!-- client-adapters/claude-code/<名前>/readme.md の雛形。README の「導入手順」に差し込まれる（ADR-018・ADR-028）。写したら、この行を消す。
     A〜D は全て残す。依存するプラグインが無ければ、D には「依存するプラグインは無い」とだけ書く。 -->
### A. カタログから入れる

```text
/plugin marketplace add {owner}/{repo}
/plugin install {plugin-name}@{marketplace-name}
```

### B. 手元に複製してから入れる

公開のカタログに届かない環境では、リポジトリを複製し、そのパスを登録する。

```text
git clone {repo-url} <複製した場所>
/plugin marketplace add <複製した場所>
/plugin install {plugin-name}@{marketplace-name}
```

### C. 自動で更新する

`~/.claude/settings.json` でカタログの `autoUpdate` を `true` にすると、起動したときに更新される。設定しない場合は `/plugin update` で更新する。

```json
{
  "extraKnownMarketplaces": {
    "{marketplace-name}": {
      "source": { "source": "github", "repo": "{owner}/{repo}" },
      "autoUpdate": true
    }
  }
}
```

### D. 依存するプラグインを入れる

同じカタログのプラグインに依存する場合:

```text
/plugin install {dependency-plugin}@{marketplace-name}
```

別のカタログのプラグインに依存する場合は、次の 3 つを全て書く。

**D-1. 依存先のカタログを登録する**

```text
/plugin marketplace add {dependency-owner}/{dependency-repo}
```

**D-2. 依存先も自動で更新する（任意）**

C の `extraKnownMarketplaces` に、依存先のカタログを並べて足す。

```json
{
  "extraKnownMarketplaces": {
    "{dependency-marketplace-name}": {
      "source": { "source": "github", "repo": "{dependency-owner}/{dependency-repo}" },
      "autoUpdate": true
    }
  }
}
```

**D-3. 依存するプラグインを入れる**

```text
/plugin install {dependency-plugin}@{dependency-marketplace-name}
```

### 入ったことを確かめる

`{確かめる方法。例: /{plugin-name}:{skill-name} を起動し、代表の依頼が動くこと}`
