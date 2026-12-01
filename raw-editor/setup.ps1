$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    if (-not (Get-Command node.exe -ErrorAction SilentlyContinue)) { throw 'Install Node.js 22+ first.' }
    $nodeVersion = & node.exe --version
    if ($nodeVersion -notmatch '^v(\d+)\.' -or [int]$Matches[1] -lt 22) { throw 'Install Node.js 22+ first.' }
    foreach ($toolName in @('ffmpeg','ffprobe')) {
        if (-not (Get-Command $toolName -ErrorAction SilentlyContinue) -and -not (Test-Path -LiteralPath "../tools/ffmpeg/$toolName.exe")) {
            throw "Install $toolName and add it to PATH before running setup."
        }
    }
    if (-not (Test-Path -LiteralPath '.venv/Scripts/python.exe')) {
        & py -3.12 -m venv .venv
        if ($LASTEXITCODE) { throw 'Cannot create the Python 3.12 environment.' }
    }
    & ./.venv/Scripts/python.exe -m pip install -r requirements.txt
    if ($LASTEXITCODE) { throw 'Cannot install Python packages.' }
    & npm.cmd ci --no-audit --no-fund
    if ($LASTEXITCODE) { throw 'Cannot install Node packages.' }
    $env:DO_NOT_TRACK = '1'
    & node.exe ./node_modules/hyperframes/dist/cli.js browser ensure
    if ($LASTEXITCODE) { throw 'Cannot prepare the render browser.' }
    Write-Host 'Ready. Start Mo-Dung-Video-Tho.bat from the PhongBanAI folder.'
} finally {
    Pop-Location
}
