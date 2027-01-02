# git を実行する前の検査

案件の中身は第三者が書いたものでありうる。Git の設定はプログラム、ほかの設定ファイル、別の端末の場所を指定でき（Windows では別の端末の場所を読むと資格情報が送られうる）、sparse index は git にオブジェクトを読ませる（alternates の場所や partial clone の取得元まで辿る）。そこで [git-boundary.mjs](../scripts/git-boundary.mjs) は、案件の Git の設定とオブジェクトを git に読ませずに、`.agent/.local/` が追跡されていないことを確かめ、除外されているかを調べる。追跡されていれば拒否し、除外されていないことは、拒否せずに状態として返す。[local-design.mjs](../scripts/local-design.mjs) と [check-workspace.mjs](../scripts/setup/check-workspace.mjs) はこの同じ関数を使う。ホストがすでに案件で git を起動している場合があり、これはプラグイン自身の git の実行に対する境界である。

## 確認の手順

1. `.git`（フォルダ、または `gitdir:` を書いたファイル）と `commondir` から、Git ディレクトリと共通の Git ディレクトリを調べる。
2. 問い合わせのたびに、一時フォルダに最小の Git ディレクトリを作る（`HEAD`、空の `objects` と `refs`、固定の `config`、案件の `info/exclude` の写し）。終わったら消す（消せなくても結果は変えない）。
3. その Git ディレクトリを `--git-dir`、案件のルートを `--work-tree`、案件の `index` を `GIT_INDEX_FILE` に渡し、次の 2 つだけを実行する。どちらにも `core.excludesFile=/dev/null` を付け、継承した `GIT_*` の環境変数は渡さず、時間は 30 秒までとする。
   - `ls-files -z -- ':(icase).agent'`。出力に `.agent`、`.agent/.local`（ファイル、リンク、サブモジュール）か `.agent/.local/` で始まるパスがあれば追跡ありとする。大文字と小文字は区別しない。出力が上限（256 MiB）を超えた場合も追跡ありとする。
   - `check-ignore --no-index -- <書くフォルダ>/ <その中に書くファイル>`。設計の版では `.agent/.local/work/<作業 ID>/` と、版のフォルダの `handoff.md`、撮影環境では `.agent/.local/plugins/design-bridge/capture/` と、その中の `owner.json`。`core.ignorecase` を true と false にして 2 回実行し、どちらでも両方が除外されているときだけ、除外されているとする（案件の設定はどちらにもできるため）。フォルダだけでは決めない。中の一部だけ除外を取り消した案件（`/.agent/.local/*` と `!/.agent/.local/work/` など）を見落とし、末尾が `/` のパスは、`.gitignore` に空白だけの行か CRLF の空行があるだけで、除外されていると答えるためである。

この git が読むのは、案件の `index`（split index の共有部分を含む）、`info/exclude` の写し、作業ツリーの `.gitignore` と、利用者自身の Git の設定（端末全体の設定を含む）である。案件の Git の設定（`config`、`config.worktree`、include 先）とオブジェクト（`objects`、alternates）は読まない。`core.excludesFile` は案件と利用者のどちらの設定でも使わず、利用者の既定の除外ファイルも読まない（案件の設定で利用者の除外ファイルを差し替えると、利用者の git では除外されなくなるため）。`.agent/.local/` の除外は `.gitignore` か `.git/info/exclude` に書く。利用者の設定の `includeIf` は案件の場所では一致しない（git には一時フォルダの Git ディレクトリを渡すため）。

## 拒否する案件

- `.git`、それが指す Git ディレクトリ、`commondir` が指すフォルダがリンクかジャンクション。`.git` のファイルと `commondir` が 1 行でない、または 4096 バイトを超える
- `.git`・`commondir` の指す先が、案件の中のリンクかジャンクションを経由する（git は `link/..` もリンクの先で解決する）
- 別の端末の場所（共有フォルダやデバイスのパス）を指す `.git` のファイルや `commondir` の値。`/net/`・`/Network/` の下（macOS などは参照するだけでそのホストに接続する）も、そこに触れる前に拒否する（案件自体がその下にある場合の同じホストを除く）。Windows では、ドライブのないパスと、末尾が `.` か空白の名前、ドライブ以外の `:`、予約名（`CON`、`PRN`、`AUX`、`NUL`、`CONIN$`、`CONOUT$`、`COM0`〜`COM9`、`LPT0`〜`LPT9`、上付き数字を含む。拡張子付きも）
- `.git` が Git ディレクトリでない（`HEAD`・`objects`・`refs` がそろっていない）
- `index`、`sharedindex`、`info`、`info/exclude` がリンクである
- `config` がファイルでない（リンクを含む）か 1 MiB を超える。`info/exclude` が 1 MiB、`index` と `sharedindex` が 256 MiB を超える
- `config` の `objectformat` の値が `sha1` でない（SHA-256 のリポジトリ）。git は形式の違う index を読み違えうるため、プラグインがこの値だけを調べる（設定としては使わない）
- `.agent`・`.agent/.local` かその下が追跡されている
- git が `error:` や `fatal:` を出した（sparse index の案件を含む。git は読めない部分を落として終了コード 0 で終わることがある）、30 秒以内に答えない

案件の設定にほかの設定ファイルや別の端末の場所があっても、git が読まないので拒否しない。

## 除外されていない案件

`.agent/.local/` が除外されていないだけなら、続ける。版の確認・保存・照合と、撮影環境の確認の結果に `ignored: false` が付くので、[共通手順](project.md#除外の設定に入っていないとき)に従う。読むだけなら、尋ねずに伝える。書く前には、`.gitignore` に 1 行を足すかを利用者に確かめ、断られても続ける。除外の行は、大文字と小文字も合わせて書く。

## 受け入れる残り

第三者が用意した `.git` では、この判定が利用者の git と食い違いうる。たとえば `index` が 8.3 形式の短い名前（`AGENT~1/.local/x`）で追跡している場合や、案件の設定が `core.worktree` を書き換えている場合である。この確認が守るのは、プラグイン自身の git が案件の設定を読まないことと、プラグインが書き込む場所に限る。利用者の全体の除外ファイルは使わない。また、すでに接続されたネットワークドライブやマウント先（`/net/`・`/Network/` 以外）は区別できない。

## 子プロセスの起動

[check-workspace.mjs](../scripts/setup/check-workspace.mjs) と [git-boundary.mjs](../scripts/git-boundary.mjs) は、Python や git などの子プロセスを `scripts/setup/` や `scripts/` のフォルダから起動する。git には対象の案件を `-C` で渡す（パスの指定が案件を基準になる）。撮影の `launch.mjs` も、確認と Python を自分のフォルダから起動する。Windows で案件内に置かれた実行ファイルが代わりに起動されるのを防ぐためである。
