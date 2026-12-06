# =============================================================
#  AWS6 BPM Expert - installer
#  Pure ASCII on purpose: keeps working under Windows PowerShell 5.1
#  (which mis-decodes UTF-8 .ps1 without BOM) and pwsh 7 alike.
#
#  Usage:
#    powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1
#    powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1 -Dest D:\tools\bpm-expert
#    powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1 -SkipSkill
#    powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1 -SkillsDir D:\my\skills
#
#  The skill file goes to $DSH_HOME/skills (default user root, visible to every
#  DSH preset). Pass -SkillsDir only if you keep skills somewhere else.
# =============================================================
param(
    [string]$Dest = '',
    [string]$SkillsDir = '',
    [switch]$SkipSkill,
    [switch]$Force
)

$ErrorActionPreference = 'Stop'

function Info($m) { Write-Host "  $m" }
function Ok($m)   { Write-Host "  [ok]   $m" -ForegroundColor Green }
function Warn($m) { Write-Host "  [warn] $m" -ForegroundColor Yellow }
function Die($m)  { Write-Host "  [fail] $m" -ForegroundColor Red; exit 1 }

Write-Host ''
Write-Host ' AWS6 BPM Expert - installer' -ForegroundColor Cyan
Write-Host ' ------------------------------------------------------------'

