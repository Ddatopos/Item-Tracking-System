param(
    [Parameter(Mandatory=$true)][string]$PythonExe,
    [Parameter(Mandatory=$true)][string]$OutputDirectory
)
$ErrorActionPreference = 'Stop'
$projectDir = Split-Path -Parent $PSScriptRoot
$PythonExe = (Resolve-Path -LiteralPath $PythonExe).Path
$OutputDirectory = [System.IO.Path]::GetFullPath($OutputDirectory)
if (Test-Path -LiteralPath (Join-Path $OutputDirectory 'ItemTrackingYolo')) {
    throw 'Worker output already exists; choose a new output directory.'
}
$stage = Join-Path $projectDir ('desktop\build\yolo-' + [guid]::NewGuid().ToString('N'))
$base = (& $PythonExe -c 'import sys; print(sys.base_prefix)').Trim()
if ($LASTEXITCODE -ne 0) { throw 'Could not inspect the YOLO Python environment.' }
$binaries = @()
foreach ($name in @('ffi.dll','libexpat.dll','liblzma.dll','libbz2.dll','sqlite3.dll','libssl-3-x64.dll','libcrypto-3-x64.dll')) {
    $path = Join-Path $base ('Library\bin\' + $name)
    if (Test-Path -LiteralPath $path) { $binaries += @('--add-binary', "$path;.") }
}
& $PythonExe -m PyInstaller --noconfirm --clean --onedir --console --name ItemTrackingYolo `
    --distpath $OutputDirectory --workpath (Join-Path $stage 'work') --specpath (Join-Path $stage 'spec') `
    --paths (Join-Path $projectDir 'backend') --collect-all ultralytics `
    --exclude-module tensorboard --exclude-module IPython --exclude-module pytest `
    @binaries (Join-Path $projectDir 'backend\tracking\yolo_worker.py')
if ($LASTEXITCODE -ne 0) { throw 'YOLO worker packaging failed; diagnostic staging files were preserved.' }
Write-Host ('Worker created: ' + (Join-Path $OutputDirectory 'ItemTrackingYolo\ItemTrackingYolo.exe'))
