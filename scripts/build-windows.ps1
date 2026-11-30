param([switch]$UseInstalledDependencies)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$desktop = Join-Path $root 'apps/desktop'
$python = Join-Path $backend '.venv/Scripts/python.exe'

if (-not (Test-Path -LiteralPath $python)) {
    py -3.12 -m venv (Join-Path $backend '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Python virtual environment creation failed.' }
}
@'
import struct, sys
assert sys.platform == "win32" and sys.version_info[:2] == (3, 12) and struct.calcsize("P") == 8
'@ | & $python -
if ($LASTEXITCODE -ne 0) { throw 'Windows x64 and Python 3.12 x64 are required.' }

Push-Location -LiteralPath $backend
try {
    & $python -m pip install -r requirements-build.txt
    if ($LASTEXITCODE -ne 0) { throw 'Backend build dependency installation failed.' }
    & $python -m PyInstaller --noconfirm --distpath dist --workpath dist/pyinstaller-work packaging/unidesk_backend.spec
    if ($LASTEXITCODE -ne 0) { throw 'PyInstaller build failed.' }
} finally {
    Pop-Location
}

Push-Location -LiteralPath $desktop
try {
    if (-not $UseInstalledDependencies) {
        npm.cmd ci
        if ($LASTEXITCODE -ne 0) { throw 'npm ci failed.' }
    }
    npm.cmd run build
    if ($LASTEXITCODE -ne 0) { throw 'Desktop compilation failed.' }
    $builderArgs = @('--win', 'nsis', '--x64', '--publish', 'never')
    $electronDist = 'node_modules/electron/dist'
    if (Test-Path -LiteralPath "$electronDist/version") {
        $electronVersion = (Get-Content -Raw -LiteralPath 'node_modules/electron/package.json' | ConvertFrom-Json).version
        if ((Get-Content -Raw -LiteralPath "$electronDist/version").Trim() -eq $electronVersion) {
            $builderArgs += "--config.electronDist=$electronDist"
        }
    }
    # Resolve the pinned toolset with Builder, then use its native executable.
    # The Windows .cmd entry point can corrupt the quoted NSIS commands.
    $originalNsisDir = $env:ELECTRON_BUILDER_NSIS_DIR
    try {
        if (-not $originalNsisDir) {
            $toolset = @'
const { dirname, join } = require('node:path')
const { getMakeNsisPath } = require('./node_modules/app-builder-lib/out/toolsets/windows.js')
getMakeNsisPath('1.2.1').then(({ path }) => {
    console.log('NSIS_DIRECTORY=' + join(dirname(path), 'windows'))
}).catch(error => { console.error(error.message); process.exitCode = 1 })
'@ | node -
            if ($LASTEXITCODE -ne 0) { throw 'Pinned NSIS toolset download failed.' }
            $toolsetLine = $toolset | Where-Object { $_ -like 'NSIS_DIRECTORY=*' } | Select-Object -Last 1
            if (-not $toolsetLine) { throw 'Pinned NSIS toolset path was not found.' }
            $env:ELECTRON_BUILDER_NSIS_DIR = $toolsetLine.Substring('NSIS_DIRECTORY='.Length)
            if (-not (Test-Path -LiteralPath (Join-Path $env:ELECTRON_BUILDER_NSIS_DIR 'Bin/makensis.exe'))) {
                throw 'Native NSIS compiler not found.'
            }
        }
        npm.cmd exec -- electron-builder @builderArgs
        if ($LASTEXITCODE -ne 0) { throw 'NSIS installer build failed.' }
    } finally {
        $env:ELECTRON_BUILDER_NSIS_DIR = $originalNsisDir
    }
} finally {
    Pop-Location
}
