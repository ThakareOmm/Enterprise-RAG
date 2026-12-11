[CmdletBinding()]
param([switch]$Check, [switch]$NoBrowser, [switch]$Stop, [switch]$GoogleDrive)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$root = $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$toolsDir = Join-Path $root '.local-tools'
$runtime = Join-Path $toolsDir 'local-run'
$node = Join-Path $toolsDir 'node.exe'
$python = Join-Path $toolsDir 'python/python.exe'
$databaseProgram = 'node_modules/@electric-sql/pglite-socket/dist/scripts/server.js'
$databaseScript = ".local-tools/pg/$databaseProgram"
$viteScript = 'node_modules/vite/bin/vite.js'
$frontendUrl = 'http://127.0.0.1:5173'
$apiUrl = 'http://127.0.0.1:8000'
$dbPort = 55433
$startedAt = [DateTime]::UtcNow
$lockPath = Join-Path $runtime 'launcher.lock'
$stopPath = Join-Path $runtime 'stop.request'

function Get-LauncherLock {
    try {
        [System.IO.File]::Open($lockPath, 'OpenOrCreate', 'ReadWrite', 'None')
    } catch [System.IO.IOException] {
        $cause = $_.Exception
        if ($cause.InnerException -is [System.IO.IOException]) { $cause = $cause.InnerException }
        if (($cause.HResult -band 0xffff) -notin @(32, 33)) { throw }
    }
}

function Test-StopRequested {
    $request = Get-Item -LiteralPath $stopPath -ErrorAction SilentlyContinue
    $request -and $request.LastWriteTimeUtc -ge $startedAt
}

function Open-Frontend {
    if ($NoBrowser -or $Check) { return }
    try {
        Start-Process $frontendUrl
    } catch {
        Write-Warning "The browser did not open automatically. Open $frontendUrl manually."
    }
}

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

function Find-BasePython {
    $candidates = @(
        @{ Name = 'py.exe'; Arguments = @('-3.12') },
        @{ Name = 'python.exe'; Arguments = @() },
        @{ Name = 'py.exe'; Arguments = @('-3') }
    )
    foreach ($candidate in $candidates) {
        $command = Get-Command $candidate.Name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if (!$command) { continue }
        $arguments = $candidate.Arguments
        try {
            $path = & $command.Source @arguments -c 'import sys; assert sys.version_info >= (3, 10); print(sys.executable)' 2>$null
            if ($LASTEXITCODE -eq 0 -and $path -and (Test-Path -LiteralPath $path -PathType Leaf)) { return $path }
        } catch {
            # A missing Python version or a Windows Store alias can reject the probe.
        }
    }
    throw 'Install Python 3.12 (winget install -e --id Python.Python.3.12), open a new PowerShell window, and run this launcher again.'
}

function Invoke-LocalSetup($Command, [string[]]$Arguments, $Directory, $Description) {
    Write-Host "$Description..."
    Push-Location -LiteralPath $Directory
    try {
        & $Command @Arguments
        if ($LASTEXITCODE -ne 0) { throw "$Description failed (exit code $LASTEXITCODE). See the output above." }
    } finally {
        Pop-Location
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
        if (Test-StopRequested) { throw 'Grove startup was stopped.' }
        if ($Process.HasExited) { break }
        if (& $TestReady) { return }
        Start-Sleep -Milliseconds 350
    }
    throw "$Name failed to start. See the logs in $runtime."
}

if ($Stop -and !(Test-Path -LiteralPath $runtime -PathType Container)) {
    Write-Host 'Grove is already stopped.'
    return
}

New-Item -ItemType Directory -Path $runtime -Force | Out-Null
$lock = Get-LauncherLock
if ($Stop) {
    if (!$lock) {
        [System.IO.File]::WriteAllText($stopPath, '')
        $deadline = [DateTime]::UtcNow.AddSeconds(25)
        do {
            Start-Sleep -Milliseconds 250
            $lock = Get-LauncherLock
        } until ($lock -or [DateTime]::UtcNow -ge $deadline)
        if (!$lock) { throw 'The launcher did not respond to the stop request. Close its original terminal.' }
    }
    $lock.Dispose()
    Write-Host 'Grove is stopped.'
    return
}
if (!$lock) {
    if ($GoogleDrive) { throw 'Stop the existing Grove launcher with -Stop before enabling Google Drive.' }
    if ((Test-AppReady $apiUrl) -and (Test-AppReady $frontendUrl)) {
        Write-Host "Grove is already running at $frontendUrl"
        Open-Frontend
        return
    }
    throw 'A Grove launcher holds the lock but is not ready. Wait for startup or run this script with -Stop.'
}

