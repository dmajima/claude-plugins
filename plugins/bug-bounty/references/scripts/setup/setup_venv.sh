#!/usr/bin/env bash
# venv の構築（08-impl-contracts の 2.3・5.12、SC-16・INV-42）
#   bash setup_venv.sh <作業フォルダ>     （-WorkDir <作業フォルダ> も受け付ける）
# - 受け付ける場所は 2 つの形だけ: bb.sh の作業フォルダ .claude/.local/plugins/bug-bounty/work/<run_id> と、分かれた形（Cowork）の
#   フックの python のフォルダ .claude/.local/plugins/bug-bounty/hookrun/<run_id>（12-desktop-cowork-design の 3.4.5・LD-116。
#   フックが端末のホーム側の基点に canary のときに作り、SessionEnd で消す）
# - <作業フォルダ>/.venv を元の python の -I -B -m venv --without-pip で作る（依存のインストールとネットワークを使わない）
# - 既に .venv があり、venv.json が無いか一致しないなら断る（記録の無い .venv を使わない。hookrun には venv.json を置かないので、
#   既にある .venv は使わない）
# - 最低の版は python 3.9。requirements.txt は標準ライブラリだけなので空。venv の部品（Debian 系では python3-venv）が要る
# 人向けの行は標準エラーにだけ出す（bb.sh の標準出力は封筒 1 行だけ）
# 終了コード: 0 構築・再利用 / 1 使い方 / 3 記録の無い .venv / 4 python が無い / 5 作成の失敗
# bash 3.2 の書き方に限る

umask 077
export MSYS_NO_PATHCONV=1
export MSYS2_ARG_CONV_EXCL='*'

say() {
  printf '[setup_venv] %s\n' "$1" >&2
}

work_dir=
while [ $# -gt 0 ]; do
  case $1 in
    -WorkDir | --work-dir)
      work_dir=${2:-}
      shift 2 || shift
      ;;
    *)
      [ -z "$work_dir" ] && work_dir=$1
      shift
      ;;
  esac
done

[ -n "$work_dir" ] || {
  say "使い方: bash setup_venv.sh <作業フォルダ>"
  exit 1
}
normalized=${work_dir//\\//}
run_re='/\.claude/\.local/plugins/bug-bounty/(work|hookrun)/r[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}$'
if ! [[ $normalized =~ $run_re ]]; then
  say "作業フォルダが .claude/.local/plugins/bug-bounty/work/<run_id> か hookrun/<run_id> ではないので作りません"
  exit 1
fi
if [ ! -d "$work_dir" ] || [ -L "$work_dir" ]; then
  say "作業フォルダがありません（またはリンクです）"
  exit 1
fi

venv_dir="$work_dir/.venv"

if [ -e "$venv_dir" ] || [ -L "$venv_dir" ]; then
  # 既にある .venv は、venv.json の記録と pyvenv.cfg のハッシュが一致するときだけ使う（INV-42）
  vj="$work_dir/venv.json"
  if [ ! -f "$vj" ] || [ -L "$vj" ] || [ -L "$venv_dir" ]; then
    say "記録の無い .venv があるので使いません: $venv_dir"
    exit 3
  fi
  content=
  IFS= read -r -d '' content <"$vj"
  sha_re='"pyvenv_cfg_sha256":"([0-9a-f]{64})"'
  if ! [[ $content =~ $sha_re ]]; then
    say "venv.json に pyvenv.cfg のハッシュがありません"
    exit 3
  fi
  recorded=${BASH_REMATCH[1]}
  if command -v sha256sum >/dev/null 2>&1; then
    out=$(sha256sum -- "$venv_dir/pyvenv.cfg" 2>/dev/null) || out=
  elif command -v shasum >/dev/null 2>&1; then
    out=$(shasum -a 256 -- "$venv_dir/pyvenv.cfg" 2>/dev/null) || out=
  else
    out=
  fi
  if [ "${out:0:64}" != "$recorded" ]; then
    say "venv.json の記録と .venv が一致しないので使いません"
    exit 3
  fi
  say "記録と一致する .venv を使います"
  exit 0
fi

version_code='import sys
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")
sys.stdout.write("%d.%d" % sys.version_info[:2])'
version_re='^([0-9]+)[.]([0-9]+)$'
base=
for candidate in python3 python; do
  path=$(command -v "$candidate" 2>/dev/null) || continue
  [ -n "$path" ] || continue
  version=$("$path" -I -B -c "$version_code" 2>/dev/null) || continue
  if [[ $version =~ $version_re ]]; then
    major=${BASH_REMATCH[1]}
    minor=${BASH_REMATCH[2]}
    if [ "$major" -gt 3 ] || { [ "$major" -eq 3 ] && [ "$minor" -ge 9 ]; }; then
      base=$path
      break
    fi
  fi
done
if [ -z "$base" ]; then
  say "python 3.9 以上が見つかりません（python3・python の順に探しました）"
  exit 4
fi

if ! "$base" -I -B -m venv --without-pip "$venv_dir" >&2; then
  say "venv を作れません（venv の部品が要ります。Debian 系では python3-venv）"
  exit 5
fi
if [ ! -f "$venv_dir/pyvenv.cfg" ]; then
  say "venv の pyvenv.cfg がありません（venv の部品が要ります。Debian 系では python3-venv）"
  exit 5
fi
say "venv を作りました（python $version）"
exit 0
