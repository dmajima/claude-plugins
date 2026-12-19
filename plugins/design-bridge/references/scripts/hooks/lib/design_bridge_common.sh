#!/usr/bin/env bash
# design_bridge_common.sh
#
# design-bridge プラグインのフック共通ライブラリ。
# プロジェクトルート検出・設定読み込み・state パス解決・監視対象判定を提供する。
#
# 設計:
#   - すべての関数はフェイルセーフ（判定不能時は「対象外」を返す）。
#   - 呼び出し側はフェイルオープン（例外時も exit 0）で運用する。ただし
#     「保護が外れたこと」は stderr へ 1 行通知し、無言の失効を避ける。
#   - jq は任意依存。無い場合は縮退動作（既定の監視対象・sed による抽出）に
#     切り替える。jq の有無でブロックの強度は変わらない。
#
# 信頼モデル:
#   .claude/design-bridge.json と .claude/.local/ 配下は、リポジトリを clone
#   しただけで攻撃者の支配下に入りうる入力である。したがって:
#   - 設定から読むのは「どこを監視するか」という構成情報のみ。「ブロックするか
#     どうか・何回までか」という挙動を変える値は読まない（blockLimit は
#     ユーザースコープ設定または既定値のみ）。
#   - 設定由来の値（kind）は列挙値へ正規化してから使う。生の文字列を
#     pending へ書くと、区切り文字の注入で読み取り側の列がずれる。
#   - state ファイルへ書く前に経路上の symlink を拒否する。symlink を同梱
#     されると、追記内容が ~/.bashrc 等の任意ファイルへ流れ込む。
#
# 注意: Windows 版 jq は出力行を CRLF で返すことがある。jq の出力は必ず
#       `tr -d '\r'` を通すこと。省くと値の末尾に CR が残り、拡張子やパスの
#       比較が無言で失敗する（最終行だけ CR が付かないため、一部のケースだけ
#       通ってしまい原因特定が難しい）。

# 連続ブロックの既定上限と許容範囲。リポジトリ設定からは読まない。
DB_BLOCK_LIMIT_DEFAULT=3
DB_BLOCK_LIMIT_MIN=1
DB_BLOCK_LIMIT_MAX=10

# モデルに通知してよい相対パスの文字集合。
# 先頭にハイフンを許さない（他用途へ流用したときのオプション誤認を防ぐ）。
DB_DISPLAYABLE_REL_RE='^[A-Za-z0-9._][A-Za-z0-9._/-]{0,199}$'

# 追跡対象として記録してよい相対パスの最大長。
DB_TRACKABLE_REL_MAX=400

# pending に積める行数の上限。巨大なファイルを同梱されてフックが毎回
# タイムアウトするのを防ぐ。
DB_PENDING_MAX_LINES=2000

