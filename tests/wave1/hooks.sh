#!/usr/bin/env bash
set -eu
# Preserve POSIX sample paths in arguments passed to Windows jq.
export MSYS_NO_PATHCONV=1
script=plugins/extension-toolkit/references/scripts/hooks/enforce_toolkit_routing.sh
command -v jq >/dev/null
check() {
  message=$(jq -n --arg path "$1" '{tool_input:{file_path:$path}}' | bash "$script" 2>&1)
  if [[ -z "$2" ]]; then [[ -z "$message" ]]; else [[ "$message" == *"推奨スキル: $2"* ]]; fi
}
check .agents/plugins/marketplace.json marketplace-toolkit
check plugins/demo/.codex-plugin/plugin.json plugin-toolkit
check plugins/demo/adapters/claude-code.json hook-toolkit
check plugins/demo/hooks/hooks.json hook-toolkit
check plugins/demo/adapters/claude-commands/update.md command-toolkit
check plugins/demo/LICENSE mit-license-toolkit
check plugins/meeting-minutes/evals/case-03_command_no_args.md skill-toolkit
check plugins/convert-doc/assets/css/template.css plugin-toolkit
check plugins/demo/skills/doc/assets/style.css skill-toolkit
check plugins/demo/other.txt plugin-toolkit
check /tmp/plugins/demo/assets/style.css ''
check .git/plugins/demo/evals/example.md ''
check docs/assets/other.txt ''
check plugins/demo/agents/inspect.toml agent-toolkit
check .agent/.local/work/plugins/demo/adapters/claude-code.json ''
for base in /tmp/repo /home/test/.agent/.local/work/fixture 'C:\test\.agent\.local\work\fixture'; do
  for sub in 'plugins/test/skills/demo/SKILL.md' '.agent/.local/work/plugins/test/skills/demo/SKILL.md'; do
    message=$(jq -n --arg cwd "$base" --arg path "$base/$sub" '{cwd:$cwd,tool_input:{file_path:$path}}' | bash "$script" 2>&1)
    if [[ "$sub" == plugins/* ]]; then [[ "$message" == *"推奨スキル: skill-toolkit"* ]]; else [[ -z "$message" ]]; fi
  done
done
echo 'PASS hook routing'

# Run the actual warning script only against a disposable repository.
scripts="$PWD/plugins/extension-toolkit/references/scripts/hooks"
sample=$(node --input-type=module -e "import {sandbox} from './tests/wave0/sandbox.mjs'; console.log(sandbox('versions-'))")
cd "$sample"
export HOME="$PWD" GIT_CONFIG_NOSYSTEM=1
git init -q -b main
git config --local core.hooksPath disabled
for file in plugins/solo/.codex-plugin/plugin.json plugins/both/.{claude,codex}-plugin/plugin.json; do
  mkdir -p "$(dirname "$file")"
  echo '{"version":"1.0.0"}' > "$file"
done
git add .
git -c user.name=Example -c user.email=example@example.invalid commit -qm initial
git config --local core.quotePath true
echo 'sample' > "plugins/solo/試験 仕様.md"
git add -- "plugins/solo/試験 仕様.md"
echo '{"version":"1.0.1"}' > plugins/both/.claude-plugin/plugin.json
message=$(bash "$scripts/check_version_bump.sh" </dev/null 2>&1)
[[ "$message" == *"solo/.codex-plugin/plugin.json"* && "$message" == *"both/.codex-plugin/plugin.json"* ]]
claude=$(printf '%s' '{"tool_name":"Bash","tool_input":{"command":"git commit -m sample"}}' | bash "$scripts/check_version_bump_on_commit.sh")
jq -e '.hookSpecificOutput.hookEventName=="PreToolUse" and (.hookSpecificOutput.additionalContext|contains("solo/.codex-plugin"))' <<< "$claude" >/dev/null
sub=$(cd plugins/solo && GIT_DIR=unrelated bash "$scripts/check_version_bump.sh" </dev/null 2>&1)
[[ "$sub" == "$message" ]]
notice=$(printf '%s' '{"hook_event_name":"PreToolUse","tool_name":"Bash","tool_input":{"command":"git commit -m example"}}' | bash "$scripts/codex_advice.sh")
jq -e '.hookSpecificOutput.hookEventName=="PreToolUse" and (.hookSpecificOutput.additionalContext|contains("配布先ごと"))' <<< "$notice" >/dev/null
printf '%s' '{"hook_event_name":"Stop"}' | bash "$scripts/codex_advice.sh" | jq -e '.systemMessage|length>0' >/dev/null
for file in plugins/{both,solo}/.codex-plugin/plugin.json; do
  echo '{"version":"1.0.1"}' > "$file"
done
[[ -z "$(bash "$scripts/check_version_bump.sh" </dev/null 2>&1)" ]]
# Only the content change is staged. A version in the worktree cannot cover it.
check_commit() {
  printf '%s' '{"hook_event_name":"PreToolUse","tool_name":"Bash","tool_input":{"command":"git commit -m example"}}' | bash "$scripts/$1"
}
for adapter in check_version_bump_on_commit.sh codex_advice.sh; do
  context=$(check_commit "$adapter")
  [[ -n "$context" ]]
  printf '%s' "$context" | jq -e '.hookSpecificOutput.additionalContext|length>0' >/dev/null
done
for cmd in 'git commit -m "document --all option"' "git commit --message 'note -a and --'" 'git commit -mminor' 'git commit -m --all'; do
  context=$(jq -nc --arg cmd "$cmd" '{tool_name:"Bash",tool_input:{command:$cmd}}' | bash "$scripts/check_version_bump_on_commit.sh")
  [[ "$context" == *"solo/.codex-plugin"* ]]
done
for cmd in 'git commit --all -m "document option"' 'git commit -m "text" -a' 'git commit -m "demo" plugins/both/.claude-plugin/plugin.json' 'git commit -S -m signed "plugins/both/.claude-plugin/plugin.json"'; do
  context=$(jq -nc --arg cmd "$cmd" '{tool_name:"Bash",tool_input:{command:$cmd}}' | bash "$scripts/check_version_bump_on_commit.sh")
  [[ -z "$context" ]]
done
all=$(printf '%s' '{"tool_name":"Bash","tool_input":{"command":"git commit -am example"}}' | bash "$scripts/check_version_bump_on_commit.sh")
[[ -z "$all" ]]
git add -- plugins/solo/.codex-plugin/plugin.json
for adapter in check_version_bump_on_commit.sh codex_advice.sh; do
  [[ -z "$(check_commit "$adapter")" ]]
done
for file in plugins/both/.{claude,codex}-plugin/plugin.json; do
  echo '{"version":"0.9.9"}' > "$file"
done
message=$(bash "$scripts/check_version_bump.sh" </dev/null 2>&1)
[[ -z "$(check_commit codex_advice.sh)" ]]
[[ "$message" == *"both/.codex-plugin/plugin.json"* && "$message" == *"both/.claude-plugin/plugin.json"* ]]
for file in plugins/both/.{claude,codex}-plugin/plugin.json; do
  echo '{"version":"10.0.0"}' > "$file"
done
[[ -z "$(bash "$scripts/check_version_bump.sh" </dev/null 2>&1)" ]]
echo 'PASS version warnings for both and Codex-only packages'
