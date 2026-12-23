# ADR-035　Claude Code のフックで、起動した bash 自身（`"$BASH"`）から入口を起こす例外

| 項目 | 内容 |
|------|------|
| 背景 | 同梱のフックの command は、両ホストとも `bash "<ルート変数>/references/scripts/hooks/<名前>.sh"` の 1 つの形に限っていた（[検査](../scripts/native/check.mjs)）。この形では、Claude Code が起こした外側の bash が PATH で `bash` を探して入口を起こす。anaguma 0.1.0 のセキュリティのレビューが Medium を 2 件出した。(1) PATH に作業ディレクトリを指す項目（`.`・相対の項目・作業ディレクトリの下の項目。例 `./node_modules/.bin`）があると、開いたリポジトリに置かれた `bash` が、プラグインが有効なすべてのセッションのすべての道具の呼び出しで、許可の確認より前に動き得る（CWE-427）。(2) Windows で外側の bash が Git の包みでないと、PATH の `bash` が WSL の `C:\Windows\System32\bash.exe` に当たり、フックが入口を起こせずに素通りし得る（再開したセッションの守りが戻らない） |
| 決定 | Claude Code の設定で `shell` が `bash` のときに限り、`"$BASH" "${CLAUDE_PLUGIN_ROOT}/references/scripts/hooks/<名前>.sh"` も認める。綴りは厳密に 1 つ（`$BASH` を二重引用符で囲み、空白 1 つ、引数なし）。`${BASH}`・引用なしの `$BASH`・前置きの選択肢（`-p` など）・後ろの引数・Codex のルート変数との組み合わせは認めない。`$BASH` は bash が自分の実行ファイルの絶対の綴りを入れる変数で、Claude Code が起こした外側の bash 自身を指すので、PATH を探さない。Codex の command は今の形だけのまま（Windows の Codex はフックを PowerShell で起こすので `$BASH` が無い） |
| 結果 | (1) 外側の bash が入口を直接起こすので PATH の探索がなくなり、背景の 2 件が閉じる。(2) 外側が bash でない（`$BASH` が空）ときは command が起動できずに 127 などで終わり、フックは素通りになる。今の「PATH に bash が無い」ときと同じ扱いで、守りのフックは自分の確かめ（自己確認の呼び出しなど）で見つける。(3) ほかのプラグインのフックは変えない。許可の確認より前に止める守りのフックでは、この形を勧める。今の `bash` の形も引き続き認める。(4) 検査（check.mjs と extension-review の自動検査）・hook-toolkit の文書・ホスト別の表記・レビューのチェックリストを同じ形に合わせた |
| 適用範囲 | Claude Code 用のフックの設定（`adapters/claude-code.json` と既存の `hooks/hooks.json`）。Codex 用の設定は対象外 |
| 代替案 | (1) 今の形のまま、利用者の PATH の不備として文書で知らせる → 確認なしに全セッションに及ぶので不採用。(2) 入口のスクリプトで PATH を確かめて止める → 置かれた bash が入口より先に動くので確かめが間に合わず、不採用。(3) Codex にも同じ形を認める → Windows の Codex で動かないので不採用 |
