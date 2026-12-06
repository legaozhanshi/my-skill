# =============================================================
#  AWS6 BPM Expert - build the distributable package
#  Produces: dist\bpm-expert-v<ver>-<yyyymmdd>.zip
#
#  Usage:  powershell -NoProfile -ExecutionPolicy Bypass -File pack.ps1
#          powershell -NoProfile -ExecutionPolicy Bypass -File pack.ps1 -Version 1.0.1
# =============================================================
param(
    [string]$Version = '1.0.0',
    [string]$OutDir  = ''
)

$ErrorActionPreference = 'Stop'
$Dest = $PSScriptRoot
if ([string]::IsNullOrWhiteSpace($OutDir)) { $OutDir = Join-Path $Dest 'dist' }

function Ok($m)   { Write-Host "  [ok]   $m" -ForegroundColor Green }
function Info($m) { Write-Host "  $m" }
function Die($m)  { Write-Host "  [fail] $m" -ForegroundColor Red; exit 1 }

Write-Host ''
Write-Host " AWS6 BPM Expert - package builder (v$Version)" -ForegroundColor Cyan
Write-Host ' ------------------------------------------------------------'

# ---------- 1. payload checks ----------
$must = @('install.ps1','q.cmd','SKILL.md','README.md','INSTALL.md','MULTI-TOOL.md',
          'scripts\ask.py','scripts\q.py','scripts\mcp_server.py','scripts\export_variant.py',
          'scripts\synonyms.json',
          'corpus\chunks.jsonl','corpus\javadoc.jsonl','index\bm25.json')
foreach ($f in $must) {
    if (-not (Test-Path (Join-Path $Dest $f))) { Die "missing: $f" }
}
Ok 'required files present'

$nRaw   = @(Get-ChildItem (Join-Path $Dest 'raw') -Recurse -File -Filter *.html -ErrorAction SilentlyContinue).Count
$nChunk = @(Get-Content (Join-Path $Dest 'corpus\chunks.jsonl') -Encoding utf8).Count
$nPage  = @(Get-Content (Join-Path $Dest 'corpus\pages.jsonl') -Encoding utf8).Count
$nJd    = @(Get-Content (Join-Path $Dest 'corpus\javadoc.jsonl') -Encoding utf8).Count
$nMeth  = 0
Get-Content (Join-Path $Dest 'corpus\javadoc.jsonl') -Encoding utf8 | ForEach-Object {
    $o = $_ | ConvertFrom-Json
    $nMeth += @($o.methods).Count
}
Info "raw html=$nRaw  pages=$nPage  chunks=$nChunk  javadoc classes=$nJd  methods=$nMeth"

# ---------- 2. eval score (informational) ----------
$scoreLine = 'not run'
$py = $null
$stamp = Join-Path $Dest 'runtime\python.txt'
if (Test-Path $stamp) { $c = (Get-Content $stamp -Raw -Encoding ascii).Trim(); if ($c -and (Test-Path $c)) { $py = $c } }
if (-not $py) { $cmd = Get-Command python -ErrorAction SilentlyContinue; if ($cmd) { $py = $cmd.Source } }
if ($py) {
    try {
        $env:PYTHONIOENCODING = 'utf-8'
        $env:PYTHONUTF8 = '1'
        $out = & $py (Join-Path $Dest 'eval\eval_retrieval.py') 2>&1
        $hit = ($out -join "`n") -split "`r?`n" | Where-Object { $_ -match 'recall@3' } | Select-Object -First 1
        if ($hit) { $scoreLine = $hit.Trim() }
        Ok "eval: $scoreLine"
    } catch { Info 'eval skipped' }
}

