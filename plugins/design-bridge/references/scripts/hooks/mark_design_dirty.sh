#!/usr/bin/env bash
# mark_design_dirty.sh
#
# design-bridge プラグインの PostToolUse フック（matcher: Edit|Write|MultiEdit）。
#
# 画面設計書（既定 specs 配下の .md）やモック（既定 mocks 配下の .html）が
# 変更されたとき、そのパスを種別付きで「Claude Design へ未反映」として
# state に記録する。記録内容は Stop フック（block_unsynced_design.sh）が参照し、
# 反映が済むまで応答の終了をブロックする。
#
# 共通 .agent の設定を優先し、旧 .claude の設定は互換用に参照する。
# 使用できる設定がなければ変更を記録しない。
#
# 設計:
#   - フェイルオープン（例外時も exit 0）。記録の失敗で作業を止めない。
#     ただし保護が外れたことは stderr へ 1 行出す。
#   - 追記のみで重複排除を行わない。read-modify-write にすると、同一ターンで
#     複数ファイルが並列編集されたときに lost update で記録が消える。
#     重複排除は読み取り側（Stop フック・bridge-status）が sort -u で行う。
#   - 書き込み前に経路上の symlink を拒否する。リポジトリに symlink を同梱
#     されると、追記が ~/.bashrc 等へ流れ込む。
#   - 単一ファイルは jq がなければ sed で抽出する。Codex パッチの入口 mark_patch.sh は jq が必要。

set +e
DB_HOOK_HOST="${1:-claude}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib/design_bridge_common.sh
source "${SCRIPT_DIR}/lib/design_bridge_common.sh" 2>/dev/null || exit 0

stdin="$(cat)"
# 空白以外の文字が無ければ終了する。${stdin//[[:space:]]/} で空白を除去する判定は、空白の多い大きな入力
# （インデント付きのモック等）で入力長の二乗の時間がかかり、timeout を超えて記録が抜けるため使わない
[[ ! $stdin =~ [^[:space:]] ]] && exit 0

if [[ "$DB_HOOK_HOST" == codex && "${2:-}" == --patch ]]; then
  project_root="$(db_find_project_root "$PWD")" || exit 0
  files="$stdin"
else
  # 入力 JSON から値を取り出す。jq があれば jq、無ければ sed で縮退抽出する。
  if db_has_jq; then
    file_path="$(printf '%s' "$stdin" | jq -er '.tool_input.file_path // empty' 2>/dev/null | tr -d '\r')"
    cwd="$(printf '%s' "$stdin" | jq -er '.cwd // empty' 2>/dev/null | tr -d '\r')"
  else
    file_path="$(printf '%s' "$stdin" \
      | sed -n 's/.*"file_path"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -1)"
    cwd="$(printf '%s' "$stdin" \
      | sed -n 's/.*"cwd"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -1)"
  fi

  [[ -z "$file_path" ]] && exit 0
  [[ -z "$cwd" ]] && cwd="$PWD"

  file_path="$(db_normalize_path "$file_path")"

  # プロジェクトルートは「変更されたファイルの位置」から探す。
  # cwd がサブディレクトリへ移動していても正しいルートを得るため。
  project_root="$(db_find_project_root "$(dirname -- "$file_path")")"
  if [[ -z "$project_root" ]]; then
    project_root="$(db_find_project_root "$cwd")"
  fi
  [[ -z "$project_root" ]] && exit 0
  [[ "$file_path" != *$'\n'* ]] || exit 0
  files="$file_path"
fi

db_is_enabled "$project_root" || exit 0
config="$(db_config_path "$project_root")"
watch="$(db_watch_entries "$config")"
entries=()
while IFS= read -r file_path; do
  if [[ "${2:-}" == --patch ]]; then
    file_path="${file_path//\\//}"
    [[ "$file_path" != //* ]] || continue
    case "$file_path" in
      /*|[a-zA-Z]:/*) ;;
      *) file_path="$PWD/$file_path" ;;
    esac
    file_path="$(db_normalize_path "$file_path")"
  fi
  [[ "$file_path" == "$project_root/"* ]] || continue
  rel="${file_path#"$project_root/"}"
  if ! db_is_trackable_rel "$rel"; then
    printf '[design-bridge] 追跡できない形式のパスのため記録を省略しました。\n' >&2
    continue
  fi
  kind="$(db_classify "$rel" "$config" "$watch")" || continue
  entries+=("$kind" "$rel")
done <<< "$files"
(( ${#entries[@]} )) || exit 0

state_dir="$(db_state_dir "$project_root")"
if ! mkdir -p "$state_dir" 2>/dev/null; then
  printf '[design-bridge] state ディレクトリを作成できないため、未反映の記録を省略しました。\n' >&2
  exit 0
fi

pending="$(db_pending_path "$project_root")"

# 経路上に symlink があれば書かない。追記が別のファイルへ流れ込むのを防ぐ。
if ! db_is_safe_write_target "$project_root" "$pending"; then
  printf '[design-bridge] 未反映リストの経路に symlink または通常ファイル以外が含まれるため、記録を中止しました。\n' >&2
  printf '[design-bridge] このプロジェクトでは未反映の検出が働きません。state ディレクトリを確認してください。\n' >&2
  exit 0
fi

db_lock_pending "$state_dir" || {
  printf "[design-bridge] 未反映リストをロックできないため、記録を見送りました。\n" >&2
  exit 0
}
if ! db_change_generation "$project_root" "$state_dir"; then
  printf '[design-bridge] 未反映の世代を更新できません。変更を手動で照合してください。\n' >&2
  exit 0
fi
if ! printf '%s\t%s\n' "${entries[@]}" 2>/dev/null >> "$pending"; then
  printf '[design-bridge] 未反映リストへ書き込めませんでした。このファイルの変更は検出対象から外れます。\n' >&2
  exit 0
fi

# 以前の通知回数や却下結果を新しい編集へ持ち越さない。
for marker in "$(db_dismissed_path "$project_root")" "$(db_block_count_path "$project_root")"; do
  if db_is_safe_write_target "$project_root" "$marker"; then
    rm -f -- "$marker" 2>/dev/null || printf '[design-bridge] 通知状態を初期化できません。\n' >&2
  fi
done

exit 0
