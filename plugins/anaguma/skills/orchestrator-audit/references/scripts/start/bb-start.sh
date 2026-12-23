#!/usr/bin/env bash
# bb.sh の起動の部品（入口の 2 つのスキル〔orchestrator-audit・maintain-references〕に同じ中身で置く）
#   bash "<スキルのフォルダ>/references/scripts/start/bb-start.sh" <bb.sh のサブコマンド>（例: session start --mode audit。<スキルのフォルダ> は SKILL.md のあるフォルダの絶対パス）
# - 自分の綴り（<プラグインのルート>/skills/<スキル>/references/scripts/start/bb-start.sh）からプラグインのルートを字句で求め、
#   references/scripts/entry/bb.sh があれば、引数と環境をそのまま渡して exec する（綴りの . と .. は bb.sh が字句で畳む）
# - 無ければ FT-SF2 の封筒（終了コード 13）を出す。スキルは綴りを作り直さず、FT-SF2 を出して終える
# - 関数を作らず、環境の変数を変えない（bb.sh の環境の印を変えない）
# bash 3.2 の書き方に限る。標準出力は封筒 1 行だけ
# 本プラグインの名前（このファイルではここだけに書く。FT-SF2 の接頭辞に使う。core/names.py の PLUGIN_NAME と同じ値で、
# checks/naming.py が確かめる）
start_name='anaguma'
start_self=${BASH_SOURCE[0]}
start_self=${start_self//\\//}
case $start_self in
  /* | [A-Za-z]:/*) ;;
  *) start_self="$PWD/$start_self" ;;
esac
start_root=
case $start_self in
  */skills/orchestrator-audit/references/scripts/start/bb-start.sh | */skills/maintain-references/references/scripts/start/bb-start.sh)
    start_root=${start_self%/skills/*/references/scripts/start/bb-start.sh}
    ;;
esac
start_entry="$start_root/references/scripts/entry/bb.sh"
if [ -n "$start_root" ] && [ -f "$start_entry" ]; then
  exec "$BASH" "$start_entry" "$@"
fi
# FT-SF2（references/fixed-text/fixed-texts.json の逐語。頭の名前は start_name から組み立てる。試験で突き合わせる）
start_message="$start_name"': bb.sh を起動できませんでした（bash が無いか、プラグインのフォルダがシェルから見えません）。Claude Code の CLI か、Claude Desktop の Code の面で実行してください。'
start_word='^[a-z]+$'
start_cmd='?'
if [ "${1:-}" = selftest ]; then
  start_cmd=selftest
elif [[ ${1:-} =~ $start_word ]] && [[ ${2:-} =~ $start_word ]]; then
  start_cmd="$1 $2"
fi
printf '{"bb":"1","cmd":"%s","run_id":null,"ok":false,"exit":13,"stop":null,"reasons":[],"display":["%s"],"next":[],"data":{}}\n' "$start_cmd" "$start_message"
exit 13
