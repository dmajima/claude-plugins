# meeting-minutes

会議の文字起こしや字幕から議事録を作り、原文と突き合わせて、Markdown か Word で出力します。取得を許可された ailead の共有リンクからも作れます。動画・音声ファイルの直接の文字起こしには対応していません。

## このドキュメントについて

これは人間向けのリファレンスです。エージェントは実行時にこの README を参照せず、各スキルの `SKILL.md` と参照資料に従います。

## 導入手順

```text
/plugin marketplace add dmajima/claude-plugins
/plugin install meeting-minutes@dmajima-claude-plugins
```

導入の後、`/meeting-minutes:minutes-md 会議.vtt` のように、文字起こしのファイルを渡すと始められます。新しい版は `/plugin update` で取り込みます。セッションの開始時に自動で更新するには、`~/.claude/settings.json` の `extraKnownMarketplaces` で、このカタログに `"autoUpdate": true` を付けます。

### 手元に複製してから導入する

公開リポジトリへ直接つなげない環境や、版を固定したい場合は、リポジトリを複製し、その場所を登録します。

```sh
git clone https://github.com/dmajima/claude-plugins <複製先>
git -C <複製先> checkout <使うコミットかタグ>
```

```text
/plugin marketplace add <複製先の絶対パス>
/plugin install meeting-minutes@dmajima-claude-plugins
```

2 行目の `checkout` は、版を固定するときだけ行います。

### 依存するプラグイン

必ず要るプラグインはありません。ailead の共有リンクから取得するときだけ、同じカタログの `connector` を入れます。

```text
/plugin install connector@dmajima-claude-plugins
```

### コマンド

| コマンド | 用途 |
|---|---|
| `/meeting-minutes:minutes-md [入力]` | 取り込みから出力までを通して行い、議事録を Markdown で作る |
| `/meeting-minutes:minutes-docx [入力]` | 取り込みから出力までを通して行い、議事録を Word で作る |

`[入力]` には、VTT・SRT・TXT のパス、貼り付けた本文、ailead の共有リンクのどれかを渡します。省くと、入力の方法を尋ねます。

スキルは `/meeting-minutes:local-minutes` のように、名前でも起動できます。

## 使い方

文字起こしのファイルを示すか、本文を貼り付けて頼みます。

| 頼むこと | 使うスキル | できるもの |
|---|---|---|
| 「この文字起こしから議事録を作って」「途中の議事録を再開して」 | `local-minutes` | `minutes.md` |
| 「この会議の議事録を Word で作って」「この ailead の共有リンクから議事録を作って」 | `minutes-composer`（取り込みから出力まで。操作名 `minutes-docx` か `minutes-md` で形式を選ぶ） | `minutes.docx` か `minutes.md` |
| 「この字幕を発話テキストに整形して」 | `transcript-converter` | `workspace/transcript.txt` |
| 「作成した議事録を、原文と突き合わせてチェックして」 | `minutes-reviewer` | `workspace/verification-log.md` |
| 「議事録を Markdown で出力して」「議事録を Word で出力して」 | `md-renderer`・`docx-renderer` | `minutes.md`・`minutes.docx` |

例えば「`会議.vtt` から議事録を作り、担当と期限を原文と照合して」と頼みます。整形、議題ごとの構造化、原文との突き合わせ、出力の順に進みます。

Word の議事録と、ailead から取得した会議の議事録は、作った担当とは別の担当が原文と照合し、指摘が無くなってから出力します。手元の文字起こしから Markdown を作るときは、自己点検で済ませます。別の担当の査読も要るときは、始めに「独立査読もして」と伝えます。

## 対応する入力

