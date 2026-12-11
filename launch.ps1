$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$PythonExe = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$AppEntry = Join-Path $ProjectRoot "app\main.py"

Set-Location -LiteralPath $ProjectRoot

if (-not (Test-Path -LiteralPath $PythonExe -PathType Leaf)) {
    Write-Error "Missing virtual-environment Python: $PythonExe"
    exit 1
}

if (-not (Test-Path -LiteralPath $AppEntry -PathType Leaf)) {
    Write-Error "Missing Streamlit entry point: $AppEntry"
    exit 1
}

$Listener8508 = Get-NetTCPConnection -State Listen -LocalPort 8508 -ErrorAction SilentlyContinue
if ($Listener8508) {
    $ProcessIds = ($Listener8508 | Select-Object -ExpandProperty OwningProcess -Unique) -join ", "
    Write-Error "Port 8508 is already occupied by process(es): $ProcessIds. Stop that specific StockPulse process before restarting."
    exit 1
}

Write-Host "Project root: $ProjectRoot"
Write-Host "Python: $PythonExe"
Write-Host "Checking application imports..."

& $PythonExe -c "import os, sys; project_root = r'$ProjectRoot'; os.chdir(project_root); sys.path.insert(0, project_root); import app.ui.dashboard; import app.data.index_data; print('Preflight imports: OK')"
if ($LASTEXITCODE -ne 0) {
    Write-Error "Application import preflight failed."
    exit $LASTEXITCODE
}

Write-Host "Starting StockPulse AI on http://127.0.0.1:8508"
& $PythonExe -m streamlit run app/main.py --server.port 8508 --server.address 127.0.0.1
exit $LASTEXITCODE
