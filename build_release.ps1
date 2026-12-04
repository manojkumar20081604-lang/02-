param(
    [switch]$SkipTests,
    [switch]$SkipIcon,
    [switch]$SkipBuild,
    [string]$CodeSignCert = "",
    [string]$CodeSignHashAlgorithm = "sha256"
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

# ---------------------------------------------------------------------------
# Banner
# ---------------------------------------------------------------------------
Write-Host "=============================================="
Write-Host " 02 Release Build"
Write-Host "=============================================="
Write-Host ""

# ---------------------------------------------------------------------------
# Step 1: Run tests
# ---------------------------------------------------------------------------
if (-not $SkipTests) {
    Write-Host "Running test suite..."
    & .venv\Scripts\python.exe -m pytest -q
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Tests failed. Aborting build."
        exit 1
    }
    Write-Host "All tests passed."
    Write-Host ""
}

# ---------------------------------------------------------------------------
# Step 2: Install PyInstaller if missing
# ---------------------------------------------------------------------------
if (-not (Get-Command pyinstaller -ErrorAction SilentlyContinue)) {
    Write-Host "Installing PyInstaller..."
    & .venv\Scripts\python.exe -m pip install pyinstaller
}

# ---------------------------------------------------------------------------
# Step 3: Generate icon
# ---------------------------------------------------------------------------
if (-not $SkipIcon) {
    Write-Host "Generating icon..."
    & .venv\Scripts\python.exe tools\make_icon.py
}

# ---------------------------------------------------------------------------
# Step 4: Build with PyInstaller
# ---------------------------------------------------------------------------
if (-not $SkipBuild) {
    Write-Host "Building 02 with PyInstaller..."
    & .venv\Scripts\python.exe -m PyInstaller `
        --noconfirm `
        --clean `
        --specpath . `
        --distpath dist\02 `
        --workpath build\02 `
        02.spec

    if ($LASTEXITCODE -ne 0) {
        Write-Error "PyInstaller build failed."
        exit 1
    }

    Write-Host "Build output: dist\02\02.exe"
}

# ---------------------------------------------------------------------------
# Step 5: Code signing (optional)
# ---------------------------------------------------------------------------
if ($CodeSignCert) {
    Write-Host "Signing executable with certificate: $CodeSignCert"
    & signtool sign /f $CodeSignCert `
        /t http://timestamp.digicert.com `
        /fd $CodeSignHashAlgorithm `
        "dist\02\02.exe"

    if ($LASTEXITCODE -ne 0) {
        Write-Error "Code signing failed."
        exit 1
    }

    # Verify signature
    Write-Host "Verifying signature..."
    & signtool verify /v "dist\02\02.exe"
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Signature verification failed."
        exit 1
    }
    Write-Host "Signature verified."
} else {
    Write-Host ""
    Write-Host "WARNING: No code-signing certificate provided."
    Write-Host "  The executable will be UNSIGNED."
    Write-Host "  Windows Application Control (AppLocker/Device Guard) may block it."
    Write-Host "  To sign, provide a certificate with -CodeSignCert <path>."
    Write-Host ""
}

# ---------------------------------------------------------------------------
# Step 6: Done
# ---------------------------------------------------------------------------
Write-Host ""
Write-Host "=============================================="
Write-Host "  Build complete!"
Write-Host "=============================================="
Write-Host "  Executable:  dist\02\02.exe"
Write-Host "  Run:         .venv\Scripts\python.exe -m PyInstaller --help"
Write-Host "  Run exe:     dist\02\02.exe --ui"
Write-Host "  Diagnose:    dist\02\02.exe --diagnose"