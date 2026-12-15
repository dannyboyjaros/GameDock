# Build a standalone Windows build and (optionally) the installer.
#
#   .\build.ps1                 build folder + portable zip + installer
#   .\build.ps1 -SkipInstaller  build folder + portable zip only
#
param(
    [switch]$SkipInstaller,
    [switch]$NoZip
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

Write-Host "==> Creating icon" -ForegroundColor Cyan
python tools\make_icon.py

Write-Host "==> Running PyInstaller" -ForegroundColor Cyan
python -m PyInstaller --noconfirm --clean GameDock.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

$dist = Join-Path $root "dist\GameDock"
if (-not (Test-Path (Join-Path $dist "GameDock.exe"))) {
    throw "GameDock.exe was not produced"
}

if (-not $NoZip) {
    Write-Host "==> Creating portable zip" -ForegroundColor Cyan
    $zip = Join-Path $root "dist\GameDock-1.2.0-portable.zip"
    if (Test-Path $zip) { Remove-Item $zip -Force }
    Compress-Archive -Path (Join-Path $dist "*") -DestinationPath $zip -CompressionLevel Optimal
    Write-Host "    $zip"
}

if (-not $SkipInstaller) {
    $isccPath = $null
    $iscc = Get-Command iscc.exe -ErrorAction SilentlyContinue
    if ($iscc) { $isccPath = $iscc.Source }
    if (-not $isccPath) {
        $candidates = @(
            "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
            "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
            "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
        )
        foreach ($candidate in $candidates) {
            if (Test-Path $candidate) { $isccPath = $candidate; break }
        }
    }
    if (-not $isccPath) {
        Write-Warning "Inno Setup (ISCC.exe) was not found - skipping installer. Install it from https://jrsoftware.org/isinfo.php and run: iscc installer\GameDock.iss"
    } else {
        Write-Host "==> Building installer" -ForegroundColor Cyan
        & $isccPath "installer\GameDock.iss"
        if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed" }
    }
}

Write-Host "Done." -ForegroundColor Green
Write-Host "  App:     $dist\GameDock.exe"
Write-Host "  Installer folder: $(Join-Path $root 'dist\installer')"
