#!/usr/bin/env bash
# Walk through the ledger in a temporary folder. No network. Needs bash, git and Node.js 24+.
# It runs the scripts of the built package, because the shared parts are missing in the sources. LEDGER names another ledger.mjs.
set -euo pipefail
ledger="${LEDGER:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../../../.." && pwd)/distributions/claude-code/investigation/scripts/ledger.mjs}"
root=$(mktemp -d); empty=$(mktemp -d)
trap 'rm -rf "$root" "$empty"' EXIT
command -v cygpath >/dev/null && { root=$(cygpath -m "$root"); empty=$(cygpath -m "$empty"); ledger=$(cygpath -m "$ledger"); }
git_() { git -C "$root" -c core.autocrlf=false -c user.name=demo -c user.email=demo@example.invalid "$@"; }
step() { printf '\n== %s\n' "$1"; }
run() { node "$ledger" "$@" --root "$root"; }

mkdir -p "$root/src" "$root/docs"
cat > "$root/src/Shipping.cs" <<'CS'
class Shipping {
  decimal Fee(decimal total, bool isMember) {
    var limit = config.GetDecimal("Shipping.FreeLimit", 5000m);
    if (isMember) return 0m;
    return total >= limit ? 0m : 550m;
  }
}
CS
printf '<add key="Shipping.FreeLimit" value="8000" />\n' > "$root/web.config"
printf '送料は 5,000 円以上で無料。\n' > "$root/docs/spec.md"
git_ init -q -b main && git_ add -A && git_ commit -qm "初回"