# ---------- 3. write VERSION.txt (UTF-8, no BOM) ----------
$docUpdated = '2024-10-16'
$lines = @(
    'AWS6 BPM Expert',
    '================',
    "version     : $Version",
    "built       : $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')",
    "built by    : $env:USERNAME@$env:COMPUTERNAME",
    '',
    'corpus',
    '------',
    "books       : 31",
    "pages       : $nPage",
    "chunks      : $nChunk",
    "raw html    : $nRaw",
    "javadoc     : $nJd classes / $nMeth methods",
    "doc updated : $docUpdated",
    '',
    'quality',
    '-------',
    "eval (20 q) : $scoreLine",
    '',
    'contents',
    '--------',
    'install.ps1          installer (run this)',
    'q.cmd                command line entry',
    'SKILL.md             skill template (rendered by installer)',
    'README.md            how it was built',
    'INSTALL.md           install & usage guide',
    'scripts/             ask.py crawl.py build_corpus.py javadoc.py synonyms.json',
    'corpus/              pages.jsonl chunks.jsonl javadoc.jsonl',
    'index/bm25.json      inverted index',
    'eval/                questions.jsonl eval_retrieval.py',
    'raw/                 original html (needed only to rebuild)',
    'manifest.jsonl       crawl manifest with sha1',
    '',
    'note: runtime/ is intentionally NOT packaged (it holds the builder machine python path).'
)
[System.IO.File]::WriteAllText((Join-Path $Dest 'VERSION.txt'), ($lines -join "`r`n"), (New-Object System.Text.UTF8Encoding($false)))
Ok 'VERSION.txt written'

# ---------- 4. collect files ----------
$excludeDir = @('_out','out','runtime','dist','__pycache__','.git')
$excludePat = @('*.bak-*','SKILL.rendered.md','*.pyc','*.zip','~$*')
$rootName = 'bpm-expert'

$files = New-Object System.Collections.Generic.List[object]
$all = Get-ChildItem $Dest -Recurse -File -Force
foreach ($f in $all) {
    $rel = $f.FullName.Substring($Dest.Length).TrimStart('\')
    $parts = $rel -split '\\'
    if ($parts.Count -gt 1 -and ($excludeDir -contains $parts[0])) { continue }
    $skip = $false
    foreach ($p in $excludePat) { if ($f.Name -like $p) { $skip = $true; break } }
    if ($skip) { continue }
    $files.Add([pscustomobject]@{ Full = $f.FullName; Rel = ($rel -replace '\\','/') })
}
Info ("files to pack: " + $files.Count)

# ---------- 5. zip ----------
if (-not (Test-Path $OutDir)) { New-Item -ItemType Directory -Path $OutDir -Force | Out-Null }
$zipPath = Join-Path $OutDir ("bpm-expert-v$Version-" + (Get-Date -Format 'yyyyMMdd') + '.zip')
if (Test-Path $zipPath) { Remove-Item $zipPath -Force }

Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = [System.IO.Compression.ZipFile]::Open($zipPath, 'Create')
try {
    foreach ($f in $files) {
        $entry = "$rootName/" + $f.Rel
        [void][System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
            $zip, $f.Full, $entry, [System.IO.Compression.CompressionLevel]::Optimal)
    }
} finally { $zip.Dispose() }

$sizeMB = [math]::Round((Get-Item $zipPath).Length / 1MB, 2)
$rawMB  = [math]::Round(($files | ForEach-Object { (Get-Item $_.Full).Length } | Measure-Object -Sum).Sum / 1MB, 2)
Ok "zip: $zipPath"
Info "raw $rawMB MB -> zip $sizeMB MB"

# ---------- 6. verify zip integrity ----------
$zip2 = [System.IO.Compression.ZipFile]::OpenRead($zipPath)
try {
    $entries = $zip2.Entries.Count
    $bad = @($zip2.Entries | Where-Object { $_.Length -le 0 -and $_.Name -ne '' }).Count
} finally { $zip2.Dispose() }
Ok "zip verified: $entries entries"
if ($bad -gt 0) { Write-Host "  [warn] $bad zero-byte entries" -ForegroundColor Yellow }

Write-Host ' ------------------------------------------------------------' -ForegroundColor Cyan
Write-Host ' Next steps:' -ForegroundColor Cyan
Write-Host "   1) test extract:  Expand-Archive '$zipPath' -DestinationPath `$env:TEMP\bpmtest -Force"
Write-Host "   2) in that folder: powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1"
Write-Host "   3) share the zip; recipients follow INSTALL.md" 
Write-Host ''
