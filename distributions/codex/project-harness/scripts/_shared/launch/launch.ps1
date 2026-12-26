# Launcher for hook entries (Node.js) on Windows. The contract is the same as launch.sh.
#
#   C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe -NoProfile -NonInteractive
#     -ExecutionPolicy Bypass -File launch.ps1 <kind> <absolute entry path> <feature id> [<marker>...]
#
#   kind    advice | context | lifecycle | guard
#   marker  path relative to the account home, below .agent/.local/plugins/<name>/ or the former
#           .claude/.local/plugins/<name>/. Only * inside one step expands. When markers are given and
#           none exists, end with 0 without starting node.
#   exit    0 lets the call go ahead. 2 is a guard that stops it. No other value is used.
#
# ASCII only: Windows PowerShell 5.1 reads a file without a byte order mark in the ANSI code page.
# Variables that load code into .NET before the first line (COR_PROFILER and others) cannot be undone here.

# Commands outside the core load from PSModulePath, which an opened repository can replace. Fix it first.
$env:PSModulePath = [IO.Path]::Combine($PSHOME, 'Modules')
$ErrorActionPreference = 'Stop'
$kind = [string]$args[0]
$entry = [string]$args[1]
$feature = [string]$args[2]
$markers = @()
if ($args.Count -gt 3) { $markers = @($args[3..($args.Count - 1)]) }
$open = @('advice', 'context', 'lifecycle') -ccontains $kind

# A guard stops, every other kind passes. An unknown kind may be a guard, so it stops as well.
function Stop-Launch([string]$reason) {
  $label = if ($feature) { $feature } else { 'hook' }
  if ($open) {
    [Console]::Error.WriteLine("[$label] not checked: $reason")
    exit 0
  }
  [Console]::Error.WriteLine("[$label] blocked: $reason")
  exit 2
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

  if ($markers.Count) {
    foreach ($marker in $markers) {
      if ($marker -cnotmatch '^\.(agent|claude)/\.local/plugins/[a-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9._/*-]+\z' -or
          "/$marker/" -match '/\.{1,2}/|//') { Stop-Launch 'MARKER_INVALID' }
    }
    # The known folder comes from the account, not from HOME or USERPROFILE.
    $userHome = [Environment]::GetFolderPath([Environment+SpecialFolder]::UserProfile)
    if (-not $userHome -or -not [IO.Directory]::Exists($userHome)) { Stop-Launch 'HOME_UNKNOWN' }
    $found = $false
    $unreadable = $false
    foreach ($marker in $markers) {
      $level = @($userHome)
      $steps = $marker.Split('/')
      for ($i = 0; $i -lt $steps.Count -and $level.Count; $i++) {
        $last = $i -eq $steps.Count - 1
        $below = @()
        foreach ($folder in $level) {
          try { $names = @([IO.Directory]::GetFileSystemEntries($folder)) } catch { $unreadable = $true; continue }
          foreach ($path in $names) {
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
  $folders = @(Resolve-Physical $origin)
  if (-not $folders[0]) { Stop-Launch 'DIRECTORY_UNKNOWN' }
  foreach ($project in $projects) {
    if ($project -match '^[A-Za-z]:[\\/]') { try { $folders += Resolve-Physical $project } catch { } }
  }
  foreach ($folder in $folders) {
    if (-not $folder) { continue }
    [void]$ranges.Add($folder)
    while ($folder) {
      $git = [IO.Path]::Combine($folder, '.git')
      if ([IO.Directory]::Exists($git)) { [void]$ranges.Add($folder); break }
      if ([IO.File]::Exists($git)) { [void]$ranges.Add($folder) }
      $folder = [IO.Path]::GetDirectoryName($folder)
    }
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

  if ($entry -notmatch '^[A-Za-z]:[\\/]' -or $entry.Contains('"')) { Stop-Launch 'ENTRY_INVALID' }
  if (-not [IO.File]::Exists($entry)) { Stop-Launch 'ENTRY_MISSING' }

  foreach ($name in @([Environment]::GetEnvironmentVariables().Keys)) {
    if ($name -match '^(NODE_|OPENSSL_|SSL_CERT_|LD_|DYLD_|UV_|ICU_DATA$|LAUNCH_)') {
      [Environment]::SetEnvironmentVariable($name, $null)
    }
  }
  # Hand over the PATH as it was, one item per line (originalPath in entry.mjs). A guard checks it for unsafe items.
  [Environment]::SetEnvironmentVariable('LAUNCH_ORIGINAL_PATH', ([string]$env:PATH).Replace(';', "`n"))
  [Environment]::SetEnvironmentVariable('PATH', ($clean -join ';'))
  # Windows looks for programs in the working directory of the caller first. Leave the opened repository.
  [Environment]::SetEnvironmentVariable('NoDefaultCurrentDirectoryInExePath', '1')

  $start = New-Object Diagnostics.ProcessStartInfo
  $start.FileName = $node
  $start.Arguments = '"' + $entry + '" ' + $kind + ' "' + $feature.Replace('"', '') + '"'
  $start.WorkingDirectory = $PSScriptRoot
  $start.UseShellExecute = $false
  $process = [Diagnostics.Process]::Start($start)
  $process.WaitForExit()
  $code = $process.ExitCode
} catch {
  Stop-Launch 'LAUNCHER_FAILED'
}
if ($code -eq 0) { exit 0 }
if ($kind -ceq 'guard' -and $code -eq 2) { exit 2 }
Stop-Launch "ENTRY_FAILED $code"
