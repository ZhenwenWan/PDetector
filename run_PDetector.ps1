param([Parameter(ValueFromRemainingArguments=$true)][string[]]$PDetectorArgs)
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
$pdetectorBlas = $env:OPENBLAS_NUM_THREADS
$pdetectorOmp = $env:OMP_NUM_THREADS
try {
    $env:OPENBLAS_NUM_THREADS = '1'
    $env:OMP_NUM_THREADS = '1'
    if (-not $PDetectorArgs) { $PDetectorArgs = @('serve') }
    & "$PSScriptRoot\.venv\Scripts\python.exe" -m pdetector @PDetectorArgs
    $pdetectorExit = $LASTEXITCODE
} finally {
    $env:OPENBLAS_NUM_THREADS = $pdetectorBlas
    $env:OMP_NUM_THREADS = $pdetectorOmp
    Pop-Location
}
exit $pdetectorExit
