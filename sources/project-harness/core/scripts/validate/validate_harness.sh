#!/usr/bin/env bash
# project-harness: ハーネス健全性の決定論的検証
#
# authoring-spec.md 節 6 の機械判定可能な項目を検査する。
# harness-init / harness-update の検証フェーズから実行し、結果を報告に含める。
#
# 使い方:
#   bash validate_harness.sh [--host codex|claude|both] [対象リポジトリのルート]
#   対象ルート省略時は cwd。従来の呼び出しは Claude Code の入口を検査する。
#
# 終了コード:
#   0 = 全項目合格
#   1 = 違反あり（検出内容を stdout に出力）
#   2 = 検査不能（対象にハーネスが無い等）
#
# 本スクリプトは検証結果を返すことが目的のため、フックと異なりフェイルオープンしない。

set -u

target=$PWD
host=claude
if [ "${1:-}" = --host ]; then
    [ "$#" -ge 2 ] || exit 2
    host=$2
    shift 2
fi
[ "$#" -le 1 ] || exit 2
if [ "$#" = 1 ]; then
    [ -n "$1" ] && [[ "$1" != -* ]] || exit 2
    target=$1
fi
case "$host" in
    codex) entries=(AGENTS.md) ;;
    claude) entries=(CLAUDE.md) ;;
    both) entries=(AGENTS.md CLAUDE.md) ;;
    *) printf '%s\n' 'Expected --host codex|claude|both' >&2; exit 2 ;;
esac
harness_root="$target/.agent"
refs_root="$harness_root/references"

violations=0
# report はメッセージ中の制御文字（改行・ESC 等）を除去し 1024 バイトで打ち切る。
# ファイル名・frontmatter 値は未信頼入力であり、無加工で転記するとレポートへの偽装行注入経路になるため。
# 端末に見えない文字（C1 制御文字・ゼロ幅・書字方向・異体字セレクタ・タグ文字など）は ? にする。見えないまま読み手のモデルに渡るため。
# 消すと、壊れた UTF-8 の名前では前後のバイトがつながり、見えない文字が新しくできることがある。
# 範囲は project-files.mjs の visible と同じで、UTF-8 のバイト列で書く（一致は tests/harness/hostile.mjs が確かめる）。
unseen=$'s/\xc2[\x80-\x9f\xad]/?/g;s/\xcd\x8f/?/g;s/\xd8[\x80-\x85\x9c]/?/g;s/\xdb\x9d/?/g;s/\xdc\x8f/?/g'
unseen+=$';s/\xe0\xa2[\x90\x91]/?/g;s/\xe0\xa3\xa2/?/g;s/\xe1\x85[\x9f\xa0]/?/g;s/\xe1\x9e[\xb4\xb5]/?/g;s/\xe1\xa0[\x8b-\x8f]/?/g'
unseen+=$';s/\xe2\x80[\x8b-\x8f\xa8-\xae]/?/g;s/\xe2\x81[\xa0-\xaf]/?/g;s/\xe3\x85\xa4/?/g'
unseen+=$';s/\xef\xb8[\x80-\x8f]/?/g;s/\xef\xbb\xbf/?/g;s/\xef\xbe\xa0/?/g;s/\xef\xbf[\xb0-\xbb]/?/g'
unseen+=$';s/\xf0\x91\x82\xbd/?/g;s/\xf0\x91\x83\x8d/?/g;s/\xf0\x93\x90[\xb0-\xbf]/?/g;s/\xf0\x9b\xb2[\xa0-\xa3]/?/g'
unseen+=$';s/\xf0\x9d\x85[\xb3-\xba]/?/g;s/\xf3\xa0[\x80-\xbf][\x80-\xbf]/?/g'
report() { printf '%s' "$1" | LC_ALL=C tr -d '\000-\037\177' | LC_ALL=C sed "$unseen" | cut -b -1024; printf '\n'; }
fail() { report "  NG  $1"; violations=$((violations + 1)); }
pass() { report "  OK  $1"; }

for path in "$target" "$harness_root" "$refs_root" "$harness_root/project.md"; do
    [ ! -L "$path" ] || { report "リンクは検査対象外です: $path"; exit 2; }
done
if [ ! -d "$refs_root" ]; then
    report "ハーネスが見つかりません: $refs_root"
    exit 2
fi

if [ -n "$(find "$refs_root" -type l -print -quit)" ]; then
    report "参照先にリンクがあります。検査を停止します"
    exit 2