$services = @()
try {
    foreach ($port in @($dbPort, 8000, 5173)) {
        if (Test-LoopbackPort $port) {
            throw "Port $port is already in use. Stop the existing service before running Grove."
        }
    }

    if (!(Test-Path -LiteralPath $node -PathType Leaf)) {
        $node = (Get-Command node.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source
    }
    if (!$node -or [int](& $node -p "process.versions.node.split('.')[0]") -lt 22) {
        throw 'Install Node.js LTS (winget install -e --id OpenJS.NodeJS.LTS), open a new PowerShell window, and run this launcher again.'
    }
    $setupPython = !(Test-Path -LiteralPath $python -PathType Leaf)
    if ($setupPython) {
        $venv = Join-Path $toolsDir 'venv'
        $python = Join-Path $venv 'Scripts/python.exe'
        if (!(Test-Path -LiteralPath $python -PathType Leaf)) {
            $basePython = Find-BasePython
            Invoke-LocalSetup $basePython @('-m', 'venv', $venv) $root 'Creating the local Python environment'
        }
    }

    if (!(Test-Path -LiteralPath (Join-Path $root $databaseScript) -PathType Leaf)) {
        $databaseScript = "tools/local-db/$databaseProgram"
    }
    foreach ($install in @(
        @{ Directory = (Join-Path $root 'tools/local-db'); Entry = (Join-Path $root $databaseScript); Label = 'Installing the local database' },
        @{ Directory = $frontend; Entry = (Join-Path $frontend $viteScript); Label = 'Installing frontend dependencies' }
    )) {
        $stamp = Join-Path $install.Directory 'node_modules/.grove-lock.sha256'
        $hash = (Get-FileHash -LiteralPath (Join-Path $install.Directory 'package-lock.json')).Hash
        $stamped = Test-Path -LiteralPath $stamp -PathType Leaf
        if ((Test-Path -LiteralPath $install.Entry -PathType Leaf) -and
            (!$stamped -or (Get-Content -LiteralPath $stamp -Raw).Trim() -eq $hash)) { continue }

        $npm = (Get-Command npm.cmd -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source
        $npmArguments = @('ci', '--no-audit', '--no-fund')
        if (!$npm) {
            $portableNpm = Join-Path $toolsDir 'package/bin/npm-cli.js'
            if (!(Test-Path -LiteralPath $portableNpm -PathType Leaf)) {
                throw 'npm is missing. Install Node.js LTS with npm and open a new PowerShell window.'
            }
            $npm = $node
            $npmArguments = @($portableNpm) + $npmArguments
        }
        Invoke-LocalSetup $npm $npmArguments $install.Directory $install.Label
        Set-Content -LiteralPath $stamp -Value $hash -Encoding ascii
    }

    if ($setupPython) {
        $requirements = Join-Path $backend 'requirements.txt'
        $stamp = Join-Path $venv '.grove-requirements.sha256'
        $hash = (Get-FileHash -LiteralPath $requirements).Hash
        if (!(Test-Path -LiteralPath $stamp -PathType Leaf) -or (Get-Content -LiteralPath $stamp -Raw).Trim() -ne $hash) {
            Invoke-LocalSetup $python @('-m', 'pip', 'install', '--disable-pip-version-check', '-r', $requirements) $backend 'Installing backend dependencies'
            Set-Content -LiteralPath $stamp -Value $hash -Encoding ascii
        }
    }

    $driveClientId = $null
    $driveClientSecret = $null
    $driveCallback = $null
    if ($GoogleDrive) {
        $driveClientId = $env:GOOGLE_CLIENT_ID
        if (!$driveClientId) { $driveClientId = Read-Host 'Google OAuth client ID' }
        $driveClientSecret = $env:GOOGLE_CLIENT_SECRET
        if (!$driveClientSecret) {
            $secureSecret = Read-Host 'Google OAuth client secret' -AsSecureString
            $driveClientSecret = [pscredential]::new('google-oauth', $secureSecret).GetNetworkCredential().Password
        }
        if ([string]::IsNullOrWhiteSpace($driveClientId) -or [string]::IsNullOrWhiteSpace($driveClientSecret)) {
            throw 'Enter both the Google OAuth client ID and client secret.'
        }
        $driveClientId = $driveClientId.Trim()
        $driveClientSecret = $driveClientSecret.Trim()
        $driveCallback = "$frontendUrl/api/drive/callback"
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
        GOOGLE_CLIENT_ID = $driveClientId; GOOGLE_CLIENT_SECRET = $driveClientSecret; GOOGLE_REDIRECT_URI = $driveCallback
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
    if ($GoogleDrive) { Write-Host "Google Drive callback $driveCallback" }
    if ($Check) { return }

    Write-Host "Admin: amit@example.test / $($credentials.admin)"
    Write-Host "Demo: rahul@example.test or priya@example.test / $($credentials.demo)"
    Write-Host 'Keep this terminal open. Press Ctrl+C to stop Grove.'
    Open-Frontend
    while (!(Test-StopRequested)) {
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
