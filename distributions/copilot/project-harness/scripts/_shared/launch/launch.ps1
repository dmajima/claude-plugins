# Launcher for hook entries (Node.js) on Windows. The contract is the same as launch.sh.
#
#   C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe -NoProfile -NonInteractive
#     -ExecutionPolicy Bypass -File launch.ps1 <kind> <absolute entry path> <feature id> <event>
#
#   kind    advice | context | lifecycle | guard
#   list    launch.txt next to the entry, written by the generator: the name of the plugin, and the markers
#           of each feature and event.
#   marker  path relative to the account home, below .agent/.local/plugins/<name>/ or the former
#           .claude/.local/plugins/<name>/. Only * inside one step expands. When this feature and event have
#           markers and none exists here, end with 0 without starting node.
#   exit    0 lets the call go ahead. 2 is a guard that stops it. No other value is used.
#   entry   a guard ends with 90 to let the call go ahead and with 2 to stop it. 0 means that it ended
#           without a decision, as an empty file does.
#
# ASCII only: Windows PowerShell 5.1 reads a file without a byte order mark in the ANSI code page.
# Variables that load code into .NET before the first line (COR_PROFILER and others) cannot be undone here.

# Commands outside the core load from PSModulePath, which an opened repository can replace. Fix it first.
$env:PSModulePath = [IO.Path]::Combine($PSHOME, 'Modules')
$ErrorActionPreference = 'Stop'
$minimumNode = 24
$kind = [string]$args[0]
$entry = [string]$args[1]
$feature = [string]$args[2]
$trigger = [string]$args[3]
$plugin = ''
$markers = @()
$started = $false
$open = @('advice', 'context', 'lifecycle') -ccontains $kind

# Hosts read UTF-8. The console code page cannot spell Japanese everywhere.
function Write-Utf8([IO.Stream]$stream, [string]$text) {
  $bytes = [Text.Encoding]::UTF8.GetBytes($text)
  $stream.Write($bytes, 0, $bytes.Length)
  $stream.Flush()
}

# A guard stops, every other kind passes. An unknown kind may be a guard, so it stops as well.
# The remedy is a fixed sentence for each reason. It reaches the model too, so it names no place and no value.
function Stop-Launch([string]$reason, [string]$detail = '') {
  $label = if ($feature) { $feature } else { 'hook' }
  if ($plugin) { $label = $plugin + ':' + $label }
  $remedy = ''
  try {
    foreach ($line in [IO.File]::ReadAllLines([IO.Path]::Combine($PSScriptRoot, 'reasons.txt'))) {
      if ($line.StartsWith("$reason ", [StringComparison]::Ordinal)) { $remedy = $line.Substring($reason.Length + 1) }
    }
  } catch { }
  $said = @(@($reason, $detail) | Where-Object { $_ }) -join ' '
  if (-not $open) {
    Write-Utf8 ([Console]::OpenStandardError()) ("[$label] blocked: $said $remedy".TrimEnd() + "`n")
    exit 2
  }
  Write-Utf8 ([Console]::OpenStandardError()) "[$label] not checked: $said`n"
  # Show it to the user at the start of a session only. Other events would repeat it for every prompt, tool call
  # or answer. Once the entry has started, its own output may be on the stream.
  # The escapes spell "The hook is not running (<reason>)." in Japanese.
  if (-not $started -and $trigger -ceq 'SessionStart' -and $feature -cmatch '^[a-z0-9-]*\z') {
    Write-Utf8 ([Console]::OpenStandardOutput()) ('{"systemMessage":"[' + $label + '] \u30d5\u30c3\u30af\u304c\u52d5\u3044\u3066\u3044\u307e\u305b\u3093\uff08' + $reason + '\uff09\u3002' + $remedy + '"}' + "`n")
  }
  exit 0
}

# When the list is missing, cut short or in another form, it is not used: without markers the entry always starts.
function Read-List([string]$path) {
  if (-not [IO.File]::Exists($path)) { return }
  # Byte by byte, so that other line ends and a byte order mark count as another form, as they do in launch.sh.
  $lines = [Text.Encoding]::ASCII.GetString([IO.File]::ReadAllBytes($path)).Split("`n")
  $last = $lines.Count - 1
  if (-not $lines[$last]) { $last-- }
  if ($last -lt 1 -or $lines[$last] -cne 'end' -or $lines[0] -cnotmatch '^plugin ([a-z0-9-]+)\z') { return }
  $name = $Matches[1]
  $chosen = @()
  for ($i = 1; $i -lt $last; $i++) {
    # A marker lies in the area of the plugin itself.
    if ($lines[$i] -cnotmatch "^marker ([a-z0-9-]+) ([A-Za-z]+) (\.(?:agent|claude)/\.local/plugins/$name/[A-Za-z0-9._/*-]+)\z") { return }
    $own = $Matches[1] -ceq $feature -and $Matches[2] -ceq $trigger
    $marker = $Matches[3]
    if ("/$marker/" -match '/\.{1,2}/|//') { return }
    if ($own) { $chosen += $marker }
  }
  $script:plugin = $name
  $script:markers = $chosen
}

