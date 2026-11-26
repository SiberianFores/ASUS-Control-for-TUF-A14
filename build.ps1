# ---------------------------------------------------------------------------
# ASUSControl - one file Windows release build
#
#   .\build.ps1              build the executable and the release archive
#   .\build.ps1 -NoZip       build the executable only
#   .\build.ps1 -SkipDeps    do not try to install PyInstaller
# ---------------------------------------------------------------------------
[CmdletBinding()]
param(
    [switch]$NoZip,
    [switch]$SkipDeps
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$version = (Get-Content (Join-Path $root 'src\asuscontrol\version.py') |
            Select-String -Pattern '^VERSION = "([^"]+)"').Matches.Groups[1].Value
if (-not $version) { $version = '1.0.0' }
Write-Host "ASUSControl build $version" -ForegroundColor Cyan

if (-not $SkipDeps) {
    python -c "import PyInstaller" 2>$null
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'Installing PyInstaller...' -ForegroundColor Yellow
        python -m pip install --quiet --upgrade pyinstaller
    }
}

if (Test-Path (Join-Path $root 'build')) { Remove-Item (Join-Path $root 'build') -Recurse -Force }
if (Test-Path (Join-Path $root 'dist\ASUSControl.exe')) { Remove-Item (Join-Path $root 'dist\ASUSControl.exe') -Force }

$args = @(
    '--noconfirm', '--clean', '--onefile', '--windowed',
    '--uac-admin',
    '--name', 'ASUSControl',
    '--icon', 'assets\icon.ico',
    '--version-file', 'assets\version_info.txt',
    '--add-data', 'assets\icon.png;assets',
    '--paths', 'src',
    '--exclude-module', 'numpy',
    '--exclude-module', 'pandas',
    '--exclude-module', 'PIL',
    '--exclude-module', 'unittest',
    '--exclude-module', 'pydoc',
    'src\asuscontrol_launcher.py'
)
python -m PyInstaller @args
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed' }

$exe = Join-Path $root 'dist\ASUSControl.exe'
if (-not (Test-Path $exe)) { throw 'executable not produced' }
$size = [math]::Round((Get-Item $exe).Length / 1MB, 1)
Write-Host "Built dist\ASUSControl.exe ($size MB)" -ForegroundColor Green

if ($NoZip) { return }

$stage = Join-Path $root "dist\ASUSControl-$version-win64"
if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
New-Item -ItemType Directory -Path $stage | Out-Null
Copy-Item $exe $stage
Copy-Item 'README.md' $stage
Copy-Item 'README.zh-CN.md' $stage
Copy-Item 'LICENSE' $stage
Copy-Item 'CHANGELOG.md' $stage
Copy-Item 'ORIGINALITY_DECLARATION.md' $stage
Copy-Item 'docs' $stage -Recurse
$zip = Join-Path $root "dist\ASUSControl-$version-win64.zip"
if (Test-Path $zip) { Remove-Item $zip -Force }
Compress-Archive -Path (Join-Path $stage '*') -DestinationPath $zip -CompressionLevel Optimal
Write-Host "Packaged $zip" -ForegroundColor Green
