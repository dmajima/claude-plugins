#!/usr/bin/env bash
# ailead スキルの構造検証を自動デモする再現可能スクリプト (Bash 版)
#
# Claude Code と Codex の共通資料、スクリプト、14件の動作例を読み取り専用で検査する。
# 公開共有ページへの接続や認証は行わない。
# 取得処理の回帰検査には verify_offline.py を使う（evals/README.md 参照）。
#
# 使い方:
#   # 計画のみ表示 (副作用ゼロ; 既定)
#   bash demo.sh
#
#   # 検証を実行 (読み取り専用チェックのみ)
#   bash demo.sh --no-whatif
#
# 関連:
# - ADR-032: 動作デモ + 承認フロー必須化

set -euo pipefail

# --- 引数パース ---
whatif=true

while [[ $# -gt 0 ]]; do
  case "$1" in
    --no-whatif)
      whatif=false; shift ;;
    -*)
      echo "Unknown option: $1" >&2; exit 2 ;;
    *)
      echo "Unexpected argument: $1" >&2; exit 2 ;;
  esac
done

# --- パス解決 (このスクリプトの位置からスキル/プラグインルートを特定) ---
SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
SKILL_DIR=$(dirname "$SCRIPT_DIR")                 # skills/ailead
PLUGIN_DIR=$(cd "$SKILL_DIR/../.." && pwd)         # plugins/connector

# --- ヘルパ ---
fail_count=0

write_section() {
  local title="$1"
  printf '\n================================================================\n'
  printf '  %s\n' "$title"
  printf '================================================================\n'
}

check_file() {
  local label="$1"
  local path="$2"

  if [[ "$whatif" == "true" ]]; then
    printf '  [WhatIf] %s : %s\n' "$label" "$path"
    return 0
  fi

  if [[ -f "$path" ]]; then
    printf '  [OK]   %s\n' "$label"
  else
    printf '  [FAIL] %s (not found: %s)\n' "$label" "$path"
    fail_count=$((fail_count + 1))
  fi
}

# --- デモシナリオ ---
write_section "ailead スキル構造検証デモ開始"
printf '  WhatIf モード: %s\n' "$whatif"
printf '  スキルディレクトリ:   %s\n' "$SKILL_DIR"
printf '  プラグインディレクトリ: %s\n' "$PLUGIN_DIR"
printf '\n'
printf '  実施するシナリオ:\n'
printf '    1. SKILL.md の存在と frontmatter (name: ailead) の検証\n'
printf '    2. スキル内 references (api-spec / procedures / setup) の存在検証\n'
printf '    3. スキル内 scripts (fetch / evals / setup) の存在検証\n'
printf '    4. プラグイン共通 references の存在検証\n'
printf '    5. evals ケースファイルの存在検証\n'
printf '    6. 対話モード誘導 (両ホスト共通の確認例)\n'
printf '    7. エラーパス確認 (負例セルフテスト)\n'
printf '\n'
printf '  注意: 本スクリプトは読み取り専用チェックのみを行う\n'
printf '        (ファイル変更・外部 API 呼び出しを一切しない)\n'

# Step 1: SKILL.md の存在 + frontmatter name=ailead
write_section "Step 1: SKILL.md の存在と frontmatter 検証"
check_file "SKILL.md の存在" "$SKILL_DIR/SKILL.md"
if [[ "$whatif" == "true" ]]; then
  printf '  [WhatIf] frontmatter 検証: head -n 5 SKILL.md から "name: ailead" 行を検出\n'
else
  if head -n 5 "$SKILL_DIR/SKILL.md" 2>/dev/null | grep -q '^name: ailead$'; then
    printf '  [OK]   frontmatter name: ailead\n'
  else
    printf '  [FAIL] frontmatter に "name: ailead" が見つからない\n'
    fail_count=$((fail_count + 1))
  fi
fi

# Step 2: スキル内 references の存在
write_section "Step 2: スキル内 references の存在検証"
check_file "API 仕様 (api-spec.md)" "$SKILL_DIR/references/api-spec.md"
check_file "実行手順 (procedures.md)" "$SKILL_DIR/references/procedures.md"
check_file "環境構築 (setup.md)" "$SKILL_DIR/references/setup.md"

# Step 3: スキル内 scripts の存在
write_section "Step 3: スキル内 scripts の存在検証"
check_file "データ取得スクリプト (fetch_share.py)" "$SKILL_DIR/references/scripts/fetch/fetch_share.py"
check_file "取得ラッパー (run.sh)" "$SKILL_DIR/references/scripts/fetch/run.sh"
check_file "オフライン検証スクリプト (verify_offline.py)" "$SKILL_DIR/references/scripts/evals/verify_offline.py"
check_file "venv 構築スクリプト (プラグイン共通 setup_venv.sh)" "$PLUGIN_DIR/references/scripts/setup/setup_venv.sh"
check_file "venv 整理スクリプト (プラグイン共通 teardown_venv.sh)" "$PLUGIN_DIR/references/scripts/setup/teardown_venv.sh"
check_file "依存定義 (プラグイン共通 requirements.txt)" "$PLUGIN_DIR/references/scripts/setup/requirements.txt"

