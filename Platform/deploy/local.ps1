# 使用 PowerShell 7 启停本机 Nginx 和 FastAPI，PostgreSQL 由调用方管理。
[CmdletBinding()]
param(
    [Parameter(Mandatory, Position = 0)][ValidateSet('Start', 'Stop', 'Health')][string]$Action,
    [string]$Python = "$PSScriptRoot/../backend/.venv/Scripts/python.exe",
    [string]$Nginx = 'nginx.exe',
    [string]$Runtime = "$env:LOCALAPPDATA/StepPlatformSimulation",
    [ValidateRange(1024,65535)][int]$Port = 8080,
    [ValidateRange(1024,65535)][int]$BackendPort = 8000,
    [ValidateRange(1024,256000000)][int]$FormLimit = 8000000,
    [string]$Certificate,
    [string]$CertificateKey
)

$ErrorActionPreference = 'Stop'
$Platform = (Resolve-Path "$PSScriptRoot/..").Path
$Runtime = (New-Item -Path $Runtime -ItemType Directory -Force).FullName
$StateFile = Join-Path $Runtime 'state.json'
$StopFile = Join-Path $Runtime 'stop-backend'

function Invoke-Checked([string]$Executable, [string[]]$Arguments) {
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) { throw "外部命令失败（退出码 $LASTEXITCODE）。" }
}

