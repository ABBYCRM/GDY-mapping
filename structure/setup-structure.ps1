# Create the AGENT-MEMORY and AGENT-BRAIN folder skeleton at a root you choose.
# Creates folders and README files only; never overwrites a file that already exists.
#   powershell -ExecutionPolicy Bypass -File structure\setup-structure.ps1 -Root D:\ -Agents claude,codex
param([Parameter(Mandatory)][string]$Root, [string[]]$Agents = @())
$ErrorActionPreference = 'Stop'
$mem = Join-Path $Root 'AGENT-MEMORY'; $brain = Join-Path $Root 'AGENT-BRAIN'
$memDirs = [ordered]@{
  'shared'         = 'Notes every agent may read and write. One file per fact or handoff, named YYYY-MM-DD__topic.md. Handoffs end in -HANDOFF.md.'
  'shared\AgentRules' = 'A copy of the master rulebook (rules\AGENTS.md) so agents that cannot reach the home folder can still load it.'
  'INDEX'          = 'Search indexes built from this store. Rebuildable; never edit by hand.'
  'PC-MAP'         = 'The PC map and repo map (copy the pc-map folder of this repo here and run refresh-pc-map.cmd).'
  'reference'      = 'Long-lived reference material: manuals, specs, datasheets.'
  'sessions'       = 'Session logs, one folder per day or per run.'
  'skills-library' = 'Reusable skills and how-to procedures shared by all agents.'
  'BACKUPS'        = 'Dated backups of this store and of the rules files.'
  'OWNER'          = 'Notes the owner prepared for agents. Read its INDEX.md first.'
}
$brainDirs = [ordered]@{
  'INBOX'   = 'Tasks waiting for an agent. One file per task; move it to reports when done.'
  'scripts' = 'Scripts the agents run (schedulers, watchers, sync).'
  'state'   = 'Machine-written state: locks, cursors, last-run stamps. Do not edit by hand.'
  'reports' = 'Finished-work reports, one file per task, dated.'
  'Tools'   = 'Portable tools the agents call.'
}
function New-Area([string]$base, $dirs) {
  foreach ($d in $dirs.Keys) {
    $p = Join-Path $base $d; New-Item -ItemType Directory -Force $p | Out-Null
    $readme = Join-Path $p 'README.md'
    if (-not (Test-Path $readme)) { Set-Content $readme ("# $d`n`n" + $dirs[$d] + "`n") -Encoding utf8 }
  }
}
New-Area $mem $memDirs; New-Area $brain $brainDirs
foreach ($a in $Agents) {
  $p = Join-Path $mem $a; New-Item -ItemType Directory -Force $p | Out-Null
  if (-not (Test-Path "$p\README.md")) { Set-Content "$p\README.md" "# $a`n`nNotes and handoffs that belong to the $a agent only.`n" -Encoding utf8 }
}
foreach ($pair in @(@($mem, 'AGENT-MEMORY.md'), @($brain, 'AGENT-BRAIN.md'))) {
  $dst = Join-Path $pair[0] $pair[1]
  if (-not (Test-Path $dst)) { Copy-Item (Join-Path $PSScriptRoot $pair[1]) $dst }
}
Write-Host "Created: $mem and $brain"