fi
report "ハーネス検証: $harness_root"
report ""

# --- 1. .agent/project.md の存在と行数（100 行以内） ---
report "[1] .agent/project.md"
if [ ! -f "$harness_root/project.md" ]; then
    fail ".agent/project.md が存在しない"
else
    lines=$(awk 'END{print NR}' "$harness_root/project.md")
    if [ "$lines" -gt 100 ]; then
        fail ".agent/project.md が 100 行を超過（${lines} 行）。詳細を references/ へ委譲すること"
    else
        pass ".agent/project.md は ${lines} 行（100 行以内）"
    fi
fi

# --- 2. 選択されたルート入口からの到達性 ---
report "[2] 共通索引への参照 ($host)"
for entry in "${entries[@]}"; do
    path="$target/$entry"
    [ ! -L "$path" ] || { report "リンクは検査対象外です: $path"; exit 2; }
    if [ ! -f "$path" ]; then
        fail "ルート $entry が存在しない"
    elif [ "$entry" = AGENTS.md ] && grep -qF '](.agent/project.md)' "$path"; then
        pass "AGENTS.md に共通索引へのリンクがある"
    elif [ "$entry" = CLAUDE.md ] && grep -q '^@\.agent/project\.md[[:space:]]*$' "$path"; then
        pass "CLAUDE.md に共通索引への import がある"
    else
        fail "$entry に .agent/project.md への参照がない"
    fi
done

# --- 3. .sync-state.json が valid JSON ---
report "[3] .sync-state.json"
state_file="$refs_root/.sync-state.json"
if [ ! -f "$state_file" ]; then
    fail ".sync-state.json が存在しない"
elif ! command -v node >/dev/null 2>&1; then
    fail "同期基準の検証には Node.js が必要"
elif problem=$(node "$(dirname "${BASH_SOURCE[0]}")/check-state.mjs" < "$state_file" 2>/dev/null); then
    pass ".sync-state.json の JSON・構成仕様の版・基準 SHA・閾値は妥当"
else
    fail ".sync-state.json の JSON か同期基準が不正、または知らない構成仕様の版${problem:+: $problem}"
fi

# --- 4. frontmatter の必須フィールド（title / sources / updated） ---
report "[4] frontmatter 必須フィールド"
missing_fm=0
while IFS= read -r -d '' doc; do
    base=$(basename "$doc")
    [ "$base" = "README.md" ] && continue
    # frontmatter ブロック（1 つ目と 2 つ目の `---` の間）を抽出する。
    # sources / related が複数エントリでも取りこぼさないよう固定行数では切らない。
    # CRLF 改行でも破綻しないよう行末 CR を除去してから判定する。
    fm=$(awk '{ sub(/\r$/, "") } NR==1 && $0!="---"{exit} /^---$/{c++; if(c==2) exit; next} c==1' "$doc" 2>/dev/null) || continue
    for field in title sources updated; do
        if ! printf '%s\n' "$fm" | grep -q "^${field}:"; then
            fail "frontmatter の ${field} が無い: ${doc#"$target"/}"
            missing_fm=$((missing_fm + 1))
        fi
    done
done < <(find "$refs_root" -name '*.md' -type f -print0)
[ "$missing_fm" -eq 0 ] && pass "全ドキュメントに title / sources / updated がある"

