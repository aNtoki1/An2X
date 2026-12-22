$ErrorActionPreference = "Stop"
$projectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $projectDir

$projectPython = Join-Path $projectDir ".venv\Scripts\python.exe"
if (Test-Path -LiteralPath $projectPython -PathType Leaf) {
    $pythonPath = $projectPython
} else {
    $pythonCommand = Get-Command python -ErrorAction Stop
    $pythonPath = $pythonCommand.Source
}
$workDir = Join-Path $projectDir "work\pyinstaller"
New-Item -ItemType Directory -Path $workDir -Force | Out-Null

& $pythonPath -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --windowed `
    --name AN2X `
    --icon (Join-Path $projectDir "app\static\an2x-logo.ico") `
    --distpath $projectDir `
    --workpath (Join-Path $workDir "build") `
    --specpath $workDir `
    --add-data "$(Join-Path $projectDir 'app\static');app\static" `
    --collect-all webview `
    --collect-all pythonnet `
    --collect-all clr_loader `
    desktop.py

if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed with exit code $LASTEXITCODE." }
$exe = Join-Path $projectDir "AN2X.exe"
if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) { throw "Build did not create $exe." }
Get-Item -LiteralPath $exe | Select-Object FullName, Length, LastWriteTime
