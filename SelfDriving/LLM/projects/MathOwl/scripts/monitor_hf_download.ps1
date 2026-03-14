param(
    [Parameter(Mandatory = $true)]
    [string]$PythonExe,

    [Parameter(Mandatory = $true)]
    [string]$DownloaderScript,

    [Parameter(Mandatory = $true)]
    [string]$RepoId,

    [Parameter(Mandatory = $true)]
    [string]$LocalDir,

    [Parameter(Mandatory = $true)]
    [string]$StdoutLog,

    [Parameter(Mandatory = $true)]
    [string]$StderrLog,

    [int]$MaxWorkers = 1,
    [int]$PollSeconds = 30,
    [int]$StallMinutes = 8
)

$ErrorActionPreference = "Stop"

$downloadDir = Join-Path $LocalDir ".cache\\huggingface\\download"
$start = Get-Date

Remove-Item $StdoutLog, $StderrLog -Force -ErrorAction SilentlyContinue

$argsList = @(
    $DownloaderScript,
    "--repo-id",
    $RepoId,
    "--local-dir",
    $LocalDir,
    "--max-workers",
    "$MaxWorkers"
)

$proc = Start-Process `
    -FilePath $PythonExe `
    -ArgumentList $argsList `
    -PassThru `
    -RedirectStandardOutput $StdoutLog `
    -RedirectStandardError $StderrLog

$lastSnapshot = ""
$lastChange = Get-Date
$stalled = $false

while (-not $proc.HasExited) {
    Start-Sleep -Seconds $PollSeconds
    $files = @(
        Get-ChildItem -Path $downloadDir -Filter "*.incomplete" -Force -ErrorAction SilentlyContinue |
            Sort-Object Name
    )
    $snapshot = ($files | ForEach-Object { "{0}={1}" -f $_.Name, $_.Length }) -join ";"
    $now = Get-Date
    if ($snapshot -ne $lastSnapshot) {
        $lastSnapshot = $snapshot
        $lastChange = $now
        Write-Output ("PROGRESS {0} {1}" -f $now.ToString("s"), $snapshot)
    }
    else {
        Write-Output ("NO_CHANGE {0} {1}" -f $now.ToString("s"), $snapshot)
        if (($now - $lastChange).TotalMinutes -ge $StallMinutes) {
            Stop-Process -Id $proc.Id -Force
            $stalled = $true
            break
        }
    }
}

try {
    Wait-Process -Id $proc.Id -Timeout 2 -ErrorAction Stop
}
catch {
}

$end = Get-Date
$totalBytes = (
    Get-ChildItem -Path $LocalDir -Recurse -File -Force -ErrorAction SilentlyContinue |
        Measure-Object -Property Length -Sum
).Sum
$hasIncomplete = [bool](
    Get-ChildItem -Path $downloadDir -Filter "*.incomplete" -Force -ErrorAction SilentlyContinue
)

[pscustomobject]@{
    start_time = $start.ToString("yyyy-MM-dd HH:mm:ss")
    end_time = $end.ToString("yyyy-MM-dd HH:mm:ss")
    total_bytes = [int64]$totalBytes
    total_gb = [math]::Round($totalBytes / 1GB, 3)
    has_incomplete = $hasIncomplete
    stalled = $stalled
    exit_code = if ($proc.HasExited) { $proc.ExitCode } else { $null }
    stdout_log = $StdoutLog
    stderr_log = $StderrLog
} | ConvertTo-Json -Depth 5
