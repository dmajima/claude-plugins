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

# Follow junctions and symbolic links in every step. Other reparse points (cloud files) stay as they are.
function Resolve-Physical([string]$path) {
  for ($round = 0; $round -lt 40; $round++) {
    $path = [IO.Path]::GetFullPath($path)
    if ($path -notmatch '^[A-Za-z]:\\') { return $null }
    $current = $path.Substring(0, 3)
    $steps = @($path.Substring(3).Split('\') | Where-Object { $_ })
    $next = $null
    for ($i = 0; $i -lt $steps.Count; $i++) {
      $current = [IO.Path]::Combine($current, $steps[$i])
      if (-not [IO.Directory]::Exists($current)) { return $null }
      if (([int][IO.File]::GetAttributes($current)) -band 1024) {
        $target = @((Get-Item -LiteralPath $current -Force).Target)[0]
        if ($target) {
          if ($target.StartsWith('\\')) { return $null }
          $rest = @($steps | Select-Object -Skip ($i + 1)) -join '\'
          $next = [IO.Path]::Combine([IO.Path]::Combine([IO.Path]::GetDirectoryName($current), $target), $rest)
          break
        }
      }
    }
    if ($null -eq $next) { return $path.TrimEnd('\') }
    $path = $next
  }
  return $null
}

# Expand short names (PROGRA~1) by asking the parent for the real name of each step.
function Expand-ShortName([string]$path) {
  if ($path -notmatch '~\d') { return $path }
  $result = $path.Substring(0, 3)
  foreach ($step in $path.Substring(3).Split('\')) {
    $hit = @([IO.Directory]::GetDirectories($result, $step))
    if ($hit.Count -ne 1) { return $path }
    $result = $hit[0]
  }
  return $result
}

try {
  if (-not ($open -or $kind -ceq 'guard')) { Stop-Launch 'KIND_UNKNOWN' }

  if ($markers.Count) {
    foreach ($marker in $markers) {
      if ($marker -cnotmatch '^\.(agent|claude)/\.local/plugins/[a-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9._/*-]+$' -or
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
  $ranges = @()
  $origin = [Environment]::CurrentDirectory
  foreach ($project in @($origin, $env:CLAUDE_PROJECT_DIR, $env:COPILOT_PROJECT_DIR, $env:CODEX_PROJECT_DIR)) {
    $folder = if ($project -match '^[A-Za-z]:[\\/]') { Resolve-Physical $project }
    if (-not $folder) {
      if ([object]::ReferenceEquals($project, $origin)) { Stop-Launch 'DIRECTORY_UNKNOWN' }
      continue
    }
    $folder = Expand-ShortName $folder
    $ranges += $folder
    while ($folder) {
      $git = [IO.Path]::Combine($folder + '\', '.git')
      if ([IO.Directory]::Exists($git)) { $ranges += $folder; break }
      if ([IO.File]::Exists($git)) { $ranges += $folder }
      $folder = [IO.Path]::GetDirectoryName($folder)
    }
  }

  $node = $null
  $clean = @()
  foreach ($item in ([string]$env:PATH).Split(';')) {
    # Relative, drive relative and network items. Opening a network path can send credentials.
    if ($item -notmatch '^[A-Za-z]:[\\/]') { continue }
    try { $real = Resolve-Physical $item } catch { continue }
    if (-not $real) { continue }
    $real = Expand-ShortName $real
    $inside = $false
    foreach ($range in $ranges) {
      if (($real + '\').StartsWith($range.TrimEnd('\') + '\', [StringComparison]::OrdinalIgnoreCase)) { $inside = $true }
    }
    if ($inside) { continue }
    $clean += $real
    $candidate = [IO.Path]::Combine($real + '\', 'node.exe')
    if (-not $node -and [IO.File]::Exists($candidate)) { $node = $candidate }
  }
  if (-not $node) { Stop-Launch 'NODE_MISSING' }

  if ($entry -notmatch '^[A-Za-z]:[\\/]' -or $entry.Contains('"')) { Stop-Launch 'ENTRY_INVALID' }
  if (-not [IO.File]::Exists($entry)) { Stop-Launch 'ENTRY_MISSING' }

  foreach ($name in @([Environment]::GetEnvironmentVariables().Keys)) {
    if ($name -match '^(NODE_|OPENSSL_|SSL_CERT_|LD_|DYLD_|UV_|ICU_DATA$)') {
      [Environment]::SetEnvironmentVariable($name, $null)
    }
  }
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
