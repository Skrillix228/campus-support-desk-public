param(
    [Parameter(Mandatory)]
    [ValidateSet('backend', 'frontend', 'desktop')]
    [string]$Target
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $projectRoot
try {
    switch ($Target) {
        'backend' {
            $apiPort = 8000
            if (Test-Path -LiteralPath '.env') {
                $configuredPort = Select-String -LiteralPath '.env' -Pattern '^UNIDESK_API_PORT=(\d+)$'
                if ($configuredPort) {
                    $apiPort = [int]($configuredPort | Select-Object -Last 1).Matches[0].Groups[1].Value
                }
            }
            if ($env:UNIDESK_API_PORT) {
                $apiPort = [int]$env:UNIDESK_API_PORT
            }
            Set-Location -LiteralPath 'backend'
            & '.\.venv\Scripts\python.exe' -m uvicorn app.main:app --host 127.0.0.1 --port $apiPort --reload
        }
        'frontend' { npm.cmd --prefix apps/desktop run dev }
        'desktop' { npm.cmd --prefix apps/desktop run desktop:dev }
    }
    $commandExit = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $commandExit
