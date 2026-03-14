param(
    [Parameter(Mandatory = $true)]
    [string]$PythonExe,

    [Parameter(Mandatory = $true)]
    [string]$DownloaderScript,

    [Parameter(Mandatory = $true)]
    [string]$MonitorScript,

    [Parameter(Mandatory = $true)]
    [string]$RepoId,

    [Parameter(Mandatory = $true)]
    [string]$LocalDir,

    [Parameter(Mandatory = $true)]
    [string]$LogsDir,

    [int]$MaxAttempts = 6,
    [int]$MaxWorkers = 1,
    [int]$PollSeconds = 60,
    [int]$StallMinutes = 12
)

$ErrorActionPreference = "Stop"

$downloadDir = Join-Path $LocalDir ".cache\\huggingface\\download"
$attempts = @()

for ($attempt = 1; $attempt -le $MaxAttempts; $attempt++) {
    Get-ChildItem -Path $downloadDir -Filter "*.lock" -Force -ErrorAction SilentlyContinue |
        Remove-Item -Force -ErrorAction SilentlyContinue

    $stdoutLog = Join-Path $LogsDir ("qwen_download_retry_attempt_{0}_stdout.log" -f $attempt)
    $stderrLog = Join-Path $LogsDir ("qwen_download_retry_attempt_{0}_stderr.log" -f $attempt)

    Write-Output ("ATTEMPT {0} START {1}" -f $attempt, (Get-Date).ToString("s"))
    & $MonitorScript `
        -PythonExe $PythonExe `
        -DownloaderScript $DownloaderScript `
        -RepoId $RepoId `
        -LocalDir $LocalDir `
        -StdoutLog $stdoutLog `
        -StderrLog $stderrLog `
        -MaxWorkers $MaxWorkers `
        -PollSeconds $PollSeconds `
        -StallMinutes $StallMinutes

    $hasIncomplete = [bool](
        Get-ChildItem -Path $downloadDir -Filter "*.incomplete" -Force -ErrorAction SilentlyContinue
    )
    $totalBytes = (
        Get-ChildItem -Path $LocalDir -Recurse -File -Force -ErrorAction SilentlyContinue |
            Measure-Object -Property Length -Sum
    ).Sum
    $modelShardCount = @(
        Get-ChildItem -Path $LocalDir -Filter "model-0000*-of-00004.safetensors" -Force -ErrorAction SilentlyContinue
    ).Count

    $attempts += [pscustomobject]@{
        attempt = $attempt
        end_time = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
        total_bytes = [int64]$totalBytes
        total_gb = [math]::Round($totalBytes / 1GB, 3)
        has_incomplete = $hasIncomplete
        model_shard_count = $modelShardCount
        stdout_log = $stdoutLog
        stderr_log = $stderrLog
    }

    if ((-not $hasIncomplete) -and ($modelShardCount -ge 4)) {
        break
    }
}

[pscustomobject]@{
    completed = (
        (-not [bool](Get-ChildItem -Path $downloadDir -Filter "*.incomplete" -Force -ErrorAction SilentlyContinue)) -and
        (@(Get-ChildItem -Path $LocalDir -Filter "model-0000*-of-00004.safetensors" -Force -ErrorAction SilentlyContinue).Count -ge 4)
    )
    final_total_bytes = [int64]((
        Get-ChildItem -Path $LocalDir -Recurse -File -Force -ErrorAction SilentlyContinue |
            Measure-Object -Property Length -Sum
    ).Sum)
    final_total_gb = [math]::Round(((
        Get-ChildItem -Path $LocalDir -Recurse -File -Force -ErrorAction SilentlyContinue |
            Measure-Object -Property Length -Sum
    ).Sum) / 1GB, 3)
    has_incomplete = [bool](Get-ChildItem -Path $downloadDir -Filter "*.incomplete" -Force -ErrorAction SilentlyContinue)
    model_shard_count = @(Get-ChildItem -Path $LocalDir -Filter "model-0000*-of-00004.safetensors" -Force -ErrorAction SilentlyContinue).Count
    attempts = $attempts
} | ConvertTo-Json -Depth 6