# --- 5. 索引 README.md とファイル実体の一致 ---
report "[5] 索引 README.md とファイル実体の一致"
index_ng=0
while IFS= read -r -d '' dir; do
    idx="$dir/README.md"
    [ -f "$idx" ] || { fail "索引が無い: ${dir#"$target"/}/README.md"; index_ng=$((index_ng + 1)); continue; }
    for f in "$dir"/*.md; do
        [ -e "$f" ] || continue
        name=$(basename "$f")
        [ "$name" = "README.md" ] && continue
        # -- でオプション終端を明示（ファイル名が - 始まりでも grep がオプション解釈しない）
        if ! grep -qF -- "$name" "$idx"; then
            fail "索引に未記載: ${dir#"$target"/}/${name}"
            index_ng=$((index_ng + 1))
        fi
    done
done < <(find "$refs_root" -type d ! -name archive -print0)
[ "$index_ng" -eq 0 ] && pass "各フォルダの索引がファイル実体と一致している"

# --- 6. 未置換プレースホルダ ---
# テンプレート由来のプレースホルダは日本語を含むため文字種を限定しない。
# mermaid の判断ノード記法（`A{条件}`）との誤検知を避けるため、
# フェンス付きコードブロックの内側は検査対象から除外する。
report "[6] 未置換プレースホルダ"
ph_files=""
while IFS= read -r -d '' doc; do
    # フェンス付きコードブロックとインラインコードスパン（`...`）は検査対象から除外する
    hit=$(awk '
        { sub(/\r$/, "") }
        /^[[:space:]]*```/ { fence = !fence; next }
        !fence {
            line = $0
            gsub(/`[^`]*`/, "", line)
            if (line ~ /\{[^{}]+\}/) { print NR; exit }
        }
    ' "$doc" 2>/dev/null)
    [ -n "$hit" ] && ph_files="${ph_files}${doc}:${hit}"$'\n'
done < <(find "$refs_root" -name '*.md' -type f -print0; [ -f "$harness_root/project.md" ] && printf '%s\0' "$harness_root/project.md")

if [ -n "$ph_files" ]; then
    while IFS= read -r entry; do
        [ -n "$entry" ] || continue
        fpath="${entry%:*}"
        fline="${entry##*:}"
        fail "未置換プレースホルダ: ${fpath#"$target"/}（${fline} 行目）"
    done <<< "$ph_files"
else
    pass "未置換プレースホルダなし"
fi

# 画面の検査は screens.mjs に任せる。結果は [9] で示し、[7] では FILE の行（登録済みで読める画面設計書とモック）を使う。
screens=$(node "$(dirname "${BASH_SOURCE[0]}")/../screens.mjs" check --root "$target" --lines 2>/dev/null) || :

# --- 7. 秘匿値パターンの混入 ---
# パターンは authoring-spec.md 節 2 の表と対応させて維持する（表を変更したら本パターンも追随）。
# password/pwd の値部は ASCII 印字 4 文字以上に限定し、「password: 環境変数から取得」等の説明文を誤検出しない。
report "[7] 秘匿値パターン"
# password/pwd は大文字小文字を問わず検出する（DB_PASSWORD= 等の全大文字形を含む。authoring-spec 節 2 の宣言どおり）。
# 値部は「< で始まらない ASCII 印字 4 文字以上」に限定し、<REDACTED> / <設定値> と日本語説明文を誤検出しない。
token_pat='sk-[A-Za-z0-9]{16,}|gh[opusr]_[A-Za-z0-9]{20,}|xox[a-z]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{35}|glpat-[A-Za-z0-9_-]{16,}'
secret_pat='('"$token_pat"'|-----BEGIN [A-Z ]*(PRIVATE KEY|CERTIFICATE|PGP)|[Aa]uthorization:[[:space:]]*(Bearer|Basic)[[:space:]]+[A-Za-z0-9._~+/=-]{8,}|[Pp][Aa][Ss][Ss][Ww][Oo][Rr][Dd][[:space:]]*[:=][[:space:]]*[^<[:space:]][A-Za-z0-9!-~]{3,}|[Pp][Ww][Dd][[:space:]]*[:=][[:space:]]*[^<[:space:]][A-Za-z0-9!-~]{3,})'
sec=$(grep -rlE "$secret_pat" "$refs_root" "$harness_root/project.md" 2>/dev/null || true)
# 登録した画面設計書とモックは、形で分かる鍵とトークンだけを調べる。パスワードや証明書の語は画面の項目名や入力例と重なる。
# 前の文字も見て、埋め込んだ画像（base64）の途中にたまたま現れる並びを除く。
files=$(printf '%s\n' "$screens" | grep $'^FILE\t' | cut -f 2-)
if [ -n "$files" ]; then
    shown=$(cd "$target" && printf '%s\n' "$files" | tr '\n' '\0' |
        xargs -0 grep -lE "(^|[^A-Za-z0-9+/_-])($token_pat|-----BEGIN [A-Z ]*PRIVATE KEY)" -- 2>/dev/null || true)
    [ -n "$shown" ] && sec="${sec:+$sec$'\n'}$shown"
fi
if [ -n "$sec" ]; then
    # ヒアストリングで回す（パイプのサブシェルだと violations 加算が失われるため）。1 ファイル = 1 違反として数える
    while IFS= read -r f; do
        [ -n "$f" ] && fail "秘匿値らしい記述: ${f#"$target"/}（該当記述を除去すること）"
    done <<< "$sec"
else
    pass "秘匿値パターンの混入なし"
fi

# --- 8. status フィールドの妥当値と整合（structure-spec.md 節 5.2 / authoring-spec.md 節 6 項目 10・11） ---
# status は任意フィールド。存在する場合のみ検査する（不在 = implemented 扱いで正常）。
report "[8] status フィールド"
status_ng=0
while IFS= read -r -d '' doc; do
    base=$(basename "$doc")
    [ "$base" = "README.md" ] && continue
    fm=$(awk '{ sub(/\r$/, "") } NR==1 && $0!="---"{exit} /^---$/{c++; if(c==2) exit; next} c==1' "$doc" 2>/dev/null) || continue
    # キー重複は YAML パーサ（末尾優先が多い）と本検査（先頭採用）で解釈が割れるため、それ自体を NG とする
    scount=$(printf '%s\n' "$fm" | grep -c '^status:' || true)
    if [ "$scount" -gt 1 ]; then
        fail "frontmatter の status キーが重複（${scount} 件。1 件に統一すること）: ${doc#"$target"/}"
        status_ng=$((status_ng + 1))
        continue
    fi
    # 値の取得: 行末コメント・前後空白を除去し、YAML として正当なクォート（'draft' / "draft"）は剥がして判定する
    sval=$(printf '%s\n' "$fm" | sed -n 's/^status:[[:space:]]*//p' | head -n 1 | sed 's/[[:space:]]*#.*$//; s/[[:space:]]*$//' | sed "s/^'\(.*\)'$/\1/; s/^\"\(.*\)\"$/\1/")
    [ -z "$sval" ] && continue
    case "$sval" in
        draft|agreed|implemented) ;;
        *)
            # 不正値はレポートへ逐語転記しない（制御文字・埋め込み指示の混入経路になるため、印字可能文字のみ 32 文字まで）
            sval_safe=$(printf '%s' "$sval" | LC_ALL=C tr -cd '[:print:]' | cut -c1-32)
            fail "status の値が不正（draft / agreed / implemented のいずれか）: ${doc#"$target"/}（status: ${sval_safe}）"
            status_ng=$((status_ng + 1))
            continue
            ;;
    esac
    # implemented の定義は「sources 紐付け済み」のため、空の sources との組合せは実装追随の紐付け漏れ。
    # 空の判定は表記ゆれ（[] / [ ] / 行末コメント / 値なしで後続リスト項目なし）を含めて awk で行う
    if [ "$sval" = "implemented" ]; then
        src_state=$(printf '%s\n' "$fm" | awk '
            /^sources:[[:space:]]*\[[[:space:]]*\][[:space:]]*(#.*)?$/ { print "empty"; done = 1; exit }
            /^sources:[[:space:]]*(#.*)?$/ { key = 1; next }
            key == 1 && /^[[:space:]]*$/ { next }
            key == 1 { if ($0 ~ /^[[:space:]]+-[[:space:]]*[^[:space:]]/) print "list"; else print "empty"; done = 1; exit }
            END { if (key == 1 && !done) print "empty" }
        ')
        if [ "$src_state" = "empty" ]; then
            fail "status: implemented だが sources が空（実装追随の紐付け漏れ）: ${doc#"$target"/}"
            status_ng=$((status_ng + 1))
        fi
    fi
done < <(find "$refs_root" -name '*.md' -type f -print0)
[ "$status_ng" -eq 0 ] && pass "status フィールドは妥当（不在 = implemented 扱い）"

# --- 9. 画面の管理（screen-spec.md。画面を登録していない案件には何も求めない） ---
# 判定は harness.mjs の check と同じモジュールに任せる。HEAD がない案件（初回コミット前）でも動く。
report "[9] 画面の管理"
if [ -z "$screens" ]; then
    # 答えがないときだけの扱い。不整合の終了コードには、下の行が付いてくる。
    if [ -e "$refs_root/design/screens.json" ]; then
        fail "画面の台帳を検査できない（Node.js 22 以上が必要）"
    else
        pass "画面の台帳なし"
    fi
fi
while IFS=$'\t' read -r level text; do
    case "$level" in
        NG) fail "$text" ;;
        OK) pass "$text" ;;
        FILE) ;;
        ?*) report "  --  $text" ;;
    esac
done <<< "$screens"

report ""
if [ "$violations" -eq 0 ]; then
    report "検証結果: 全項目合格"
    exit 0
fi
report "検証結果: ${violations} 件の違反を検出"
exit 1
