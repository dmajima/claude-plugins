# カタログの操作

`TOOL`・`CHECK`・`ROOT` の意味は [生成と検査の手順](../../../references/native.md) と同じ。書く操作は、`--apply` を付けるまでプレビューになる。

## 1. 3 つのカタログ

| | Claude Code | Codex | Copilot CLI |
|---|---|---|---|
| ファイル | `.claude-plugin/marketplace.json` | `.agents/plugins/marketplace.json` | `.github/plugin/marketplace.json` |
| `--target` | `claude-code` | `codex` | `copilot` |
| 参照先の項目 | `source` | `source.path`（`source.source` は `local`） | `source` |
| 参照先の値 | `./distributions/claude-code/<名前>` | `./distributions/codex/<名前>` | `./distributions/copilot/<名前>` |
| ほかの必須の項目 | `name`、`description` | `name`、`category`、`policy`（`installation` は `AVAILABLE`、`authentication` は `ON_INSTALL`） | `name`、`description` |
| 導入のコマンド | `/plugin install <名前>@<ID>` | `codex plugin add <名前>@<ID>` | `copilot plugin install <名前>@<ID>` |

- `<ID>` はカタログの `name`。3 つとも違う名前にする。プラグインの側では `adapter.json` の `catalog.id` に同じ値を書く。食い違うと登録が止まる。
- 項目は正本から作られる。説明は `adapter.json` の `display.description`（無ければ `core/plugin.json` の説明）、分類は `display.category`。
- 版と `dependencies` は書かない。別のカタログへの依存の許可は、Claude Code のカタログの最上位だけに書く。
- 標準版はどれにも載せない。利用者は `distributions/portable/<名前>` を直接指定する。

## 2. 操作の選び方

| したいこと | 操作 | カタログ | 台帳 |
|---|---|---|---|
| 載せる、正本に合わせ直す | `register` | 指定したものを変える | 変えない |
| README の版だけを合わせる | `sync-readme` | 変えない | 変えない |
| まだ公開していない掲載を外す、台帳の無いプラグインを外す | `unregister` | 指定したものを変える | 変えない |
| 公開した掲載を止める、正常な内容に差し替える | `withdraw`（`marketplace-publish`） | 変える | 書く |
| 旧構成から新しい配布物へ向け直す | `switch`（`restructure-toolkit`） | Claude Code と Codex を同時に変える | 書く |

## 3. カタログを作る

### 3.1 作る場所

Git のルートにするフォルダを、利用者に確かめる。ホーム、ドライブやファイルシステムの直下、OS のフォルダ、それらを指すリンクは断る。
同じ名前のファイルが既にあれば、上書きせずに、ぶつかるものを示して止まる。Git の初期化は、頼まれたときだけ行う。

次の 2 行が無ければ、カタログと一緒に足す。既にあるファイルに足すときは、足す行を示して確かめる。

| ファイル | 行 | 無いとどうなるか |
|---|---|---|
| `.gitattributes` | `* text=auto eol=lf` | Windows で複製した人の手元で改行が変わり、検査が `TEXT_NEWLINE` で不合格になる |
| `.gitignore` | `/.agent/.local/` | 進捗や、氏名を含む設定がコミットに混ざる |

### 3.2 載せるプラグインがあるとき

最初の登録で、カタログも一緒に作る。

```sh
node "$TOOL" register --root "$ROOT" --name example --target claude-code,codex --marketplace acme
```

- 作られるカタログの ID は、`adapter.json` の `catalog.id` の値。`create` に `--marketplace acme` を渡していれば、`acme-claude-plugins`・`acme-codex-plugins` になっている。
- `--marketplace` の値は、その ID の前半（`acme`）か、ID そのもの。`adapter.json` と違うと止まる。新しく作ってよいという指定も兼ねるので、付けずにカタログが無いと止まる。
- 所有者の名前は、プラグインの作者名になる。違うときは、作った後にカタログの `owner.name` を直す。

### 3.3 まだプラグインが無いとき

[雛形](../../../references/templates/marketplace/)から、使うホストのカタログと、ルートの `README.md` を写す。

1. カタログの ID、所有者の名前、目的、リポジトリの URL を確かめ、`{ }` を全て埋める。決まっていない URL は「未定」と書き、利用者に伝える。
2. 使わないホストのカタログと、README のその節を消す。

