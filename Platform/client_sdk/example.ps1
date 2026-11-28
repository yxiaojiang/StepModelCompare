# 通过 PowerShell 7 和 .NET HttpClient 演示待审上传、混合对比与选中回传。
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet('Upload','Compare')][string]$Action,
    [Parameter(Mandatory)][string]$Username,
    [Parameter(Mandatory)][string[]]$File,
    [uri]$Origin = 'http://127.0.0.1:8080',
    [ValidateRange(1,[long]::MaxValue)][long]$EnterpriseId,
    [ValidateSet('hybrid','async')][string]$Mode = 'hybrid',
    [ValidateRange(1,50)][int]$TopN = 5,
    [ValidateRange(1,3600)][int]$PollTimeout = 240,
    [ValidateRange(1,[long]::MaxValue)][long]$SelectModelId,
    [switch]$SelectBest
)

$ErrorActionPreference = 'Stop'
$ComparePath = '/api/v1/client/compare'
$Client = $null

function New-JsonBody($Value) {
    return [Net.Http.StringContent]::new(($Value | ConvertTo-Json -Compress), [Text.Encoding]::UTF8, 'application/json')
}

function Add-StepFile($Form, [string]$Field, [string]$Path) {
    $source = Get-Item -LiteralPath $Path
    $content = [Net.Http.StreamContent]::new($source.OpenRead())
    try {
        $content.Headers.ContentType = [Net.Http.Headers.MediaTypeHeaderValue]::new('application/octet-stream')
        $Form.Add($content, $Field, $source.Name)
    } catch {
        $content.Dispose()
        throw
    }
}

function Invoke-Api($Method, [string]$Path, $Content, [int[]]$ExpectedStatus, [double]$Timeout = 45) {
    $request = [Net.Http.HttpRequestMessage]::new($Method, $Path)
    $clock = [Threading.CancellationTokenSource]::new([TimeSpan]::FromSeconds($Timeout))
    $response = $null
    try {
        if ($Content) { $request.Content = $Content }
        try {
            $response = $Client.SendAsync($request, $clock.Token).GetAwaiter().GetResult()
            $status = [int]$response.StatusCode
            $body = $response.Content.ReadAsStringAsync().GetAwaiter().GetResult() |
                ConvertFrom-Json -AsHashtable -ErrorAction SilentlyContinue
        } catch {
            throw '网络或响应读取失败，请检查服务和 TLS 证书。'
        }
        if ($status -notin $ExpectedStatus) {
            $code = if ($body -is [System.Collections.IDictionary] -and $body.error_code -cmatch '^[A-Z][A-Z0-9_]{0,47}$') {
                ' ' + $body.error_code
            } else { '' }
            throw "请求失败，HTTP $status$code。"
        }
        if ($body -isnot [System.Collections.IDictionary]) { throw '服务响应格式无效。' }
        return @{
            Body = $body
            Status = $status
            Location = $response.Headers.Location.OriginalString
            Delay = $response.Headers.RetryAfter.Delta
        }
    } finally {
        if ($response) { $response.Dispose() }
        $clock.Dispose()
        $request.Dispose()
    }
}

try {
    if (!$Origin.IsAbsoluteUri -or $Origin.Scheme -notin @('http', 'https') -or $Origin.UserInfo -or
        $Origin.AbsolutePath -ne '/' -or $Origin.OriginalString -match '[?#\\\s]' -or
        ($Origin.Scheme -eq 'http' -and $Origin.Host -notin @('127.0.0.1','[::1]','localhost'))) {
        throw '请输入只含主机和端口的 HTTPS 服务地址。本机回环可以使用 HTTP。'
    }
    if ($Action -eq 'Compare' -and $File.Count -ne 1) { throw '对比只接受一个查询文件。' }
    if ($SelectBest -and $SelectModelId) { throw '请选择一种选中回传方式。' }
    foreach ($path in $File) {
        if (!(Test-Path -LiteralPath $path -PathType Leaf)) { throw '指定的文件不存在或不可读。' }
    }

    $handler = [Net.Http.HttpClientHandler]::new()
    $handler.AllowAutoRedirect = $false
    $handler.UseProxy = $false
    $Client = [Net.Http.HttpClient]::new($handler)
    $Client.BaseAddress = $Origin
    $password = $env:STEP_PLATFORM_CLIENT_PASSWORD
    if (!$password) { $password = Read-Host '平台密码' -AsSecureString | ConvertFrom-SecureString -AsPlainText }
    $login = Invoke-Api 'POST' '/api/v1/auth/token' (New-JsonBody @{ username = $Username; password = $password }) @(200)
    $password = $null
    if (!$login.Body.access_token) { throw '服务未返回令牌。' }
    $Client.DefaultRequestHeaders.Authorization = [Net.Http.Headers.AuthenticationHeaderValue]::new('Bearer', $login.Body.access_token)
    $scope = if ($EnterpriseId) { "?enterprise_id=$EnterpriseId" } else { '' }

    $form = [Net.Http.MultipartFormDataContent]::new()
    try {
        if ($Action -eq 'Upload') {
            foreach ($path in $File) { Add-StepFile $form 'files[]' $path }
            (Invoke-Api 'POST' "/api/v1/client/models/batch-upload$scope" $form @(202)).Body | ConvertTo-Json -Depth 32
            return
        }
        Add-StepFile $form 'file' $File[0]
        $form.Add([Net.Http.StringContent]::new($Mode), 'mode')
        $form.Add([Net.Http.StringContent]::new($TopN.ToString()), 'top_n')
        $reply = Invoke-Api 'POST' "$ComparePath$scope" $form @(200,202)
    } finally {
        $form.Dispose()
    }

    Write-Host "提交对比返回 HTTP $($reply.Status)。"
    $job = $reply.Body.job_id
    if (($job -isnot [int] -and $job -isnot [long]) -or $job -le 0) { throw '服务未返回有效任务编号。' }
    $jobPath = "$ComparePath/$job"
    $clock = [Diagnostics.Stopwatch]::StartNew()
    while ($reply.Status -eq 202) {
        # 只向当前任务的相对地址发送令牌，禁止自动跳转。
        if ($reply.Location -cne $jobPath) { throw '服务返回了无效的轮询地址。' }
        $delay = if ($null -ne $reply.Delay) { [Math]::Clamp($reply.Delay.TotalSeconds, 1, 30) } else { 1 }
        if ($clock.Elapsed.TotalSeconds + $delay -ge $PollTimeout) {
            throw "任务 $job 轮询超时。服务会继续处理，请使用同账号查询该任务。"
        }
        Start-Sleep -Milliseconds ([int]($delay * 1000))
        $reply = Invoke-Api 'GET' $jobPath $null @(200,202) ([Math]::Clamp($PollTimeout - $clock.Elapsed.TotalSeconds, 0.1, 45))
        if ($reply.Body.job_id -ne $job) { throw '服务返回了不匹配的任务编号。' }
    }
    if ($reply.Body.status -cne 'DONE') { throw '服务未返回已完成状态。' }
    $choice = if ($SelectBest) { $reply.Body.best_match.model_id } elseif ($SelectModelId) { $SelectModelId }
    if ($choice) {
        $reply.Body.selection = (Invoke-Api 'POST' "$jobPath/select" (New-JsonBody @{ model_id = $choice }) @(200)).Body
    } elseif ($SelectBest) {
        Write-Host '没有通过门禁的候选，未回传选择。'
    }
    $reply.Body | ConvertTo-Json -Depth 32
} finally {
    if ($Client) { $Client.Dispose() }
}
