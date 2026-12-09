[CmdletBinding()]
param([switch]$Check, [switch]$NoBrowser)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$root = $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$toolsDir = Join-Path $root '.local-tools'
$runtime = Join-Path $toolsDir 'local-run'
$node = Join-Path $toolsDir 'node.exe'
$python = Join-Path $toolsDir 'python/python.exe'
$databaseScript = '.local-tools/pg/node_modules/@electric-sql/pglite-socket/dist/scripts/server.js'
$viteScript = 'node_modules/vite/bin/vite.js'
$frontendUrl = 'http://127.0.0.1:5173'
$apiUrl = 'http://127.0.0.1:8000'
$dbPort = 55433

function Test-LoopbackPort([int]$Port) {
    $client = [System.Net.Sockets.TcpClient]::new()
    try {
        $connection = $client.ConnectAsync('127.0.0.1', $Port)
        return $connection.Wait(250) -and $client.Connected
    } catch {
        return $false
    } finally {
        $client.Dispose()
    }
}

function New-LocalSecret {
    $bytes = New-Object byte[] 24
    $generator = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $generator.GetBytes($bytes)
        return [BitConverter]::ToString($bytes).Replace('-', '').ToLowerInvariant()
    } finally {
        $generator.Dispose()
    }
}

function Start-LocalService($Name, $File, $Arguments, $Directory, $Settings = @{}) {
    $previous = @{}
    try {
        foreach ($key in $Settings.Keys) {
            $previous[$key] = [Environment]::GetEnvironmentVariable($key, 'Process')
            [Environment]::SetEnvironmentVariable($key, $Settings[$key], 'Process')
        }
        Start-Process -FilePath $File -ArgumentList $Arguments -WorkingDirectory $Directory -PassThru `
            -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runtime "$Name.log") `
            -RedirectStandardError (Join-Path $runtime "$Name.error.log")
    } finally {
        foreach ($key in $previous.Keys) {
            [Environment]::SetEnvironmentVariable($key, $previous[$key], 'Process')
        }
    }
}

function Test-AppReady($Url) {
    try {
        (Invoke-RestMethod -Uri "$Url/api/health" -TimeoutSec 2).status -eq 'ready'
    } catch {
        $false
    }
}

function Wait-LocalService($Name, $Process, [scriptblock]$TestReady) {
    $deadline = [DateTime]::UtcNow.AddSeconds(45)
    while ([DateTime]::UtcNow -lt $deadline) {
        if ($Process.HasExited) { break }
        if (& $TestReady) { return }
        Start-Sleep -Milliseconds 350
    }
    throw "$Name failed to start. See the logs in $runtime."
}

foreach ($required in @($node, $python, (Join-Path $root $databaseScript), (Join-Path $frontend $viteScript))) {
    if (!(Test-Path -LiteralPath $required -PathType Leaf)) {
        throw "Missing $required. This launcher uses the Windows portable tools. For another checkout, use Docker Compose as described in README.md."
    }
}

New-Item -ItemType Directory -Path $runtime -Force | Out-Null
$lockPath = Join-Path $runtime 'launcher.lock'
try {
    $lock = [System.IO.File]::Open($lockPath, 'OpenOrCreate', 'ReadWrite', 'None')
} catch [System.IO.IOException] {
    throw "Another Grove launcher is using $runtime. Use its terminal to stop it."
}

$services = @()
try {
    foreach ($port in @($dbPort, 8000, 5173)) {
        if (Test-LoopbackPort $port) {
            throw "Port $port is already in use. Stop the existing service before running Grove."
        }
    }

    $settingsPath = Join-Path $runtime 'settings.json'
    if (!(Test-Path -LiteralPath $settingsPath -PathType Leaf)) {
        @{
            jwt = New-LocalSecret
            admin = New-LocalSecret
            demo = New-LocalSecret
        } | ConvertTo-Json | Set-Content -LiteralPath $settingsPath -Encoding ascii
    }
    $credentials = Get-Content -LiteralPath $settingsPath -Raw | ConvertFrom-Json

    Write-Host 'Starting the demo database...'
    $database = Start-LocalService 'database' $node @(
        $databaseScript, '--db=.local-tools/local-run/data', '--host=127.0.0.1', "--port=$dbPort",
        '--extensions=@electric-sql/pglite-pgvector:vector', '--max-connections=10'
    ) $root
    $services = @($database) + $services
    Wait-LocalService 'Database' $database { Test-LoopbackPort $dbPort }

    Write-Host 'Starting the API...'
    $api = Start-LocalService 'api' $python @(
        '-m', 'uvicorn', 'app.main:app', '--app-dir', '.', '--host', '127.0.0.1', '--port', '8000', '--no-access-log'
    ) $backend @{
        PGHOST = '127.0.0.1'; PGHOSTADDR = '127.0.0.1'; PGPORT = "$dbPort"; PGUSER = 'postgres'
        PGDATABASE = 'postgres'; PGSSLMODE = 'disable'; PGSERVICE = $null; PGOPTIONS = $null
        APP_MODE = 'development'; MIGRATE_ON_START = 'true'; EMBEDDING_MODE = 'demo'; MIN_SIMILARITY = $null
        JWT_SECRET = $credentials.jwt; BOOTSTRAP_ADMIN_EMAIL = 'amit@example.test'
        BOOTSTRAP_ADMIN_PASSWORD = $credentials.admin; DEMO_PASSWORD = $credentials.demo
        LLM_BASE_URL = $null; LLM_MODEL = $null; LLM_API_KEY = $null
        GOOGLE_CLIENT_ID = $null; GOOGLE_CLIENT_SECRET = $null
    }
    $services = @($api) + $services
    Wait-LocalService 'API' $api { Test-AppReady $apiUrl }

    Write-Host 'Starting the frontend...'
    $web = Start-LocalService 'frontend' $node @(
        $viteScript, '--host', '127.0.0.1', '--port', '5173', '--strictPort'
    ) $frontend
    $services = @($web) + $services
    Wait-LocalService 'Frontend' $web { Test-AppReady $frontendUrl }
    $page = Invoke-WebRequest -Uri "$frontendUrl/" -TimeoutSec 5 -UseBasicParsing
    if ($page.StatusCode -ne 200 -or $page.Content -notmatch '<div id="root"></div>') {
        throw "Grove's frontend did not load. See the logs in $runtime."
    }
    Write-Host "Grove is ready at $frontendUrl"
    if ($Check) { return }

    Write-Host "Admin: amit@example.test / $($credentials.admin)"
    Write-Host "Demo: rahul@example.test or priya@example.test / $($credentials.demo)"
    Write-Host 'Keep this terminal open. Press Ctrl+C to stop Grove.'
    if (!$NoBrowser) {
        try {
            Start-Process $frontendUrl
        } catch {
            Write-Warning "The browser did not open automatically. Open $frontendUrl manually."
        }
    }
    while ($true) {
        if ($services | Where-Object { $_.HasExited }) {
            throw "A Grove service stopped. See the logs in $runtime."
        }
        Start-Sleep -Seconds 1
    }
} finally {
    foreach ($service in $services) {
        if (!$service.HasExited) {
            try {
                $service.Kill()
                if (!$service.WaitForExit(5000)) { Write-Warning "Process $($service.Id) did not exit." }
            } catch {
                if (!$service.HasExited) { Write-Warning "Could not stop process $($service.Id)." }
            }
        }
        $service.Dispose()
    }
    $lock.Dispose()
}