空のカタログは、Claude Code と Codex に登録できる（Copilot CLI では確かめていない）。後から `create` で作るプラグインは、既にあるカタログの ID を引き継ぐ。プラグインが 1 つも無い間は、`check.mjs` は「プラグインが無い」で止まるので、JSON と、README の表の形を目で確かめる。

### 3.4 Copilot CLI のカタログを足すとき

- 対象のプラグインの配布先に `copilot` があること。無ければ `plugin-toolkit` で足す。公開の範囲が広がるので、台帳の承認待ちに書く。
- カタログが無ければ、`--marketplace` を付けなくても、`adapter.json` の `catalog.id` の名前で作られる。ほかの 2 つと前半がそろっているかを、登録の前に確かめる。公開した後は変えられない。
- Copilot CLI は、このカタログを `.claude-plugin/marketplace.json` より先に読む。前から同じリポジトリを登録していた利用者には、カタログの名前が変わって見え、登録し直しが要る。README に書く。
- 実機で確かめる前に載せるなら、全ての機能の影響と代わりの手順を、台帳の承認待ちに書く。書くまで、検査が `LIMITED_UNDECLARED` で不合格にする。掲載の条件は `marketplace-publish` が判定する。
- 実機で確かめていないことは、ルートの README の対応する版の表に「未実測」と出る。配布物の README には書かない。

## 4. 登録する

`register` は、正本を組み立て直して誤りが無いことを確かめ、カタログの項目と、README の行を書く。

- 新しい項目は、名前の順に入る。ほかのプラグインの項目は変わらない。
- 既に載っている名前なら、項目を正本の内容で置き換える。別のプラグインと名前がぶつかっていないかを、先に確かめる。
- 依存先が載っているかは見ない。`check.mjs` で確かめる。
- 実測の記録が無くても書ける。ただし、Claude Code と Codex に実測なしで載せると、台帳のあるプラグインでは、`validate` と `check.mjs` が `EVIDENCE_REQUIRED` で不合格になる。公開できるかは `marketplace-publish` が判定する。
- 取り下げた内容は、そのままでは載せ直せない。直して版を上げてから登録する。
- 旧構成が残っているプラグインは、Claude Code と Codex には登録できない（`switch` を使う）。Copilot CLI には、新しい配布物を登録できる。

## 5. 掲載の内容を直す

カタログを直接直さない。

1. 説明や分類は、`core/plugin.json` か `adapter.json` を直す。配布物が変わるので、版を上げて `build` する。
2. 載っているカタログを全て `--target` に並べ、`register` をやり直す。
3. README の説明は、手で書いた文が残る。合わせるなら `sync-readme` に `--description "<新しい説明>"` を付ける。
4. 内容が変わったので、実測もやり直しになる。記録がそろうまで、検査は `EVIDENCE_REQUIRED` で不合格のまま残る（[生成と検査の手順](../../../references/native.md) の 3.1 節）。説明だけの変更でも同じである。

## 6. 掲載を外す

1. 公開した掲載か（利用者が使っているブランチに入っているか）を確かめる。公開したものは `marketplace-publish` に渡す。台帳に掲載の記録があれば、`unregister` も止まる。
2. `unregister` をプレビューし、外すカタログ、消えるか残る README の行、残る本体を示す。
3. 依存する側が、同じカタログに残っていると止まる。先に依存する側を外すか、依存の宣言を見直す。
4. 承認を得て適用する。2 つ以上のカタログを指定した場合、1 つでも外せなければ、どれも変わらない。

## 7. 本体も消す依頼

消す操作は、道具に無い。次を全て満たすときだけ、掲載を外した後に、別の作業として手で消す。1 つでも欠ければ、掲載も外さずに止まる。

- [ ] 非対話では `--also-delete-files` と `--confirm-destructive` の両方がある。対話では、掲載の解除とは別に、消してよいかを確かめた
- [ ] どのカタログにも載っておらず、ほかのプラグインも依存していない
- [ ] 消す範囲が、対象のリポジトリの、そのプラグインのフォルダだけである。リンクが無い
- [ ] 消すものが全てコミット済みで、Git から戻せる