# Step 4: プラグイン共通 references の存在
write_section "Step 4: プラグイン共通 references の存在検証"
check_file "実行条件 (service-context.md)" "$PLUGIN_DIR/references/service-context.md"
check_file "委譲手順 (subagent-protocol.md)" "$PLUGIN_DIR/references/subagent-protocol.md"
check_file "認証事前確認 (credentials-precheck.md)" "$PLUGIN_DIR/references/credentials-precheck.md"
check_file "API アクセス安全原則 (safe-api-access.md)" "$PLUGIN_DIR/references/safe-api-access.md"

# Step 5: evals ケースファイルの存在
write_section "Step 5: evals ケースファイルの存在検証"
check_file "evals/README.md" "$SCRIPT_DIR/README.md"
check_file "case-01 (共有リンク取得成功)" "$SCRIPT_DIR/case-01_share_fetch_success.md"
check_file "case-02 (ハッシュ期限切れ)" "$SCRIPT_DIR/case-02_hash_outdated.md"
check_file "case-03 (共有ページが HTTP 404)" "$SCRIPT_DIR/case-03_expired_link.md"
check_file "case-04 (URL なし)" "$SCRIPT_DIR/case-04_no_url.md"
check_file "case-05 (空の文字起こし)" "$SCRIPT_DIR/case-05_empty_transcript.md"
check_file "case-06 (パスワード保護)" "$SCRIPT_DIR/case-06_password_protected.md"
check_file "case-07 (不正 URL)" "$SCRIPT_DIR/case-07_invalid_url.md"
check_file "case-08 (AI 要約なし)" "$SCRIPT_DIR/case-08_null_call_summary.md"
check_file "case-09 (文字起こしの順序補正)" "$SCRIPT_DIR/case-09_transcripts_unordered.md"
check_file "case-10 (ハッシュの抽出失敗)" "$SCRIPT_DIR/case-10_js_extraction_failure.md"
check_file "case-11 (委譲時の直接保存)" "$SCRIPT_DIR/case-11_subagent_fetch.md"
check_file "case-12 (既知ハッシュでの通信エラー等)" "$SCRIPT_DIR/case-12_known_hash_request_error.md"
check_file "case-13 (再抽出したハッシュが拒否済みと同じ)" "$SCRIPT_DIR/case-13_same_hash_no_resend.md"
check_file "case-14 (JS チャンクの取得失敗)" "$SCRIPT_DIR/case-14_js_chunk_fetch_failure.md"

# Step 6: 対話モード誘導
write_section "Step 6: 対話モード誘導"
printf '  実 API を伴う動作は本スクリプトでは検証しない。\n'
printf '  Claude Code と Codex の対話例（case-04）\n'
printf '    入力「ailead のデータを取得して」\n'
printf '    期待結果　共有 URL の提示を依頼し、未指定の間は通信しない。\n'
printf '  14件の期待動作とオフライン検証の手順は evals/README.md を参照。\n'

# Step 7: エラーパス確認 (負例セルフテスト)
write_section "Step 7: エラーパス確認 (負例セルフテスト)"
if [[ "$whatif" == "true" ]]; then
  printf '  [WhatIf] 存在しないパスを check_file に与え、FAIL 検出されることを確認\n'
else
  before_fail=$fail_count
  check_file "負例 (存在しないファイル)" "$SKILL_DIR/references/__nonexistent__.md" >/dev/null
  if [[ $fail_count -gt $before_fail ]]; then
    printf '  [OK]   負例が FAIL として検出された (チェッカ自体は正常動作)\n'
    fail_count=$before_fail   # 負例セルフテストの FAIL は総合判定から除外
  else
    printf '  [FAIL] 負例が検出されなかった (チェッカの動作異常)\n'
    fail_count=$((fail_count + 1))
  fi
fi

# --- 完了サマリ ---
write_section "デモ実行完了"
printf '\n'
if [[ "$whatif" == "false" ]]; then
  printf '  構造検証 FAIL 件数: %d\n' "$fail_count"
  printf '\n'
fi
printf '  確認事項\n'
printf '    - 全 Step の出力に FAIL がないか\n'
printf '    - SKILL.md の参照ファイルが全て実在するか (リンク切れがないか)\n'
printf '    - オフライン検証と実サービスでの確認を区別して記録したか\n'
printf '\n'
printf '  再現コマンド (この demo.sh 自体):\n'
if [[ "$whatif" == "true" ]]; then
  printf '    bash evals/demo.sh\n'
else
  printf '    bash evals/demo.sh --no-whatif\n'
fi
printf '\n'
printf '  引き渡し時は実施した検査と未確認事項を示し、選択 UI または会話で確認する。\n'

if [[ "$whatif" == "false" && $fail_count -gt 0 ]]; then
  exit 1
fi