# ---------- 1. resolve install dir ----------
if ([string]::IsNullOrWhiteSpace($Dest)) { $Dest = $PSScriptRoot }
$Dest = [System.IO.Path]::GetFullPath($Dest).TrimEnd('\')
if (-not (Test-Path $Dest)) { Die "install dir not found: $Dest" }
Ok "home: $Dest"

# ---------- 2. verify payload ----------
$need = @(
    'scripts\ask.py',
    'scripts\synonyms.json',
    'corpus\chunks.jsonl',
    'corpus\javadoc.jsonl',
    'index\bm25.json',
    'SKILL.md'
)
$missing = @()
foreach ($f in $need) {
    if (-not (Test-Path (Join-Path $Dest $f))) { $missing += $f }
}
if ($missing.Count -gt 0) {
    Write-Host '  missing payload files:' -ForegroundColor Red
    $missing | ForEach-Object { Write-Host "    - $_" }
    Die 'payload incomplete. Re-extract the zip, or run a full crawl+build first.'
}
Ok 'payload complete (corpus + index + scripts)'

# ---------- 3. locate python ----------
$pyCandidates = @()
$stampFile = Join-Path $Dest 'runtime\python.txt'

if (Test-Path $stampFile) {
    $saved = (Get-Content $stampFile -Raw -Encoding ascii).Trim()
    if ($saved -and (Test-Path $saved)) { $pyCandidates += $saved }
}
foreach ($c in @('python', 'python3', 'py')) {
    $cmd = Get-Command $c -ErrorAction SilentlyContinue
    if ($cmd -and $cmd.Source) { $pyCandidates += $cmd.Source }
}
# common explicit locations
foreach ($c in @(
    "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
    "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe",
    "$env:LOCALAPPDATA\Programs\Python\Python310\python.exe",
    'C:\Python312\python.exe',
    'C:\Python311\python.exe'
)) { if (Test-Path $c) { $pyCandidates += $c } }

$PY = $null
foreach ($cand in $pyCandidates) {
    try {
        $v = & $cand -c "import sys;print('%d.%d'%sys.version_info[:2])" 2>$null
        if ($LASTEXITCODE -eq 0 -and $v -match '^3\.(\d+)$' -and [int]$Matches[1] -ge 8) {
            $PY = $cand
            Ok "python: $PY  ($v)"
            break
        }
    } catch { }
}
if (-not $PY) {
    Warn 'no Python 3.8+ found on PATH.'
    Info 'install Python 3.9+ from https://www.python.org/downloads/ (check "Add to PATH")'
    Info 'then re-run this installer. Retrieval cannot work without Python.'
    if (-not $SkipSkill) {
        Info 'skill file will still be written, but q.cmd needs python to run.'
    }
}

if ($PY) {
    New-Item -ItemType Directory -Path (Join-Path $Dest 'runtime') -Force | Out-Null
    Set-Content -Path $stampFile -Value $PY -Encoding ascii -NoNewline
    Ok "python path recorded: runtime\python.txt"
}

# ---------- 4. self test ----------
if ($PY) {
    $ask = Join-Path $Dest 'scripts\ask.py'
    $env:PYTHONIOENCODING = 'utf-8'
    $env:PYTHONUTF8 = '1'
    Write-Host '  running self test ...' -NoNewline
    $testOut = & $PY $ask "process before complete validation" --top 1 2>&1
    if ($LASTEXITCODE -eq 0 -and ($testOut -join "`n") -match 'docs\.awspaas\.com') {
        Write-Host "`r  [ok]   self test passed - index is queryable" -ForegroundColor Green
        Write-Host ''
        Write-Host '  ---- sample hit ----' -ForegroundColor DarkGray
        ($testOut | Select-Object -First 5) | ForEach-Object { Write-Host "  $_" -ForegroundColor DarkGray }
        Write-Host ''
    } else {
        Warn 'self test returned no hit. Index may be stale; re-run:  scripts\ask.py build'
        ($testOut | Select-Object -First 6) | ForEach-Object { Write-Host "    $_" -ForegroundColor DarkGray }
    }
}

# ---------- 5. install skill file ----------
# Skill root choice matters. DSH discovers skills per PRESET:
#   $DSH_HOME/skills           -> default user root (rank 400), scanned by EVERY preset
#   $DSH_HOME/redteam/skills   -> private to the "redteam" preset only (customSkillDirs)
# A general knowledge skill must live in the default root, otherwise sessions
# running any other preset (e.g. unrestricted) never see it in <available_skills>
# or in the /skill picker.
if (-not $SkipSkill) {
    if ([string]::IsNullOrWhiteSpace($SkillsDir)) {
        $dshHome = $env:DSH_HOME
        if ([string]::IsNullOrWhiteSpace($dshHome)) { $dshHome = Join-Path $env:USERPROFILE '.dsh' }
        $SkillsDir = Join-Path $dshHome 'skills'
    }
    $tpl = Join-Path $Dest 'SKILL.md'
    $txt = Get-Content $tpl -Raw -Encoding utf8
    $txt = $txt.Replace('{{BPM_EXPERT_HOME}}', $Dest)
    $txt = $txt.Replace('{{PY}}', $(if ($PY) { $PY } else { 'python' }))
    if ($txt -match '\{\{[A-Z_]+\}\}') {
        Warn 'unreplaced placeholder remains in SKILL.md (template drift).'
    }
    $dst = Join-Path $SkillsDir 'bpm-expert.md'
    try {
        New-Item -ItemType Directory -Path $SkillsDir -Force | Out-Null
        if ((Test-Path $dst) -and -not $Force) {
            $bak = "$dst.bak-" + (Get-Date -Format 'yyyyMMddHHmmss')
            Copy-Item $dst $bak -Force -ErrorAction Stop
            Info "previous skill backed up: $(Split-Path -Leaf $bak)"
        }
        [System.IO.File]::WriteAllText($dst, $txt, (New-Object System.Text.UTF8Encoding($false)))
        Ok "skill installed: $dst"
        $cnt = @(Get-ChildItem $SkillsDir -Filter '*.md' -ErrorAction SilentlyContinue).Count
        Info "skills dir now holds $cnt skill file(s)"
        # An older installer (<= 1.0.0) dropped the file into the redteam-only
        # root. Flag it so nobody debugs a phantom "skill not found".
        $legacy = Join-Path $dshHome 'redteam\skills\bpm-expert.md'
        if ((Test-Path $legacy) -and ($legacy -ne $dst)) {
            Warn "stale copy in preset-private root: $legacy"
            Info "  that folder is scanned by the redteam preset only; harmless but confusing."
            Info "  delete it once the new copy is confirmed working."
        }
    } catch {
        Warn "cannot write to skills dir: $SkillsDir"
        Info  "reason: $($_.Exception.Message)"
        Info  "options:"
        Info  "  a) run this installer with write permission to that folder"
        Info  "  b) pick another location:  -SkillsDir <yourDir>"
        Info  "  c) skip it and use q.cmd only:  -SkipSkill"
        $rendered = Join-Path $Dest 'SKILL.rendered.md'
        [System.IO.File]::WriteAllText($rendered, $txt, (New-Object System.Text.UTF8Encoding($false)))
        Info  "rendered copy saved anyway: $rendered"
    }
} else {
    Info 'skill file skipped (-SkipSkill)'
}

# ---------- 6. done ----------
Write-Host ' ------------------------------------------------------------' -ForegroundColor Cyan
Write-Host ' Done. Two ways to use it:' -ForegroundColor Cyan
Write-Host ''
Write-Host '  1) command line (works right now):'
Write-Host "       `"$Dest\q.cmd`" `"submit-time validation required`""
Write-Host "       `"$Dest\q.cmd`" --api createProcessInstance"
Write-Host ''
Write-Host '  2) inside DSH: the skill catalog hot-reloads, so it is usually visible at'
Write-Host '     once; if it is not, restart the session, then say  "ask the BPM expert ..."'
Write-Host ''
Write-Host '  Verify anytime:'
Write-Host "       `"$PY`" `"$Dest\scripts\ask.py`" `"multi-instance participants`" --top 3"
Write-Host ''
