param(
    [switch]$SkipTests,
    [switch]$SkipIcon
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not $SkipTests) {
    Write-Host "Running test suite..."
    & .venv\Scripts\python.exe -m pytest -q
}

if (-not (Get-Command pyinstaller -ErrorAction SilentlyContinue)) {
    Write-Host "Installing PyInstaller..."
    & .venv\Scripts\python.exe -m pip install pyinstaller
}

if (-not $SkipIcon) {
    Write-Host "Generating icon..."
    & .venv\Scripts\python.exe tools\make_icon.py
}

Write-Host "Building 02 with PyInstaller..."
& .venv\Scripts\python.exe -m PyInstaller `
    --noconfirm `
    --clean `
    --specpath . `
    --distpath dist\02 `
    --workpath build\02 `
    02.spec

Write-Host "Build output: dist\02\02.exe"
Write-Host "Run: dist\02\02.exe --ui"