| 形式 | 説明 |
|---|---|
| WebVTT（.vtt） | Teams などの文字起こしの書き出し。発話者のタグに対応 |
| SRT（.srt） | 字幕のファイル |
| Teams の貼り付け | Teams の文字起こしの画面からコピーした本文 |
| テキスト（.txt、貼り付け） | 発話者と時刻が無ければ、不明として扱う |
| ailead の共有リンク | 文字起こし・要約・参加者を取得する。[依存システム](#依存システム)を参照 |

## できるファイル

対象のリポジトリの `.agent/.local/work/<作業 ID>/` を、作業フォルダにします。その直下に、完成した `minutes.md` か `minutes.docx` を置き、途中のデータは `workspace/` に残します。作業 ID を付けられない場所での置き場所は、[知っておくこと](#知っておくこと)にあります。

| ファイル | 内容 |
|---|---|
| `workspace/transcript.txt`・`metadata.json` | 形式をそろえた文字起こしと、会議の情報 |
| `workspace/minutes.json` | 議題ごとに構造化した議事録 |
| `workspace/verification-log.md` | 原文と突き合わせた記録 |
| `workspace/review-result.json` | 別の担当が査読した結果（査読をしたときだけ） |
| `workspace/response.json`・`summary.md` | ailead の応答と要約（ailead から取得したときだけ） |

## 知っておくこと

- 作業フォルダには、会議の内容が入ります。Git の除外の設定に入っていなければ、`.gitignore` に `/.agent/.local/` を足すかを、作業の始めに確かめます。断っても続けられます。その場所に Git が追跡しているファイルがあると止まります。
- 作業 ID を伝えると、別の日や別のホストからも、同じ作業を続けられます。同じ作業ツリーを別のホストで開くと、`.agent/.local/` にある会議の内容は、そのホストのモデルにも読まれます。
- 作業 ID を付けられない場所でも使えます。コミットの無いリポジトリ、ブランチの上にいない状態（detached HEAD）、Git の外、Node.js 24 以上を使えない環境です。作業 ID と進捗は残らないので、引き継ぎと、途中からの再開はできません。
- そのときも、リポジトリの中なら、議事録はファイルとして作ります。`.agent/.local/work/` の下に、その回のフォルダ（`no-id-…`）を、尋ねずに作り、場所を伝えます。消えずに残るので、要らなくなったら手で消してください。Git の除外の設定に入っていなければ、未追跡のファイルとして見えます。会議の内容を、コミットに入れないように気を付けてください。
- Git の外では、既にあるフォルダを指定してもらって作ります。指定が無ければ尋ね、ファイルが要らなければ、議事録を会話で返します。尋ねられない非対話の実行でも、止まりません。手元の文字起こしからの議事録は、会話で返します（CI などでは、実行のログに残ります）。ailead からの取得と整形は、OS の一時フォルダの下に作ったその回だけのフォルダで行い、場所を伝えます。消えることがあるので、要るものは移してください。
- どのフォルダにも、文字起こしの全文と途中のデータが残ります（ailead から取得したときは、共有キーを含む URL の入ったファイルも）。リポジトリの中で、完成した議事録だけを `docs/` などに置くこともできます。
- Node.js を使えない環境では、Word の出力と、ailead からの取得はできません。手元の文字起こしからの Markdown は、Python 3.11 以上があれば作れます。Python も無ければ、議事録を、スクリプトを使わずに作ります。リポジトリの中ではファイルに書き、Git の外では会話で返します。
- 元の資料は変えません。既にあるファイルを、断りなく上書きすることもありません。突き合わせの後に文字起こしや議事録が変わっていれば、出力せずに、もう一度の突き合わせを求めます。
- 査読する別の担当を用意できないときは、それが要る出力を保留します。作業 ID を付けられない場所では、後から続けられないので、「独立査読は未実施」と書いた下書きを、作業先の `workspace/` に置くか、会話で返して渡します。
- 議事録を外部へ送ることも、共有することもありません。外部に接続するのは、ailead の共有リンクから取得した会議を扱うときと、Word を作るために Python のパッケージを入れるときだけです。手元の文字起こしから Markdown を作るときは、プラグインの処理は外部に接続しません。

## 動作要件

| 項目 | 内容 |
| --- | --- |
| 配布先 | Claude Code 版 |
| ホスト | Claude Code（端末、デスクトップアプリ） 2.1.295 以上。機能上の下限で、この版での試験はしていない |
| 確かめた版 | マーケットプレイスの README に書く。下限との間の版は未確認 |
| 前提 | Windows では Git Bash が要る。Git Bash の無い Windows は対象外 |
| OS | Windows、Linux（macOS は対象外。未実測） |
| Python | 3.11 以上。文字起こしの整形（local-minutes・transcript-converter）と、Markdown と Word の出力（local-minutes・md-renderer・docx-renderer）に使う。確かめ方: `python --version` |
| Node.js | 24 以上。作業 ID と進捗の記録、Python の環境の準備に使う。無くても、記録を残さずに、手元の文字起こしから Markdown の議事録を作れる（Word の出力と、ailead からの取得には要る）。確かめ方: `node --version` |
| Git | 2.26 以上。作業フォルダを置くリポジトリの確認に使う。Git の外で使うときは要らない。確かめ方: `git --version` |
| Bash | 4 以上。Python の環境の準備と、Word の出力（docx-renderer）に使う。Windows では Git for Windows に入っているものを使う。確かめ方: `bash --version` |
| 依存するプラグイン | なし |

Python の環境は、作業フォルダの中に作ります。手元の文字起こしから Markdown を作るだけなら、パッケージを入れません。ほかの場合は、Word を作る `python-docx` など、[依存の一覧](scripts/setup/requirements.txt)のパッケージを PyPI から入れます。既にある環境は残し、消すときは確かめます。表のものがそろわないときに、どこまで使えるかは、[知っておくこと](#知っておくこと)にあります。

## 依存システム

ailead の共有リンク（`https://dashboard.ailead.app/share/…`）からの取得は、別のプラグイン `connector` の `ailead` スキルに頼みます。手元の文字起こしから作るときは、`connector` は要りません。

- 取得できるのは、ログインの要らない公開の共有リンクだけです。取得の前に、接続してよいかを確かめます。
- `connector` を自動で導入することはありません。導入のコマンドは、[導入手順](#導入手順)にあります。
- 取得できないときは、未実施と伝えます。文字起こしを別に用意できれば、そこから作れます。
- ailead の仕様が変わって取得できなくなったときに直す場所は、`connector` です。受け取ったデータの読み方は、[取得と受け取りの手順](skills/minutes-composer/references/steps/ailead-flow.md)にあります。

## ライセンス

[MIT License](LICENSE)

同梱の Word のひな形は、python-docx の既定のひな形から作ったものです。[出典の台帳](THIRD_PARTY_NOTICES.md)のとおり、元のライセンスに従います。