step '1. 始める。記録は Git の差分に出ない'
out=$(run start --topic demo); echo "$out" | head -1
echo "git status: [$(git_ status --porcelain)]"
task=${out#task }; task=${task%%$'\n'*}
notes="$root/.agent/.local/work/$task/workspace"

step '2. 行のずれた引用は受け付けない'
cat > "$notes/bad.json" <<'JSON'
{ "evidence": [{ "id": "E1", "path": "src/Shipping.cs", "lines": "1-2", "expect": "FreeLimit", "fact": "基準額を読む" }] }
JSON
run add --task "$task" --notes workspace/bad.json && exit 1

step '3. 根拠、検索、主張を足す'
cat > "$notes/notes-01.json" <<'JSON'
{ "title": "送料無料の条件", "request": "送料無料になる条件を調べて",
  "questions": [{ "id": "Q1", "type": "explain", "text": "送料が無料になる条件は何か", "answer": "C3", "checks": [{ "id": "K1", "text": "基準額を上書きする設定があるか", "by": ["C2"] }] }],
  "evidence": [
    { "id": "E1", "path": "src/Shipping.cs", "lines": "3-5", "expect": "isMember", "fact": "会員は 0 円。それ以外は基準額以上なら 0 円" },
    { "id": "E2", "path": "web.config", "lines": "1", "expect": "8000", "fact": "基準額の設定は 8000" },
    { "id": "E3", "path": "docs/spec.md", "lines": "1", "expect": "5,000", "fact": "仕様書では 5,000 円" }],
  "claims": [
    { "id": "C1", "q": "Q1", "text": "会員は常に無料。非会員は合計が基準額以上なら無料", "supports": ["E1"] },
    { "id": "C2", "q": "Q1", "text": "基準額は設定で 8,000 円に上書きされている", "supports": ["E1", "E2"] },
    { "id": "C3", "q": "Q1", "text": "送料が無料になるのは、合計が 8,000 円以上のときだけ", "supports": ["C1", "C2"] },
    { "id": "C4", "q": "Q1", "role": "documented", "text": "仕様書には 5,000 円と書かれていて、設定と食い違う", "supports": ["E3"] }],
  "scans": [{ "id": "S1", "q": "Q1", "find": "Shipping.FreeLimit" }],
  "sort": [{ "q": "Q1", "match": "web.config", "as": "in", "label": "定義" }, { "q": "Q1", "match": "src/Shipping.cs:3", "as": "in", "label": "参照" }] }
JSON
run add --task "$task" --notes workspace/notes-01.json

step '4. 反証の依頼書を作り、返った判定を取り込む（判定は見本）'
run brief --task "$task" --for claim-refuter
cat > "$notes/review-B1.json" <<'JSON'
{ "reviews": [
  { "brief": "B1", "target": "C1", "verdict": "upheld", "tried": ["ほかの return を探した", "基準額ちょうどを確かめた"], "opened": ["src/Shipping.cs:1-7"], "counter": [] },
  { "brief": "B1", "target": "C2", "verdict": "upheld", "tried": ["ほかの設定ファイルを探した", "読み込みの順を見た"], "opened": ["web.config:1"], "counter": [] },
  { "brief": "B1", "target": "C3", "verdict": "weakened", "tried": ["「だけ」の例外を探した"], "opened": ["src/Shipping.cs:1-7"], "counter": [], "note": "会員は、合計にかかわらず無料。言えるのは「非会員は 8,000 円以上で無料」まで" }] }
JSON
run add --task "$task" --notes workspace/review-B1.json

step '5. 言い過ぎと判定された主張は、書き直して、もう一度反証を受ける'
cat > "$notes/notes-02.json" <<'JSON'
{ "questions": [{ "id": "Q1", "answer": "C5" }],
  "claims": [{ "id": "C5", "q": "Q1", "replaces": "C3", "text": "会員は常に送料無料。非会員は合計 8,000 円以上で無料", "supports": ["C1", "C2"] }] }
JSON
run add --task "$task" --notes workspace/notes-02.json
run brief --task "$task" --for claim-refuter
cat > "$notes/review-B2.json" <<'JSON'
{ "reviews": [{ "brief": "B2", "target": "C5", "verdict": "upheld", "tried": ["C1 と C2 から言えるかを見た", "例外の条件を探した"], "opened": ["src/Shipping.cs:1-7", "web.config:1"], "counter": [] }] }
JSON
run add --task "$task" --notes workspace/review-B2.json

step '6. 支持されたあとに根拠を差し替えることはできない'
cat > "$notes/swap.json" <<'JSON'
{ "evidence": [{ "id": "E2", "path": "docs/spec.md", "lines": "1", "expect": "5,000", "fact": "差し替え" }] }
JSON
run add --task "$task" --notes workspace/swap.json && exit 1

step '7. 報告書（結論の部分）'
run report --task "$task"
sed -n '/^## 結論/,/^確度の読み方/p' "$root/.agent/.local/work/$task/report.md"

step '8. コードが変わったあとの再検証。何が変わったかは、コミットの前でも見える'
printf '<add key="Shipping.FreeLimit" value="10000" />\n' > "$root/web.config"
{ echo '// moved down by one line'; cat "$root/src/Shipping.cs"; } > "$notes/moved.cs" && mv "$notes/moved.cs" "$root/src/Shipping.cs"
run recheck --task "$task"
run history --task "$task" --since E2

step '9. 報告書は、調べた時点の記録として残る'
run report --task "$task" && exit 1

step '10. 設定の値の中だけにある名前も見つける（値は出さない）'
printf 'PAYMENT_PROVIDER=stripe-legacy\n' > "$root/.env.production"
out=$(run start --topic unused); task=${out#task }; task=${task%%$'\n'*}
cat > "$root/.agent/.local/work/$task/workspace/notes-01.json" <<'JSON'
{ "title": "stripe-legacy の使用箇所", "request": "stripe-legacy はもう使われていない？",
  "questions": [{ "id": "Q1", "type": "impact", "text": "stripe-legacy は使われているか", "answer": "C1" }],
  "scans": [{ "id": "S1", "q": "Q1", "find": "stripe-legacy" }, { "id": "S2", "q": "Q1", "find": "stripe_legacy" }],
  "sort": [{ "q": "Q1", "match": ".env.production", "as": "in", "label": "設定の値" }],
  "claims": [{ "id": "C1", "q": "Q1", "role": "absent", "text": "stripe-legacy は使われていない", "supports": ["S1", "S2"] }] }
JSON
run add --task "$task" --notes workspace/notes-01.json
run show --task "$task" --q Q1 --state in

step '11. 手元にない対象は、空のフォルダから複製して調べる（ここでは、上のフォルダをサーバーの代わりに使う）'
git_ checkout -q -- . && git_ remote add origin https://github.com/example-org/shop.git && git_ update-ref refs/remotes/origin/main HEAD
root_=$root; root=$empty
out=$(run start --topic shop --from "$root_"); echo "$out" | grep -E '^(target|base)'; task=${out#task }; task=${task%%$'\n'*}
cat > "$root/.agent/.local/work/$task/workspace/notes-01.json" <<'JSON'
{ "title": "送料無料の基準額", "request": "基準額はどこで決まる？",
  "questions": [{ "id": "Q1", "type": "explain", "text": "基準額はどこで決まるか", "answer": "C1" }],
  "evidence": [{ "id": "E1", "path": "web.config", "lines": "1", "expect": "8000", "fact": "基準額の設定は 8000" }],
  "claims": [{ "id": "C1", "q": "Q1", "text": "基準額は web.config の 8,000 円", "supports": ["E1"] }] }
JSON
run add --task "$task" --notes workspace/notes-01.json
run report --task "$task"
root=$root_