消す範囲は、新構成なら `sources/<名前>/`、`client-adapters/<対象>/<名前>/`、`distributions/<対象>/<名前>/`、`docs/maps/<名前>.json`、旧構成なら `plugins/<名前>/`。
台帳（`docs/releases/<名前>.json`）は残す。使った版の番号を、後で違う内容に使わないためである。消すと、検査が `LEDGER_REWRITTEN` で不合格にする。同じ名前では、もう作れない。
ルートの README の対応する版の表には、消したプラグインの行が残る。ほかの新構成のプラグインで `sync-readme` を動かして作り直す。1 つも無ければ、生成区画を始まりから終わりまで消す。
旧構成の本体を消すと、`check.mjs` が確認の無い削除として不合格にする。消した後は公開の手順へ進めず、差分と、残る依存を示して人の確認に回す。

## 8. 旧構成のプラグイン

`register` と `sync-readme` は「先に import で取り込む」で止まる。取り込みを頼まれていなければ、配置を変えずに次のとおり直す。

| したいこと | 直すところ |
|---|---|
| 載せる | 1 節の必須の項目を、参照先を `./plugins/<名前>` にして足す。README の行も足す |
| 説明を直す | カタログと manifest を同じ内容にする |
| 版を合わせる | README の行の版を、manifest の版にする |
| 外す | `unregister` が使える |

manifest があるホストのカタログだけに載せる。直した後は `check.mjs` に合格させる。新しいプラグインを、旧構成で作らない。

## 9. 非対話の指定

| 操作 | 要る指定 |
|---|---|
| カタログを雛形から作る | `--name`（カタログの ID の前半）、`--owner`、`--description`、`--target-path`、`--target` |
| 登録・同期 | `--add-plugin <名前>` か `--sync-readme`、`--target` |
| 内容を直す | `--update-plugin <名前>`、直す値、`--target` |
| 掲載を外す | `--remove-plugin <名前>`、`--target` |
| 本体も消す | 上に加えて `--also-delete-files` と `--confirm-destructive` |

`--also-delete-files` だけ、`--confirm-destructive` だけの指定は受けない。どちらも、掲載を変えずに終了コード 1 で止まる。

## 10. 止まったとき

| 表示 | すること |
|---|---|
| `カタログが無い` | 新しく作る依頼かを確かめ、そうなら `--marketplace <ID の前半>` を付ける |
| `--marketplace … が、adapter.json の掲載先 … と違う` | 3.2 節の 2 つ目。公開しているカタログがあれば、その名前を正とする |
| `カタログの名前 … が、adapter.json の … と違う` | 公開しているカタログの名前を正とし、`adapter.json` と `readme.md` を直して作り直す |
| `旧構成が残っている` | 参照先を変える依頼なら `restructure-toolkit` に渡す |
| `先に import で取り込む` | 8 節のとおり手で直すか、移行の依頼として `restructure-toolkit` に渡す |
| `依存するプラグインが、… のカタログに掲載されている` | 6 節の 3 |
| `台帳に掲載の記録がある` | `marketplace-publish` に渡し、`withdraw` で取り下げる |
| `同じ内容を取り下げている` | 直して版を上げ、公開の条件を確かめてから登録する。同じ内容を載せ直す方法を探さない |
| `掲載していない` | 名前と `--target` を確かめる。外す前に、既に外れていないかも見る |
| `標準版は、どのカタログにも載せない` | 標準版はそのまま公開される（ディレクトリを指定して使う）と伝える |
| `README の行を読めない`・`表の形が違う`・`一覧の見出しの行が、決まった形と違う`・`一覧が 2 つある` | [README の同期](readme-sync.md) の 2 節の形に直す |
| `正本に誤りがある` | 続く行の理由コードに沿って正本を直す |
| `--description に、記号（…）と改行の無い 1 行を指定する` | 表に書けない文字が説明にある。正本の説明から `|`・`<`・`>` と改行を外す |
| `CATALOG_SOURCE`（`check.mjs`） | 台帳の状態と参照先を見比べる。参照先を手で書き換えて合わせない |
| `CATALOG_FORM` の「正本から作る内容と違う」 | `register` をやり直す |
| `EVIDENCE_REQUIRED`・`LIMITED_UNDECLARED`（検査） | カタログの誤りではない。足りない実測か承認待ちを示し、`marketplace-publish` に渡す |
