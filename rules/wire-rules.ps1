# Append the "Shared memory and maps" section to every rules file you list, with a backup beside each.
# Adds only: it never changes existing text, and skips a file that already has the section.
#   powershell -ExecutionPolicy Bypass -File rules\wire-rules.ps1 -MapDir "D:\AGENT-MEMORY\PC-MAP" -Files "$HOME\AgentRules\AGENTS.md","$HOME\.codex\AGENTS.md"
param([Parameter(Mandatory)][string]$MapDir, [Parameter(Mandatory)][string[]]$Files)
$ErrorActionPreference = 'Stop'
$section = (Get-Content (Join-Path $PSScriptRoot 'snippets\shared-memory-and-maps.md') -Raw).Replace('{{MAP_DIR}}', $MapDir.TrimEnd('\', '/'))
$stamp = Get-Date -Format 'yyyy-MM-dd'
foreach ($f in $Files) {
  if (-not (Test-Path -LiteralPath $f)) { Write-Host "missing, skipped: $f"; continue }
  $raw = Get-Content -LiteralPath $f -Raw
  if ($raw -match 'Shared memory and maps: check these first') { Write-Host "already wired: $f"; continue }
  Copy-Item -LiteralPath $f "$f.bak-$stamp-shared-memory" -Force
  $nl = if ($raw -match "`r`n") { "`r`n" } else { "`n" }
  $add = ($section.TrimEnd() -replace "`r?`n", $nl) + $nl
  $lead = if ($raw.EndsWith("`n")) { '' } else { $nl }
  [IO.File]::AppendAllText($f, $lead + $add, (New-Object Text.UTF8Encoding($false)))
  $ok = (Get-Content -LiteralPath $f -Raw).StartsWith($raw.TrimEnd())
  Write-Host ("wired: {0}  (old text intact: {1})" -f $f, $ok)
}
