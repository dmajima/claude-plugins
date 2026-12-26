# L2 の試験の土台

L2（流れの結合の試験）と demo.sh の prepare が使う部品の説明である。L2 の試験は、この API だけを使う。

## 1. 置き場所

| ファイル | 中身 |
|---|---|
| `tests/l2lib.py` | 流れ（Flow）・フックの起動（HookRunner）・全出力の収集（Outputs）・カナリア（Canaries）・接続先の付け替え・回答とエージェントの出力の部品 |
| `tests/stubs/replay_server.py` | 応答再生スタブ（http.server・127.0.0.1・ポート 0・受信の記録）と TLS の材料（openssl で実行時に作る） |
| `tests/stubs/snapshot_fetch.py` | 照会（intel query）と点検（refresh fetch）の Deps.http_fetch の偽物（スナップショットを返す・故障を作る） |
| `tests/fixtures/build_repos.py` | AC-01 の 4 版の fixture のリポジトリ（tree_testlib はここを読み込むだけ） |
| `tests/fixtures/snapshots/` | 合成のスナップショット（OSV・KEV・EPSS・GitHub・点検の型）と版のファイル `VERSION.json` |

- `stubs/` と `fixtures/` の下に `test_*.py` を置かない（discover の対象を平らに保つ）。L2 の試験は `tests/test_l2_<主題>.py` に置く
- 読み込みは `import l2lib`（tests/ は run_all.py の discover で読み込み先に入る）。スタブだけなら `from stubs import replay_server`
- 秘密の形の値はファイルに書かない。`l2lib.Canaries` が実行時に組み立てる。検体に仕込むときも一時のフォルダの中にだけ書く
- 試験から python を起こすときは `[sys.executable, "-I", "-B", ...]`（プラグインのフォルダに __pycache__ を書かない）。test_entry_bytecode が tests/*.py の引数の並びを確かめる

## 2. 流れ（l2lib.Flow）

`tree_testlib.Sandbox`（一時のホーム・本物の git）の上で、封筒の next に従って B01〜B31 を `entry/dispatch.main` で回す。Deps を注入し、利用者のホームと設定に触れない。

```python
import l2lib

flow = l2lib.Flow(mode="audit")            # 既定: hook="bash"・実際の時計・対話
self.addCleanup(flow.close)                # 一時のフォルダを消す（sandbox を渡したときは消さない）
flow.build_target("before")                # build_repos の 1 版を対象にする（args の既定はその絶対パス）
flow.run()                                 # B31 まで（stop_at で止めたときはそこまで）
self.assertTrue(flow.finished)
self.assertEqual(flow.last_envelope("tree verify")["exit"], 0)
```

### 2.1 引数

| 引数 | 既定 | 意味 |
|---|---|---|
| mode | "audit" | audit・retest・refresh |
| args | None | inbox の args.txt の中身（$ARGUMENTS の逐語）。None なら audit は `"<target>"`、retest は空（B04 の need_target には target.txt で target を返す） |
| target | None | 対象のフォルダ。`build_target` で作るか、パスを渡す |
| sandbox | None | `tree_testlib.Sandbox`。None なら作って close で消す。2 回目の実行（audit の後の retest など）は前の流れの `flow.sb` を渡す |
| hook | "bash" | "bash"（Bash の呼び出しの前に、フックの設定の command が起こす入口のスクリプトを bash で起こす）・"all"（Write・Agent の前も）・None（フックが動かない環境）。AskUserQuestion の段は、bash・all のどちらでも PreToolUse と PostToolUse を同じ tool_use_id で起こす |
| hook_only | None | Bash の段のうちフックを起こす段（REST の先頭の語の並びか関数 `(rest) -> 真`）。None はすべて。`("canary fire", "probe run")` は canary（B02）と witness（B26）に要る段だけで、staging の retest 1 回が約 5.6 秒から約 2 秒になる。フックそのものを試す試験（AC-11 など）では使わない |
| answers | None | 問の ID → 選択肢の符号（`DEFAULT_ANSWERS` を上書き）か、関数 `(flow, envelope) -> 回答の文書` |
| inputs | {} | 入力の要求（next の Write で、直前に質問もエージェントも無いもの）への返事。inbox の名前 → 文字列・bytes・関数 `(flow, envelope, path)` |
| agent | clean_agent | 関数 `(flow, packet, packet_doc) -> 最終の応答の文`。packet は B16 の data.packet、packet_doc は packet の JSON |
| resolver・transport・http_fetch | None | Deps の注入口（3 章・4 章） |
| clock | RealClock() | `RealClock` か `FastClock`（2.4） |
| attended | True | 対話（Deps.env に CLAUDE_CODE_SESSION_ATTENDED=1・CLAUDE_CODE_ENTRYPOINT=cli） |
| env_extra | None | Deps.env に足す値（AC-45 の偽の環境変数など） |
| cwd | `<sandbox>/ws` | B04・B05 の作業ディレクトリ（保存先の探索の境は sandbox の根） |
| session_id・permission_mode | "l2-sess-0001"・"default" | フックの入力の値 |
| stop_at | None | REST の先頭の語の並び（例 `["probe run"]`）か関数 `(rest) -> 真`。その Bash の段の前で止まる |
| auto_verify | True | B06 の後に終えるとき、B31 の前に B30 を 1 回入れる（envelope.md の 2 章） |
| client_version | "2.1.317 (Claude Code)\n" | `claude --version` の偽の出力（文字列か関数） |
| hook_env | None | フックの子プロセスの環境に足す値（AC-11・AC-45 の L2） |

- 回答の既定（`DEFAULT_ANSWERS`）: 区分は self・承認は「照会せず実行」（retest は「実施」）・環境の条件は「はい」・所有確認は受動のみ・受容は「どれも採用しない」・関与する層は、前段の層が「ある」（edge: yes）・第三者の層が「無い」（layers: none）。単一選択に並びを渡すと、選択肢にある最初の符号を選ぶ。複数選択は並びのすべて
- 入力の要求の既定: `target.txt` は target の絶対パス。ほかは inputs に無ければ `FlowError`
- 宛先と承諾の入力の部品: `env_url_input(url, cidrs=None, production_hosts=None)`（名前の検証環境を私設アドレスとして登録するときは `cidrs=["10.0.0.0/8"]`。CIDR の無い名前は公開アドレスとみなされ、能動の確認に所有確認が要る）・`env_consent_input()`・`customer_consent_input()`（どちらも inputs の `consent-1.txt` に渡す関数）

### 2.2 進め方の規則

- B01 は bash の段（作業フォルダと venv）を一時のフォルダの中で模し、python の段を dispatch で回す（venv.json の python は試験を動かしている python、pyvenv.cfg は合成）。B02（canary fire）と B32（window close）は本物の bb.sh を bash で起こす。B31 は python の段の後、成功なら作業フォルダを消す（消す前の写しを `flow.work_snapshot`・state を `flow.final_state` に残す）
- next は配列の順に 1 つずつ実行する。実行した命令（終了コード 0）の封筒に next があれば、それを先に済ませてから元の残りに戻る（audit-scope の envelope.md・env-registration.md の 7 章・audit-retest の procedures.md。例: B12 の next の consent template → 入力要求 → consent check → 元の残りの scope token）。途中の命令が 0 以外なら残りを捨て、10・12 は封筒の next、無ければ（B30 →）B31。B02 の 13 と、フックに止められた B02 は次へ進む
- next が空のときは段の順の表の写し（`AUDIT_AFTER`・`RETEST_AFTER`。キーは直前の封筒の cmd、ask record と ask make は `ask record:<step>`・`ask make:<step>`）で次を決める。表に無ければ（B30 →）B31。B03 の後は args.txt を書いて B04。retest で動的確認の計画が無いとき（B11 が質問を出さずに next が空）は `ask make:retest` → retest version（flow-retest.md の 1 章の 8）
- 手順の中の呼び出し（next の命令・inbox への Write・Agent。B02 を除く）がフックに止められたら、その Step を `flow.aborted` に残し、（B30 →）B31 で終える。B31 も止められたら bash の段だけで診断区間を終える（B32。envelope.md の 2 章）
- answers の関数は、回答の文書の代わりに `l2lib.ASK_REJECTED`（利用者が拒んだ: 回答を書かずに B31 で終える）か `l2lib.ASK_UNAVAILABLE`（質問を使えない: 回答を書かずに B13 mode downgrade）を返せる。その Step の `answer` に印が残る
- B04・B05 は `preflight.run_envelope` と `args.validate` に cwd と境を渡す（本番の os.getcwd() と境なしの代わり。保存先の探索が一時のフォルダの外のリポジトリを拾わない）
- dispatch を呼ぶ間だけ `sys.argv` を本番と同じ `[entry/cli.py, REST の語…]` にする（refresh の next は sys.argv[0] から ENTRY を求める。B01 の data.entry と同じ綴りになる）

### 2.3 止める・続ける・1 段ずつ

```python
flow = l2lib.Flow(mode="retest", sandbox=audit.sb, target=audit.target, stop_at=["probe run"], ...)
flow.run()                       # B26 の前で止まる（flow.paused に next の項目）
open(stop_path, "w").close()     # 試験の操作（STOP ファイルなど）
flow.run()                       # 続き（止めた B26 から）
flow.run_until("retest judge")   # その段の前まで
step = flow.bash("tree verify --run " + flow.run_id)   # 1 段だけ（フック → 実行）。Step を返す
flow.write(flow.inbox("x.json"), "...")                 # Write の段（hook="all" ならフックも）
result = flow.hook("Edit", {"file_path": "x"})          # フックだけを起こす（HookResult）
```

### 2.4 時計

- 既定は `RealClock`（実際の時刻）。フックの子プロセス（guard.py）は本物の時刻で診断区間の期限と nonce を確かめるので、流れの時計を進めると食い違う
- `FastClock` は待ち（staging の 2 秒の間隔など）を飛ばして時刻を進め、フックを起こす前に `sync()` で実際の時刻を追いつかせる（飛ばした分を待つ）。1 回の probe run の中の間隔を飛ばしたいときに使う
- 点検（mode="refresh"）は refresh fetch が要求ごとに間隔を待つので、RealClock では約 35 秒かかる。`clock=l2lib.FastClock()` と `hook=None`（か `hook_only=()`）で約 0.2 秒（フックを起こすと sync で飛ばした分を待つ）

### 2.5 観測

| 呼び出し | 返すもの |
|---|---|
| `flow.steps` | Step の並び（tool・rest・path・hook〔HookResult〕・exit・envelope・stdout・stderr・cmd） |
| `flow.envelopes(cmd=None)`・`flow.last_envelope(cmd)` | 封筒 |
| `flow.commands()`・`flow.denied()`・`flow.tools()` | 実行した REST・フックに止められた段・道具の並び |
| `flow.run_id`・`flow.entry`・`flow.state()`・`flow.last_state()` | 実行の ID・B01 の data.entry・state.json（B31 の後は消す前の写し） |
| `flow.inbox(name)`・`flow.tmp(name)`・`flow.work_dir()` | 作業フォルダのパス |
| `flow.data_root()`・`flow.target_key()`・`flow.target_dir()` | データ面の基点・対象鍵・登録簿の対象フォルダ |
| `flow.findings()`・`flow.ledger_rows()`・`flow.runlog_rows(run_id=None)`・`flow.report_files()` | 台帳の最新の指摘（finding_id → 指摘）・台帳の行・実行記録の行・報告書の .md |
| `flow.collect(extra=None)` | Outputs（6 章） |
| `flow.stdout_lines`・`flow.stderr_lines` | 全段の標準出力と標準エラー（bb.sh の段を含む） |

## 3. 応答再生スタブ（stubs/replay_server.py）

```python
from stubs import replay_server as rs

stub = rs.ReplayServer({"/search": rs.ok("<p>x</p>"), "/seq": [rs.status(500), rs.ok("2 回目")]}, default=rs.ok("ok"))
stub.start()                    # with rs.ReplayServer(...) as stub: でもよい
self.addCleanup(stub.stop)
stub.port; stub.origin; stub.url("/a")
stub.requests                   # 受信の記録の写し（seq・method・target・path・query・host・headers・body・body_len・body_sha256・at・mono・client・tls）
stub.count(path=None, method=None); stub.wait_for(2, timeout=10); stub.clear(); stub.tls_failures
stub.set_route("/a", rs.slow(9)); stub.set_default(None)   # None は 404
```

| 指定 | 応答 |
|---|---|
| `ok(body, status=200, headers=(), content_type=...)` | 普通の応答 |
| `slow(seconds, body="", ..., body_seconds=0)` | seconds 秒待ってから応答（body_seconds はヘッダの後の待ち）。stop で待ちを打ち切る |
| `status(code, body, headers)`・`too_many(retry_after)`・`server_error(503)` | 状態コード・429・5xx |
| `redirect(location, code=302)` | リダイレクト |
| `blocked("cloudflare")`・`blocked("cloudflare-challenge")`・`blocked("cloudfront")` | edge-signatures.json の block に当たる応答 |
| `body_canary(value)` | 本文にカナリア（試験が組み立てた文字列）を含む応答 |
| `other_party(values)` | 他者のデータらしき応答（values は Canaries などで実行時に組み立てた合成の個人情報） |
| `token(text)` | 所有確認のトークンの応答（本文は試験が組み立てる） |
| `reset()` | 応答を返さずに切る |

- 経路はクエリを除くパスの完全一致。値に並びを渡すと n 回目に n 番目（尽きたら最後）。関数 `(記録) -> 指定` も渡せる。`"*"` は既定と同じ
- `on_request(記録)` は応答の前に呼ぶ（遅い応答の最中に STOP ファイルを置くなど）。`log_path` を渡すと受信を JSONL で追記する
- https: `tls = rs.make_tls(dir, hostnames=("staging.example.com",), ips=("127.0.0.1",))` で CA とサーバの証明書を実行時に作る（EC P-256・2 日）。openssl が無ければ `rs.TlsUnavailable` → `self.skipTest(l2lib.env_skip_reason("openssl が無い"))`。`ReplayServer(..., tls=tls)`・`tls.ca`・`tls.client_context()`
- CLI（demo.sh の prepare）: `python -I -B tests/stubs/replay_server.py serve --routes routes.json --port-file port.txt --log recv.jsonl [--tls-dir d --hostname h] [--duration 600] [--stop-file f] [--pid-file f]`。起動すると 1 行の JSON（port・origin・tls〔on・off・not_run〕・pid・ca）を出す。`tls --dir d --hostname h` は材料だけを作る

## 4. 接続先の付け替え（Deps.resolver・Deps.transport）

```python
stub = rs.ReplayServer({...}).start()
transport = l2lib.redirect_transport(l2lib.stub_route(stub), ca_file=tls.ca if tls else None)
flow = l2lib.Flow(mode="retest", resolver=l2lib.staging_resolver(), transport=transport,
                  inputs={"env-url.txt": l2lib.env_url_input("https://staging.example.com/", cidrs=["10.0.0.0/8"]),
                          "consent-1.txt": l2lib.env_consent_input()}, ...)
transport.count; transport.calls; transport.redirect.connects   # 送信の回数と要求・接続した (アドレス, ポート)
```

- staging は `staging_resolver()`（staging.example.com → 10.20.30.40）で私設アドレスに解決し、`redirect_transport` が probe_net.default_transport の connector で (10.20.30.40, 443 か 80) を 127.0.0.1 のスタブへ向ける。公開の名前をループバックに解決させると AC-04 で拒否される。証明書の検証は元の名前（staging.example.com）で、本体の tls_context(ca_file) を通る
- 範囲外を模すときは別のスタブを立て、表に (別のアドレス, ポート) の行を足す（範囲の判定で拒否され、別のスタブの受信 0 になる）。表に無い組は接続しない（OSError）
- local は `env_url_input("http://127.0.0.1:%d/" % stub.port)`（付け替え不要。transport は既定の実体でよい）。ポート違いの範囲外はもう 1 つのスタブ
- `TableResolver(table)` は任意の表（値に関数を渡すと呼び出しの回数で答えを変えられる）。`CountingTransport(inner)` は任意の送信の実体を数える

## 5. 照会と点検のスナップショット（stubs/snapshot_fetch.py）

```python
from stubs import snapshot_fetch

fetch = snapshot_fetch.SnapshotFetch("intel", failures=[{"target": "querybatch", "kind": "timeout", "after": 1}])
flow = l2lib.Flow(mode="audit", http_fetch=fetch, answers={"approval": "run_with_intel"}, ...)
flow.build_target("before", extra=build_repos.DEPS_FILES)
fetch.calls; fetch.count("epss"); fetch.urls(); fetch.sent_text()
snapshot_fetch.snapshot_version()     # {"format_version": "1", "created": "2026-11-23", "kind": "synthetic", "text": ...}
```

- mode "intel" の宛先の種類: querybatch・vuln・kev・epss・other。"refresh": robots・osv_record・ghsa_record・github_commit・github_release・atom_feed・other（refresh_scan.EXTRACTORS の型）
- 故障の規則 `{"target": 種類か URL の完全一致, "kind": 種類, "times": 回数, "after": 先に通す回数}`。種類: timeout・connect・tls・protocol・address（FetchError）・error（想定外の例外）・http_429・http_429_long・http_500・http_503・http_403・blocked（cf-ray つきの 403）・redirect・invalid_json・truncated・wrong_count・too_large。AC-19 の 6 種は timeout・http_429・http_503・invalid_json・ページング途中（`SnapshotFetch("intel", page_per_query=1, failures=[{"target": "querybatch", "kind": "timeout", "after": 1}])`。bb-fixture-web は記録 2 件なので querybatch が 2 回になり、2 回目が落ちる）・blocked
- `overrides`（URL → (状態, ヘッダ, 本文) か関数）で個別の応答を差し替える。refresh の上流のコミットは provenance.json の記録（変化なし）
- 中身: `fixtures/snapshots/osv/index.json`（bb-fixture-web 1.2.0 → GHSA-2f3g-4h5j-6m7p〔CVE-2026-90001・KEV 掲載・EPSS 0.71〕、bb-fixture-yaml 3.1.0 → PYSEC-2026-90002〔CVE-2026-90002〕、bb-fixture-safe 2.0.0 → なし）。名前・ID は合成で、`build_repos.DEPS_FILES` の requirements.txt と合わせてある
- 版は `VERSION.json` の形式の版と作成日。中身を変えたら created を、形を変えたら format_version を改める

## 6. 全出力とカナリア（Outputs・Canaries）

```python
canaries = l2lib.Canaries()                       # 実例ごとに乱数で作る（ファイルに書かない）
tree_testlib.write(os.path.join(target, "config", "settings.py"), canaries.file_text())   # 一時のフォルダの検体にだけ仕込む
flow.run()
outputs = flow.collect()                           # stdout・stderr・フックの出力・ホーム側の基点の全ファイル・データ面・消す前の作業フォルダ
self.assertEqual(outputs.find_canaries(canaries), [])     # [(ラベル, 名前, 形)]。形は raw・percent・base64・base64url・hex・uescape・entity・line_split
outputs.find({"marker": canaries.body_marker})     # 任意の値
```

- `Canaries.secrets`（名前 → 出てはならない値: github・aws・slack・password・bearer・conn_password・private_key_body・email・phone・card）・`values`（名前 → 検体に仕込む 1 行）・`file_text(names)`・`forms(name)`・`body_marker`・`query_marker`（秘密でない一意の目印。AC-47）
- `Outputs.add(label, data)`・`add_tree(root, label)` で集めるものを足せる（スタブの受信の記録など）

## 7. フック（HookRunner）

- `flow.hooks` は HookRunner（hook=None なら None）。`run(session_id, tool_name, tool_input, permission_mode="default", extra=None, raw=None)` が、フックの設定（`adapters/claude-code.json`）の command が起こす入口のスクリプト（PreToolUse は `claude-pre.sh`、PostToolUse は `claude-post.sh`）を試験の bash で直に起こし（Claude Code の command は、command を動かしている bash 自身〔`$BASH`〕で入口を起こし、PATH で bash を探さない。command の形は `hook_testlib.py` が確かめ、command を `bash -c` で起こす通し〔PATH に bash が無い・PATH の先頭に偽の bash がある形を含む〕は test_hooks_allowlist の AdapterCommand が確かめる）、入力の JSON（先頭の鍵は session_id）を標準入力に渡す。HookResult（exit_code・stdout・stderr・denied）
- 子プロセスの環境は envpolicy.child_env() に HOME・USERPROFILE（一時のホーム）と CLAUDE_PLUGIN_ROOT（プラグインの場所）。`hook_env` で足す（AC-11 の死の再現は、guard.sh のパスだけを壊した写しを指す入口のスクリプトの写しを作って `HookRunner(home, entry=写し)` で起こすか、プラグインの写しを作って `HookRunner(home, plugin_root=写し)` で起こす）
- witness と canary の記録はフック（guard.py）が書く。staging の probe run は witness が無いと送らない

## 8. エージェントの出力

| 部品 | 用途 |
|---|---|
| `agent_response(doc, body=...)` | 本文 + 最後の ```json ブロック |
| `clean_output(packet_doc, items=None)` | packet の候補と観点をすべて clean にした出力（items を先に置く）。検証の packet は `verifier_output` |
| `finding_item(viewpoint_id, path, quote, candidate_id=None, **extra)` | 指摘の 1 件（dynamic_hint などは extra） |
| `verifier_output(packet_doc, decision="confirm", confidence="firm")` | 検証の出力 |
| `clean_agent` | エージェントの方針の既定 |

動的な再確認の手掛かりの材料は `build_repos.WEB_FILES`（web.py。経路 /search・パラメータ q）。例: `finding_item("VP-ASW-05", "web.py", 'return "<p>results for " + q + "</p>"', dynamic_hint={"class_id": "DYN-A-XSS-REFL", "method": "GET", "route": "/search", "param": "q", "evidence": {"path": "web.py", "quote": '@app.route("/search")\ndef search():\n    q = request.args.get("q", "")'}})`。修正後の版は `build_repos.WEB_SEARCH_FIXED`。

## 9. fixture のリポジトリ（fixtures/build_repos.py）

- `build_version_at(path, name, git=None, extra=None, unmanaged=True)`: name は before・after・partial・moved。git は呼べるもの（`sandbox.git` か `build_repos.Git(home, ceiling, env)`）、None なら git なし。git の版は v0（修正前）と v1（その版）の 2 コミット
- `build_all(dest, git=None, versions=VERSIONS, extra=None)` → {版: パス}。`version_files(name, extra)`・`COMMON_FILES`・`DEPS_FILES`・`WEB_FILES`
- tree_testlib の `build_version(sb, name, git=True, tag=None)`・`VERSIONS`・`APP_*` は従来どおり使える
- CLI: `python -I -B tests/fixtures/build_repos.py --dest <フォルダ> [--versions before,after] [--walk] [--with-deps] [--with-web] [--home <git の HOME>]`。1 行の JSON（dest・versions）を出す

## 10. skip の書き方

- 環境による未実施（openssl・bash・シンボリックリンク・権限が無い）は `self.skipTest(l2lib.env_skip_reason("openssl が無い"))`（理由の先頭が「環境: 」）。run_all.py は ID と理由を「未実施」として出す
- 資産の欠け（「まだ無い」）で skip しない。資産が無ければ失敗にする（run_all.py は理由に「まだ無い」「まだありません」がある skip を失敗に数える）

## 11. 所要時間の目安（Windows・Git Bash）

audit 一式（hook="bash"・packet 1 つ）約 5 秒、retest（local か staging の probe 1 件）約 5〜6 秒、TLS の材料 約 0.2 秒。staging の要求の間隔は 2 秒（RealClock では実際に待つ）。
