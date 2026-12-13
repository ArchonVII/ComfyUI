param([switch]$TurboOnly)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$studioRoot = if ($env:VOICE_STUDIO_ROOT) { $env:VOICE_STUDIO_ROOT } else {
    Join-Path $env:LOCALAPPDATA 'VoiceStudio'
}
$studioRoot = [IO.Path]::GetFullPath($studioRoot)
$env:VOICE_STUDIO_ROOT = $studioRoot
$env:HF_HUB_OFFLINE = '0'
$env:HF_HUB_DISABLE_TELEMETRY = '1'
$env:HF_HUB_DISABLE_XET = '1'

foreach ($tool in 'uv', 'ffmpeg', 'ffprobe', 'curl.exe') {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) { throw "Install $tool first." }
}
New-Item -ItemType Directory -Force -Path $studioRoot | Out-Null
$lockPath = Join-Path $studioRoot 'setup.lock'
try {
    $setupLock = [IO.File]::Open($lockPath, 'OpenOrCreate', 'ReadWrite', 'None')
} catch [IO.IOException] {
    throw "Cannot lock Voice Studio setup at $studioRoot. Check for another setup process."
}
$chatterboxEnv = Join-Path $studioRoot '.venv-chatterbox'
$serviceEnv = Join-Path $studioRoot '.venv'
$chatterboxPython = Join-Path $chatterboxEnv 'Scripts/python.exe'
$servicePython = Join-Path $serviceEnv 'Scripts/python.exe'
$torch = @('torch==2.11.0+cu130', 'torchaudio==2.11.0+cu130')
$cudaIndex = 'https://download.pytorch.org/whl/cu130'

try {
    foreach ($venv in $serviceEnv, $chatterboxEnv) {
        if (-not (Test-Path -LiteralPath (Join-Path $venv 'Scripts/python.exe'))) {
            uv venv --python 3.12 $venv
        }
    }
    Write-Host 'Installing the Chatterbox environment'
    uv pip install --python $chatterboxPython --extra-index-url $cudaIndex `
        --index-strategy unsafe-best-match --override (Join-Path $PSScriptRoot 'chatterbox-overrides.txt') `
        @torch 'chatterbox-tts==0.1.7'
    if ($TurboOnly) {
        uv pip install --python $servicePython Pillow
    } else {
        Write-Host 'Installing the Qwen and web app environment'
        uv pip install --python $servicePython --extra-index-url $cudaIndex `
            --index-strategy unsafe-best-match @torch 'qwen-tts==0.1.1' Pillow
    }

    $models = Join-Path $PSScriptRoot 'models.py'
    & $chatterboxPython $models turbo
    if (-not $TurboOnly) {
        & $chatterboxPython $models chatterbox
        & $servicePython $models qwen
    }
    Write-Host "Setup finished. Start Voice Studio with launch.ps1 -OpenBrowser."
} finally {
    $setupLock.Dispose()
}
