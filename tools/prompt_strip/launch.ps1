param([switch]$NoBrowser)

$ErrorActionPreference = 'Stop'
$editorUrl = 'http://127.0.0.1:8792'
$ollamaUrl = 'http://127.0.0.1:11434'

function Get-LocalJson($url) {
    try {
        Invoke-RestMethod -Uri $url -NoProxy -TimeoutSec 2
    } catch {
        $null
    }
}

if (-not (Get-LocalJson "$ollamaUrl/api/version").version) {
    $ollama = (Get-Command ollama -CommandType Application | Select-Object -First 1).Source
    Start-Process -FilePath $ollama -ArgumentList 'serve' -WindowStyle Hidden -Environment @{
        OLLAMA_HOST = '127.0.0.1:11434'
        OLLAMA_NO_CLOUD = '1'
    } | Out-Null
}

if ((Get-LocalJson "$editorUrl/health").app -ne 'comfy-prompt-strip') {
    $python = (Get-Command python -CommandType Application | Select-Object -First 1).Source
    $serverScript = Join-Path $PSScriptRoot 'server.py'
    $serverLog = Join-Path ([IO.Path]::GetTempPath()) 'comfy-prompt-strip-server.log'
    $server = Start-Process -FilePath $python -ArgumentList @('"' + $serverScript + '"') -WindowStyle Hidden -RedirectStandardError $serverLog -PassThru
    for ($attempt = 0; $attempt -lt 20; $attempt++) {
        if ((Get-LocalJson "$editorUrl/health").app -eq 'comfy-prompt-strip') { break }
        if ($server.HasExited) { throw "The prompt editor failed to start. See $serverLog" }
        Start-Sleep -Milliseconds 250
    }
    if ((Get-LocalJson "$editorUrl/health").app -ne 'comfy-prompt-strip') {
        throw "The prompt editor did not start at $editorUrl. See $serverLog"
    }
}

if (-not $NoBrowser) { Start-Process $editorUrl }
Write-Output $editorUrl
