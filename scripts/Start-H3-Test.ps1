$ErrorActionPreference = 'Stop'
$dataRoot = 'C:\tools\image\ComfyUI-v0.34.2-h3-test'
$engineRoot = 'C:\tools\image\ComfyUI-v0.47-local'
$python = Join-Path $engineRoot '.venv\Scripts\python.exe'
$runtime = Join-Path $dataRoot 'runtime'

$serverArgs = @(
    (Join-Path $engineRoot 'main.py')
    '--base-directory', $dataRoot
    '--listen', '127.0.0.1'
    '--port', '8192'
    '--user-directory', (Join-Path $runtime 'user')
    '--input-directory', (Join-Path $runtime 'input')
    '--output-directory', (Join-Path $runtime 'output')
    '--temp-directory', (Join-Path $runtime 'temp')
    '--enable-manager'
)

Push-Location -LiteralPath $engineRoot
try {
    & $python @serverArgs
    $serverExitCode = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $serverExitCode