# The real place of a folder. $null when it is missing, on the network, or inside an opened repository.
# Steps are followed from the top and end at the repository: where a link kept in there leads is its choice, not the user's.
# GetFullPath expands short names (PROGRA~1). Links are junctions and symbolic links. Cloud files stay as they are.
function Resolve-Physical([string]$path) {
  for ($round = 0; $round -lt 40; $round++) {
    $path = [IO.Path]::GetFullPath($path)
    if ($path -notmatch '^[A-Za-z]:\\') { return $null }
    $current = $path.Substring(0, 3)
    if ($drives.ContainsKey($current)) {
      if (-not $drives[$current]) { return $null }
      $path = [IO.Path]::Combine($drives[$current], $path.Substring(3))
      continue
    }
    if ($ranges.Contains($current)) { return $null }
    $steps = @($path.Substring(3).Split('\') | Where-Object { $_ })
    $next = $null
    for ($i = 0; $i -lt $steps.Count; $i++) {
      $current = [IO.Path]::Combine($current, $steps[$i])
      if ($ranges.Contains($current) -or -not [IO.Directory]::Exists($current)) { return $null }
      if (([int][IO.File]::GetAttributes($current)) -band 1024) {
        $target = @((Get-Item -LiteralPath $current -Force).Target)[0]
        # A folder where a volume is mounted has no other spelling. It is the place itself, not a link.
        if ($target -and $target -notmatch '^[\\?.]*Volume\{') {
          if ($target.StartsWith('\\')) { return $null }
          $rest = @($steps | Select-Object -Skip ($i + 1)) -join '\'
          $next = [IO.Path]::Combine([IO.Path]::Combine([IO.Path]::GetDirectoryName($current), $target), $rest)
          break
        }
      }
    }
    if ($null -eq $next) { return $current }
    $path = $next
  }
  return $null
}

try {
  if (-not ($open -or $kind -ceq 'guard')) { Stop-Launch 'KIND_UNKNOWN' }
  $located = $entry -match '^[A-Za-z]:[\\/]' -and -not $entry.Contains('"')
  if ($located) { Read-List ([IO.Path]::Combine([IO.Path]::GetDirectoryName($entry), 'launch.txt')) }

  # The known folder comes from the account, not from HOME or USERPROFILE.
  $userHome = [Environment]::GetFolderPath([Environment+SpecialFolder]::UserProfile)
  if ($userHome -and -not [IO.Directory]::Exists($userHome)) { $userHome = '' }

  if ($markers.Count) {
    if (-not $userHome) { Stop-Launch 'HOME_UNKNOWN' }
    $found = $false
    $unreadable = $false
    $listings = @{} # Markers share folders. Each folder is listed once.
    foreach ($marker in $markers) {
      $level = @($userHome)
      $steps = $marker.Split('/')
      for ($i = 0; $i -lt $steps.Count -and $level.Count; $i++) {
        $last = $i -eq $steps.Count - 1
        $below = @()
        foreach ($folder in $level) {
          if (-not $listings.ContainsKey($folder)) {
            try { $listings[$folder] = [IO.Directory]::GetFileSystemEntries($folder) } catch { $listings[$folder] = $null }
          }
          if ($null -eq $listings[$folder]) { $unreadable = $true; continue }
          foreach ($path in $listings[$folder]) {
            $leaf = [IO.Path]::GetFileName($path)
            if ($leaf -notlike $steps[$i]) { continue }
            if ($last -or [IO.Directory]::Exists($path)) { $below += $path }
          }
        }
        $level = $below
      }
      if ($level.Count) { $found = $true; break }
    }
    if (-not $found) {
      if ($unreadable) { Stop-Launch 'MARKER_UNREADABLE' }
      exit 0
    }
  }

  # The opened repository: the working directory, the project the host names, and the Git roots above them.
  # When .git is a file (a submodule or an extra worktree), the repository around it belongs to the same range.
  # Without the working directory, a planted program cannot be told from a real one.
  $origin = [Environment]::CurrentDirectory
  $projects = @($env:CLAUDE_PROJECT_DIR, $env:COPILOT_PROJECT_DIR, $env:CODEX_PROJECT_DIR)
  # Relative, drive relative and network items are left out. Opening a network path can send credentials.
  $items = @(([string]$env:PATH).Split(';') -match '^[A-Za-z]:[\\/]')

  # Drive letters made by subst lead to a folder of another drive. Ask only when a second letter is in use.
  # A target on the network, or one the console code page cannot spell, stays empty: such a letter is not used.
  $drives = @{}
  if (@(@($origin) + $projects + $items) -match '^[A-Za-z]:' -notmatch "^$($PSHOME[0]):") {
    foreach ($line in @(& ([IO.Path]::Combine([Environment]::SystemDirectory, 'subst.exe')))) {
      if ($line -notmatch '^([A-Z]:\\): => (.*)$') { continue }
      $letter, $target = $Matches[1], $Matches[2]
      if ($target -notmatch '^[A-Z]:\\' -or -not [IO.Directory]::Exists($target)) { $target = '' }
      $drives[$letter] = $target
    }
  }

  $ranges = New-Object 'Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)
  # The home of the user itself never counts, or a node kept in there could not be used when the home is opened
  # or is a Git repository.
  $homeFolder = if ($userHome) { Resolve-Physical $userHome }
  $folders = @(Resolve-Physical $origin)
  if (-not $folders[0]) { Stop-Launch 'DIRECTORY_UNKNOWN' }
  foreach ($project in $projects) {
    if ($project -match '^[A-Za-z]:[\\/]') { try { $folders += Resolve-Physical $project } catch { } }
  }
  foreach ($folder in $folders) {
    if (-not $folder) { continue }
    $roots = @($folder)
    while ($folder) {
      $git = [IO.Path]::Combine($folder, '.git')
      if ([IO.Directory]::Exists($git)) { $roots += $folder; break }
      if ([IO.File]::Exists($git)) { $roots += $folder }
      $folder = [IO.Path]::GetDirectoryName($folder)
    }
    foreach ($root in $roots) { if ($root -ne $homeFolder) { [void]$ranges.Add($root) } }
  }

  $node = $null
  $clean = @()
  foreach ($item in $items) {
    try { $real = Resolve-Physical $item } catch { continue }
    if (-not $real) { continue }
    $clean += $real
    $candidate = [IO.Path]::Combine($real, 'node.exe')
    if (-not $node -and [IO.File]::Exists($candidate)) { $node = $candidate }
  }
  if (-not $node) { Stop-Launch 'NODE_MISSING' }

  if (-not $located) { Stop-Launch 'ENTRY_INVALID' }
  if (-not [IO.File]::Exists($entry)) { Stop-Launch 'ENTRY_MISSING' }

  foreach ($name in @([Environment]::GetEnvironmentVariables().Keys)) {
    if ($name -match '^(NODE_|OPENSSL_|SSL_CERT_|LD_|DYLD_|UV_|ICU_DATA$|LAUNCH_)') {
      [Environment]::SetEnvironmentVariable($name, $null)
    }
  }
  # Hand over the PATH as it was, one item per line (originalPath in entry.mjs). A guard checks it for unsafe items.
  [Environment]::SetEnvironmentVariable('LAUNCH_ORIGINAL_PATH', ([string]$env:PATH).Replace(';', "`n"))
  [Environment]::SetEnvironmentVariable('LAUNCH_LABEL', (@(@($plugin, $feature) | Where-Object { $_ }) -join ':'))
  [Environment]::SetEnvironmentVariable('LAUNCH_EVENT', $trigger)
  [Environment]::SetEnvironmentVariable('PATH', ($clean -join ';'))
  # Windows looks for programs in the working directory of the caller first. Leave the opened repository.
  [Environment]::SetEnvironmentVariable('NoDefaultCurrentDirectoryInExePath', '1')

  $start = New-Object Diagnostics.ProcessStartInfo
  $start.FileName = $node
  $start.WorkingDirectory = $PSScriptRoot
  $start.UseShellExecute = $false
  # Keep V8 off its background threads. The entry ends with process.exit(). With work under way in the background, node can rarely
  # wait for itself forever. The user would then wait for the timeout of the host, and neither the answer nor its reason would arrive.
  foreach ($option in '--single-threaded ', '') {
    $start.Arguments = $option + '"' + $entry + '" ' + $kind + ' "' + $feature.Replace('"', '') + '"'
    try { $process = [Diagnostics.Process]::Start($start) } catch { Stop-Launch 'NODE_MISSING' } # It cannot run.
    $started = $true
    $process.WaitForExit()
    $code = $process.ExitCode
    if ($code -ne 9) { break } # This version does not know the option. It ended without reading the input.
  }
} catch {
  Stop-Launch 'LAUNCHER_FAILED'
}
if ($code -eq 91) { # The entry could not load its parts. It has written nothing to the output.
  $started = $false
  Stop-Launch 'ENTRY_LOAD'
}
if ($kind -ceq 'guard') {
  if ($code -eq 90) { exit 0 }
  if ($code -eq 2) { exit 2 }
} elseif ($code -eq 0) { exit 0 }
# A node too old to read the entry ends before the entry runs. It has written nothing to the output.
$answer = ''
try {
  $start.Arguments = '--version'
  $start.RedirectStandardOutput = $true
  $process = [Diagnostics.Process]::Start($start)
  $answer = $process.StandardOutput.ReadToEnd().Trim()
  $process.WaitForExit()
} catch { }
if ($answer -cnotmatch '^v([0-9]+)\.') { $started = $false; Stop-Launch 'NODE_MISSING' }
if ([int]$Matches[1] -lt $minimumNode) { $started = $false; Stop-Launch 'NODE_TOO_OLD' $answer.Substring(1) }
Stop-Launch 'ENTRY_FAILED' $code
