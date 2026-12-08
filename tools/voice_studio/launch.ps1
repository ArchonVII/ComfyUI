param([switch]$OpenBrowser)

$ErrorActionPreference = 'Stop'
$studioRoot = if ($env:VOICE_STUDIO_ROOT) { $env:VOICE_STUDIO_ROOT } else {
    Join-Path $env:LOCALAPPDATA 'VoiceStudio'
}
$studioRoot = [IO.Path]::GetFullPath($studioRoot)
$studioPython = Join-Path $studioRoot '.venv/Scripts/python.exe'
$studioScript = Join-Path $PSScriptRoot 'service.py'
$inbox = Join-Path $studioRoot 'inbox'
$url = 'http://127.0.0.1:8793'

function Test-Studio {
    try {
        $state = Invoke-RestMethod "$url/api/state" -TimeoutSec 1
    } catch {
        return $false
    }
    if ($state.inbox -ne $inbox) {
        throw "Port 8793 is already in use by a service other than Voice Studio for $studioRoot."
    }
    return $true
}

if (-not (Test-Studio)) {
    if (-not (Test-Path -LiteralPath $studioPython -PathType Leaf)) {
        throw "Voice Studio is not installed at $studioRoot. Run setup.ps1 first."
    }
    $env:VOICE_STUDIO_ROOT = $studioRoot
    $env:HF_HOME = Join-Path $studioRoot 'hf-cache'
    $env:HF_HUB_OFFLINE = '1'
    $env:HF_HUB_DISABLE_TELEMETRY = '1'
    $logs = Join-Path $studioRoot 'logs'
    New-Item -ItemType Directory -Force -Path $logs | Out-Null
    $stderr = Join-Path $logs 'service.stderr.log'
    $process = Start-Process -FilePath $studioPython -ArgumentList @("`"$studioScript`"") `
        -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $logs 'service.stdout.log') -RedirectStandardError $stderr
    $ready = $false
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        if (Test-Studio) {
            $ready = $true
            break
        }
        if ($process.HasExited) { break }
        Start-Sleep -Milliseconds 300
    }
    if (-not $ready) { throw "Voice Studio failed to start. See $stderr." }
}

if ($OpenBrowser) { Start-Process $url }
