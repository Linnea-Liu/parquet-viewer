# Build Parquet Viewer as a standalone Windows app (PyInstaller, onedir).
# Usage (project root): powershell -ExecutionPolicy Bypass -File build.ps1 [-Shortcut] [-Associate]
#   -Shortcut   create a desktop shortcut
#   -Associate  register "Open with Parquet Viewer" for .parquet/.parq/.pq (current user only, no admin)
param([switch]$Shortcut, [switch]$Associate)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$py = Join-Path $PSScriptRoot ".venv-build\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Host "Creating build venv .venv-build ..."
    python -m venv .venv-build
    & $py -m pip install --upgrade pip
    & $py -m pip install "PySide6-Essentials==6.9.2" "shiboken6==6.9.2" pyarrow pandas matplotlib pyinstaller
}

& $py tools\make_icon.py
& $py -m PyInstaller --noconfirm --clean ParquetViewer.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed" }

$exe = Join-Path $PSScriptRoot "dist\ParquetViewer\ParquetViewer.exe"
Write-Host "Build finished: $exe"

if ($Shortcut) {
    $desktop = [Environment]::GetFolderPath("Desktop")
    $shell = New-Object -ComObject WScript.Shell
    $lnk = $shell.CreateShortcut((Join-Path $desktop "Parquet Viewer.lnk"))
    $lnk.TargetPath = $exe
    $lnk.WorkingDirectory = Split-Path $exe
    $lnk.IconLocation = "$exe,0"
    $lnk.Description = "Parquet Viewer"
    $lnk.Save()
    Write-Host "Desktop shortcut created"
}

if ($Associate) {
    $progId = "ParquetViewer.File"
    $classes = "HKCU:\Software\Classes"
    New-Item -Path "$classes\$progId\DefaultIcon" -Force | Out-Null
    New-Item -Path "$classes\$progId\shell\open\command" -Force | Out-Null
    Set-ItemProperty -Path "$classes\$progId" -Name "(default)" -Value "Parquet File"
    Set-ItemProperty -Path "$classes\$progId\DefaultIcon" -Name "(default)" -Value "`"$exe`",0"
    Set-ItemProperty -Path "$classes\$progId\shell\open\command" -Name "(default)" -Value "`"$exe`" `"%1`""
    foreach ($ext in ".parquet", ".parq", ".pq") {
        New-Item -Path "$classes\$ext\OpenWithProgids" -Force | Out-Null
        New-ItemProperty -Path "$classes\$ext\OpenWithProgids" -Name $progId -Value "" -PropertyType String -Force | Out-Null
    }
    Write-Host "Registered 'Open with' for .parquet/.parq/.pq"
}