function Format-NginxPath([string]$Path) {
    $resolved = (Resolve-Path -LiteralPath $Path).Path
    if ($resolved -match '["$\r\n]') { throw 'Nginx 路径不能包含双引号、美元符号或换行。' }
    return $resolved.Replace('\', '/')
}

function Save-State($State) {
    $temporary = "$StateFile.tmp"
    $State | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $temporary -Encoding utf8NoBOM
    [IO.File]::Move($temporary, $StateFile, $true)
}

function New-Record($Process) {
    return @{ Id = $Process.Id; Started = $Process.StartTime.ToUniversalTime().Ticks.ToString() }
}

function Get-OwnedProcess($Record) {
    if (!$Record) { return }
    $process = Get-Process -Id $Record.Id -ErrorAction SilentlyContinue
    if ($process -and $process.StartTime.ToUniversalTime().Ticks.ToString() -eq $Record.Started) { return $process }
}

function Get-Health($State) {
    if (!(Get-OwnedProcess $State.Proxy) -or !(Get-OwnedProcess $State.Backend)) {
        throw '仿真代理或后端进程已退出。'
    }
    $health = Invoke-RestMethod "$($State.Origin)/health" -TimeoutSec 3 -MaximumRedirection 0
    $page = Invoke-WebRequest "$($State.Origin)/" -TimeoutSec 3 -MaximumRedirection 0
    if ($health.status -ne 'ok' -or $page.Content -notmatch '/assets/') { throw '数据库或静态产物检查失败。' }
    return @{ origin = $State.Origin; database = $health.status; frontend = $page.StatusCode }
}

function Stop-Simulation($State) {
    $proxy = Get-OwnedProcess $State.Proxy
    $backend = Get-OwnedProcess $State.Backend
    if ($proxy) {
        Invoke-Checked $State.Nginx @('-p', $State.Prefix, '-c', 'nginx.conf', '-s', 'quit')
        if (!$proxy.WaitForExit(10000)) { throw 'Nginx 仍在退出，可再次执行 Stop。' }
    }
    if ($backend) {
        New-Item -Path $StopFile -ItemType File -Force | Out-Null
        if (!$backend.WaitForExit(190000)) { throw '后端仍在等待在途任务，可再次执行 Stop。' }
    }
    Remove-Item -LiteralPath $StateFile, $StopFile -ErrorAction SilentlyContinue
}

function Start-Simulation {
    if (Test-Path -LiteralPath $StateFile) { throw '已有仿真状态，先执行 Health 或 Stop。' }
    if ($Port -eq $BackendPort) { throw '代理与后端端口必须不同。' }
    if ([bool]$Certificate -ne [bool]$CertificateKey) { throw '证书和私钥必须成对传入。' }
    foreach ($variable in 'DATABASE_URL', 'MODEL_VAULT', 'AUTH_PEPPER', 'JWT_SECRET') {
        if (![Environment]::GetEnvironmentVariable("STEP_PLATFORM_$variable")) { throw "请先设置 STEP_PLATFORM_$variable。" }
    }
    if (!$env:STEP_PLATFORM_DATABASE_URL.StartsWith('postgresql+psycopg://')) { throw '仿真环境需要 PostgreSQL。' }
    foreach ($candidate in $Port, $BackendPort) {
        $socket = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, $candidate)
        $socket.ExclusiveAddressUse = $true
        try { $socket.Start() } finally { $socket.Stop() }
    }
    $pythonPath = (Get-Command $Python -CommandType Application).Source
    $nginxPath = (Get-Command $Nginx -CommandType Application).Source
    $env:STEP_PLATFORM_MODEL_VAULT = (New-Item -ItemType Directory -Path $env:STEP_PLATFORM_MODEL_VAULT -Force).FullName
    $env:PYTHONPATH = "$Platform/backend"
    $env:STEP_PLATFORM_RUN_QUEUE_WORKERS = 'true'
    if (!$env:OPENBLAS_NUM_THREADS) { $env:OPENBLAS_NUM_THREADS = '1' }
    $bodyLimit = if ($env:STEP_PLATFORM_MAX_UPLOAD_REQUEST_BYTES) {
        [long]::Parse($env:STEP_PLATFORM_MAX_UPLOAD_REQUEST_BYTES, [Globalization.CultureInfo]::InvariantCulture)
    } else { 256000000L }
    if ($bodyLimit -lt 1024) { throw '仿真请求体上限至少为 1024 字节。' }
    $tlsListen = ''
    $tlsConfig = ''
    $scheme = 'http'
    if ($Certificate) {
        $cert = Format-NginxPath $Certificate
        $key = Format-NginxPath $CertificateKey
        $tlsListen = ' ssl'
        $tlsConfig = "ssl_certificate ""$cert""; ssl_certificate_key ""$key""; ssl_protocols TLSv1.2 TLSv1.3;"
        $scheme = 'https'
    }
    Invoke-Checked 'npm.cmd' @('--prefix', "$Platform/frontend", 'run', 'build')
    New-Item -Path (Join-Path $Runtime 'logs'), (Join-Path $Runtime 'temp') -ItemType Directory -Force | Out-Null
    $prefix = (Format-NginxPath $Runtime).TrimEnd('/') + '/'
    $template = Get-Content -LiteralPath "$PSScriptRoot/nginx.conf.template" -Raw -Encoding utf8
    $template.Replace('@LISTEN_PORT@', "$Port").Replace('@BACKEND_PORT@', "$BackendPort").
        Replace('@TLS_LISTEN@', $tlsListen).Replace('@TLS_CONFIG@', $tlsConfig).
        Replace('@BODY_LIMIT@', "$bodyLimit").Replace('@FORM_LIMIT@', "$([Math]::Min($FormLimit, $bodyLimit))").
        Replace('@DIST@', (Format-NginxPath "$Platform/frontend/dist")) |
        Set-Content -LiteralPath (Join-Path $Runtime 'nginx.conf') -Encoding utf8NoBOM
    Invoke-Checked $nginxPath @('-p', $prefix, '-c', 'nginx.conf', '-t')
    Invoke-Checked $pythonPath @('-m', 'alembic', '-c', "$Platform/backend/alembic.ini", 'upgrade', 'head')
    Remove-Item -LiteralPath $StopFile -ErrorAction SilentlyContinue
    $state = @{ Origin = ('{0}://127.0.0.1:{1}' -f $scheme, $Port); Nginx = $nginxPath; Prefix = $prefix; Proxy = $null; Backend = $null }
    Save-State $state
    try {
        $start = @{
            FilePath = $pythonPath
            ArgumentList = ('"{0}" {1} "{2}"' -f "$PSScriptRoot/local_backend.py", $BackendPort, $StopFile)
            WindowStyle = 'Hidden'
            PassThru = $true
            RedirectStandardOutput = (Join-Path $Runtime 'backend.out.log')
            RedirectStandardError = (Join-Path $Runtime 'backend.error.log')
        }
        $backend = Start-Process @start
        $state.Backend = New-Record $backend
        Save-State $state
        $proxy = Start-Process -FilePath $nginxPath -ArgumentList ('-p "{0}" -c nginx.conf' -f $prefix) -WindowStyle Hidden -PassThru
        $state.Proxy = New-Record $proxy
        Save-State $state
        $clock = [Diagnostics.Stopwatch]::StartNew()
        do {
            try { return Get-Health $state } catch {}
            if (!(Get-OwnedProcess $state.Proxy) -or !(Get-OwnedProcess $state.Backend)) { break }
            Start-Sleep -Milliseconds 250
        } while ($clock.Elapsed.TotalSeconds -lt 45)
        throw "仿真未就绪。请查看 $Runtime 中的日志。HTTPS 证书须被系统信任并覆盖 127.0.0.1。"
    } catch {
        try { Stop-Simulation $state } catch { Write-Warning $_.Exception.Message }
        throw
    }
}

$lock = [IO.File]::Open((Join-Path $Runtime 'lifecycle.lock'), 'OpenOrCreate', 'ReadWrite', 'None')
try {
    if ($Action -eq 'Start') {
        Start-Simulation
    } elseif (Test-Path -LiteralPath $StateFile) {
        $state = Get-Content -LiteralPath $StateFile -Raw | ConvertFrom-Json -AsHashtable
        if ($Action -eq 'Stop') { Stop-Simulation $state } else { Get-Health $state }
    } elseif ($Action -eq 'Health') {
        throw '仿真尚未启动。'
    }
} finally {
    $lock.Dispose()
}
