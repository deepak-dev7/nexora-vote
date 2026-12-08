param([switch]$SkipInstaller)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$nexoraPython = Join-Path $PWD '.venv/Scripts/python.exe'
if (!(Test-Path -LiteralPath $nexoraPython)) {
    throw 'Create .venv and install requirements-dev.txt before building.'
}
& $nexoraPython scripts/fetch_models.py
if ($LASTEXITCODE) { throw 'Model verification failed.' }
& $nexoraPython -m PyInstaller --noconfirm --clean installer/nexora.spec
if ($LASTEXITCODE) { throw 'PyInstaller failed.' }
if ($SkipInstaller) { return }
$compiler = Get-Command ISCC.exe -ErrorAction SilentlyContinue
$inno = if ($compiler) { $compiler.Source } else { Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6/ISCC.exe' }
if (!(Test-Path -LiteralPath $inno)) {
    Write-Warning 'Inno Setup was not found. The application bundle is in dist/NEXORA Vote.'
    return
}
& $inno /Qp installer/nexora.iss
if ($LASTEXITCODE) { throw 'Inno Setup failed.' }
