param([int]$Port = 8765)
$ErrorActionPreference = 'Stop'
$pythonCandidates = @()
if ($env:ANNOTAPYTHON) { $pythonCandidates += $env:ANNOTAPYTHON }
$pythonCandidates += @(Get-Command python.exe -All -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source)
$pythonCandidates += @(Get-ChildItem -Path "$env:LOCALAPPDATA/Python/pythoncore-*/python.exe", "$env:LOCALAPPDATA/Programs/Python/Python*/python.exe" -ErrorAction SilentlyContinue | Select-Object -ExpandProperty FullName)
foreach ($pythonExe in ($pythonCandidates | Select-Object -Unique)) {
    try {
        & $pythonExe -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" 2>$null
        if ($LASTEXITCODE -eq 0) {
            Write-Host "Annota: http://127.0.0.1:$Port" -ForegroundColor Green
            Write-Host 'Keep this window open. Press Ctrl+C to stop.'
            & $pythonExe (Join-Path $PSScriptRoot 'server.py') --port $Port
            exit $LASTEXITCODE
        }
    } catch { continue }
}
Write-Host 'Python 3.10+ was not found. Install Python or set ANNOTAPYTHON to python.exe.' -ForegroundColor Red
exit 1
