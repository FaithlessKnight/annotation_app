param([ValidateRange(1, 65535)][int]$Port = 8765)
$ErrorActionPreference = 'Stop'
$serverPath = Join-Path $PSScriptRoot 'server.py'
$requiredFiles = @('server.py', 'web/index.html', 'scripts/批量更改label名.py', 'scripts/重复标签查询.py', 'scripts/convert_labelme_to_labelstudio.py')
foreach ($relativePath in $requiredFiles) {
    if (-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot $relativePath) -PathType Leaf)) {
        Write-Host "Missing application file: $relativePath" -ForegroundColor Red
        Write-Host "Application directory: $PSScriptRoot"
        exit 1
    }
}

# Detect an existing listener before launching Python. Windows can otherwise allow
# multiple Python HTTP servers to bind a reused address during a directory move.
$portProbe = New-Object System.Net.Sockets.TcpClient
$portInUse = $false
try {
    $connectTask = $portProbe.ConnectAsync('127.0.0.1', $Port)
    if ($connectTask.Wait(1000)) { $portInUse = $portProbe.Connected }
} catch {
    $portInUse = $false
} finally {
    $portProbe.Dispose()
}
if ($portInUse) {
    Write-Host "Port $Port is already in use. No second server was started." -ForegroundColor Yellow
    Write-Host "Open http://127.0.0.1:$Port if Annota is already running."
    Write-Host 'If the page reports an old path, stop the old server window with Ctrl+C and run this launcher again.'
    Write-Host 'To use a different port: .\start.ps1 -Port 8766'
    exit 1
}

$pythonCandidates = @()
if ($env:ANNOTAPYTHON) { $pythonCandidates += $env:ANNOTAPYTHON }
# Prefer real Python executables over WindowsApps aliases, which may spawn a
# separate Python manager process or open installation prompts.
$pythonCandidates += @(Get-ChildItem -Path "$env:LOCALAPPDATA/Python/pythoncore-*/python.exe", "$env:LOCALAPPDATA/Programs/Python/Python*/python.exe" -ErrorAction SilentlyContinue | Select-Object -ExpandProperty FullName)
$pythonCandidates += @(Get-Command python.exe -All -ErrorAction SilentlyContinue | Where-Object { $_.Source -notlike '*\Microsoft\WindowsApps\*' } | Select-Object -ExpandProperty Source)
$selectedPython = $null
foreach ($pythonExe in ($pythonCandidates | Select-Object -Unique)) {
    try {
        & $pythonExe -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" 2>$null
        if ($LASTEXITCODE -eq 0) { $selectedPython = $pythonExe; break }
    } catch { continue }
}
if (-not $selectedPython) {
    Write-Host 'Python 3.10+ was not found. Install Python or set ANNOTAPYTHON to python.exe.' -ForegroundColor Red
    exit 1
}
Write-Host "Annota: http://127.0.0.1:$Port" -ForegroundColor Green
Write-Host "Application directory: $PSScriptRoot"
Write-Host 'Keep this window open. Press Ctrl+C to stop.'
& $selectedPython $serverPath --port $Port
exit $LASTEXITCODE