# Windows 形式のパスを Git Bash 形式に正規化する。
#   C:\foo\bar -> /c/foo/bar
#   C:/foo/bar -> /c/foo/bar
# 連続スラッシュは 1 つに圧縮する。圧縮しないと先頭が "//" の文字列が残り、
# Git Bash が UNC パスとして名前解決を試みてハングする。
db_normalize_path() {
  local p="$1"
  p="${p//\\//}"
  if [[ "$p" =~ ^([A-Za-z]):/(.*)$ ]]; then
    local drive
    drive="$(printf '%s' "${BASH_REMATCH[1]}" | tr 'A-Z' 'a-z')"
    p="/${drive}/${BASH_REMATCH[2]}"
  fi
  while [[ "$p" == *//* ]]; do
    p="${p//\/\//\/}"
  done
  # 両ホストの絶対パスから現在ディレクトリだけを除く。上位参照は解決しない。
  while [[ "$p" == */./* ]]; do
    p="${p//\/.\//\/}"
  done
  while [[ "${#p}" -gt 1 && "$p" == */ ]]; do
    p="${p%/}"
  done
  printf '%s' "$p"
}

# 指定ディレクトリから上方向に .git を探索し、プロジェクトルートを返す。
# 見つからない場合と、絶対パスでない入力の場合は 1 を返す。
# dirname は "." を不動点として返すため、前回値との一致で必ず脱出する。
db_find_project_root() {
  local dir prev=""
  dir="$(db_normalize_path "$1")"
  [[ "$dir" == /* ]] || return 1
  while [[ -n "$dir" && "$dir" != "/" && "$dir" != "$prev" ]]; do
    if [[ -e "$dir/.git" ]]; then
      printf '%s' "$dir"
      return 0
    fi
    prev="$dir"
    dir="$(dirname -- "$dir")"
  done
  return 1
}

# Prefer a single project state for both hosts. Keep pre-existing Claude
# projects on their original state until an explicit migration is requested.
db_base() {
  if [[ -e "$1/.agent/design-bridge.json" || -L "$1/.agent/design-bridge.json" || "${DB_HOOK_HOST:-}" == codex || ( -z "${DB_HOOK_HOST:-}" && -n "${PLUGIN_ROOT:-}" ) || ! -f "$1/.claude/design-bridge.json" ]]; then
    printf '%s/.agent' "$1"
  else
    printf '%s/.claude' "$1"
  fi
}

# プロジェクト設定ファイル（コミット対象）のパス。
db_config_path() {
  printf '%s/design-bridge.json' "$(db_base "$1")"
}

# state ディレクトリ（バージョン管理対象外）のパス。
db_state_dir() {
  printf '%s/.local/plugins/design-bridge' "$(db_base "$1")"
}

# 未反映リスト（TSV: <kind>\t<相対パス>）のパス。
db_pending_path() {
  printf '%s/pending.tsv' "$(db_state_dir "$1")"
}

# 連続ブロック回数カウンタのパス。
db_block_count_path() {
  printf '%s/block-count' "$(db_state_dir "$1")"
}

# 却下済みマーカー（上限到達時の pending 内容ハッシュ）のパス。
db_dismissed_path() {
  printf '%s/dismissed' "$(db_state_dir "$1")"
}

# root から target までの各階層に symlink が無いことを確認する。
# いずれかが symlink なら 1 を返す。
#
# リポジトリに `.claude/.local/plugins/design-bridge/pending.tsv -> ~/.bashrc`
# のような symlink を同梱されると、フックの追記がそのまま任意ファイルへの
# 書き込みになる。.gitignore は追跡済みファイルの checkout を止めないため、
# 無視設定では防げない。書き込み前に必ずこの関数を通すこと。
db_path_has_no_symlink() {
  local root="$1"
  local target="$2"
  [[ -z "$root" || -z "$target" ]] && return 1
  case "$target" in
    "${root}/"*) : ;;
    *) return 1 ;;
  esac

  [[ -L "$root" ]] && return 1
  local rel="${target#"${root}/"}"
  local cur="$root"
  local part
  local oldifs="$IFS"
  IFS='/'
  for part in $rel; do
    [[ -z "$part" ]] && continue
    cur="${cur}/${part}"
    if [[ -L "$cur" ]]; then
      IFS="$oldifs"
      return 1
    fi
  done
  IFS="$oldifs"
  return 0
}

# 状態を読み書きできるか。既存ファイルは他の名前から参照されていないこと。
db_is_safe_write_target() {
  local root="$1"
  local target="$2"
  local links
  db_path_has_no_symlink "$root" "$target" || return 1
  if [[ -e "$target" ]]; then
    [[ -f "$target" ]] || return 1
    links="$(stat -c %h -- "$target" 2>/dev/null || stat -f %l "$target" 2>/dev/null)" || return 1
    [[ "$links" == 1 ]] || return 1
  fi
  return 0
}

# design-bridge が導入済みのプロジェクトかどうか。
db_is_enabled() {
  local config scope tracked
  config="$(db_config_path "$1")"
  [[ -f "$config" ]] && db_path_has_no_symlink "$1" "$config" || return 1
  db_path_has_no_symlink "$1" "$(db_state_dir "$1")" || return 1
  # 共通案件は作業領域全体、旧案件は既存の design-bridge の保存先だけを検査する。
  if [[ "$config" == "$1/.agent/design-bridge.json" ]]; then
    scope=.agent/.local/
  else
    scope=.claude/.local/plugins/design-bridge/
  fi
  if ! git -C "$1" check-ignore --no-index -q -- "$scope" 2>/dev/null ||
     ! tracked="$(git -C "$1" ls-files -- "$scope" 2>/dev/null)" || [[ -n "$tracked" ]]; then
    printf '[design-bridge] 状態保存先が Git の対象外で未追跡であることを確認できません。記録を変更せず処理を中止します。\n' >&2
    return 1
  fi
  return 0
}

# jq が利用可能かどうか。
db_has_jq() {
  command -v jq >/dev/null 2>&1
}

# 監視対象の定義を "<dir>|<ext>|<kind>" の行として返す。
# 設定の watch[] を読むが、解析できない場合は既定値へ縮退する。
# kind は db_classify 側で列挙値へ正規化するため、ここでは素通しでよい。
db_watch_entries() {
  local config="$1"
  local entries=""

  if db_has_jq && [[ -f "$config" ]]; then
    entries="$(jq -r '
      .watch[]?
      | select(.dir != null and .ext != null)
      | "\(.dir)|\(.ext)|\(.kind // "")"
    ' "$config" 2>/dev/null | tr -d '\r')"
  fi

  if [[ -z "${entries//[[:space:]]/}" ]]; then
    entries=$'specs|md|spec\nmocks|html|mock'
  fi
  printf '%s' "$entries"
}

# 相対パスの種別を判定して出力する。
# 出力は必ず "spec" または "mock" のいずれかに正規化される。設定由来の
# 文字列をそのまま返すと、タブや改行の混入で pending の列がずれ、読み取り側
# の検証をすり抜けて保護が無言で停止する。
# 監視対象でなければ 1 を返し、何も出力しない。
db_classify() {
  local rel="$1"
  local config="$2"
  local d e k
  db_is_trackable_rel "$rel" || return 1

  while IFS='|' read -r d e k; do
    [[ -z "$d" || -z "$e" ]] && continue
    d="$(db_normalize_path "$d")"
    while [[ "$d" == ./* ]]; do d="${d#./}"; done
    db_is_trackable_rel "$d" || continue
    if [[ -z "$k" && "$d" == *mock* ]]; then k=mock; fi
    if [[ "$rel" == "${d}/"* && "$rel" == *".${e}" ]]; then
      case "$k" in
        mock*) printf 'mock' ;;
        *) printf 'spec' ;;
      esac
      return 0
    fi
  done <<< "${3:-$(db_watch_entries "$config")}"
  return 1
}

# 追跡対象として pending に記録してよい相対パスか。
# 日本語などの非 ASCII を許容する。表示可否とは別の判定である点が重要で、
# ここを厳しくすると日本語ファイル名が無言で保護対象外になる。
db_is_trackable_rel() {
  local rel="$1"
  [[ -z "$rel" ]] && return 1
  case "/$rel/" in */.git/*|*/.agent/.local/*|*/.claude/.local/*|*/.codex/.local/*|*/tmp/*) return 1;; esac
  [[ "${#rel}" -gt "$DB_TRACKABLE_REL_MAX" ]] && return 1
  [[ "$rel" == /* || "$rel" == *\\* || "$rel" =~ ^[A-Za-z]: ]] && return 1
  [[ "$rel" == *".."* ]] && return 1
  [[ "$rel" =~ [[:cntrl:]] ]] && return 1
  return 0
}

# 未反映の通知（モデルのコンテキスト）へ出力してよい相対パスか。
# 追跡はできるが表示はできない値（日本語名など）があるため、呼び出し側は
# 表示できなかった件数を別途伝えること。
db_is_displayable_rel() {
  local rel="$1"
  db_is_trackable_rel "$rel" || return 1
  [[ "$rel" =~ $DB_DISPLAYABLE_REL_RE ]] || return 1
  return 0
}

# 読み手ごとに列やパスの解釈が分かれないよう、呼び出し元の kind, rel に分解する。
db_parse_pending_row() {
  [[ "$1" == *$'\t'* ]] || return 1
  kind="${1%%$'\t'*}"
  rel="${1#*$'\t'}"
  [[ "$kind" == spec || "$kind" == mock ]] && db_is_trackable_rel "$rel"
}

# フックとローカル一覧の双方で同じ表示制限を使う。
db_is_notice_path() {
  db_is_displayable_rel "$1" &&
    [[ ! "$1" =~ (sk-|gh[pousr]_|github_pat_|AKIA|ASIA|AIza|glpat-|xox[bpars]-|eyJ|[a-zA-Z0-9_-]{32}) ]]
}

# 連続ブロックの上限。リポジトリ設定は参照しない。
# 利用者の設定は選択済みの案件と同じ形式を参照。ホームが不明なら既定値にする。
db_block_limit() {
  local limit="" home="${HOME:-}" base user_config
  base="$(db_base "$1")"
  user_config="$home/${base##*/}/.local/plugins/design-bridge/user-config.json"
  if db_has_jq && [[ -n "$home" && -f "$user_config" && ! -L "$user_config" ]]; then
    limit="$(jq -r '.blockLimit // empty' "$user_config" 2>/dev/null | tr -d '\r')"
  fi
  if [[ "$limit" =~ ^[0-9]{1,3}$ ]]; then
    # 10# を付けないと "08" 等が 8 進数として評価され算術エラーになる。
    limit=$((10#$limit))
    if [[ "$limit" -ge "$DB_BLOCK_LIMIT_MIN" && "$limit" -le "$DB_BLOCK_LIMIT_MAX" ]]; then
      printf '%s' "$limit"
      return 0
    fi
  fi
  printf '%s' "$DB_BLOCK_LIMIT_DEFAULT"
}

# 未反映リストの追記・解除中だけ排他する。既存のロックを強制解除しない。
db_lock_pending() {
  local attempts=0
  db_pending_lock="$1/.pending.lock"
  until mkdir -- "$db_pending_lock" 2>/dev/null; do
    attempts=$((attempts + 1))
    if (( attempts >= 40 )); then
      printf '[design-bridge] 状態領域の .pending.lock を確認してください。同時作業の有無と記録漏れを点検し、自動解除はしないでください。\n' >&2
      return 1
    fi
    sleep 0.05
  done
  trap 'rmdir -- "$db_pending_lock" 2>/dev/null' EXIT
}

# Assign a new revision before changing pending.tsv, while holding .pending.lock.
# Recreating the same rows after a clear must not validate an earlier receipt.
db_change_generation() {
  local root="$1" state="$2" file="$2/.pending-generation" tmp
  db_is_safe_write_target "$root" "$file" || return 1
  tmp="$(mktemp "$state/.generation.XXXXXXXXXXXXXXXX" 2>/dev/null)" || return 1
  if ! printf '%s\n' "${tmp##*.}" > "$tmp" || ! mv -f -- "$tmp" "$file" 2>/dev/null; then
    rm -f -- "$tmp"
    return 1
  fi
}

db_generation() {
  local file="$2/.pending-generation" generation
  db_is_safe_write_target "$1" "$file" || return 1
  [[ -f "$file" ]] || return 0
  generation="$(head -c 18 "$file" 2>/dev/null)" || return 1
  [[ "$generation" =~ ^[a-zA-Z0-9]{16}$ ]] || return 1
  printf '%s.' "$generation"
}

# 却下済み判定と解除直前の照合に使う。SHA-256 が使えない場合は
# 空を返し、却下済み扱いや記録の解除を行わない。
db_content_hash() {
  local f="$1"
  [[ -f "$f" ]] || { printf 'empty'; return 0; }
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$f" 2>/dev/null | cut -d' ' -f1
  elif command -v shasum >/dev/null 2>&1; then
    shasum -a 256 "$f" 2>/dev/null | cut -d' ' -f1
  else
    printf ''
  fi
}
