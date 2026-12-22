param([Parameter(ValueFromRemainingArguments=$true)][string[]]$PDetectorArgs)
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
$pdetectorBlas = $env:OPENBLAS_NUM_THREADS
$pdetectorOmp = $env:OMP_NUM_THREADS
$pdetectorExit = 1
$pdetectorPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'

function Find-PDetectorPython {
    foreach ($candidate in @(
        @{ Name = 'py'; Prefix = @('-3.12') },
        @{ Name = 'python'; Prefix = @() },
        @{ Name = 'python3'; Prefix = @() }
    )) {
        $command = Get-Command $candidate.Name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $command) { continue }
        try {
            & $command.Source @($candidate.Prefix) -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' 2>$null
            if ($LASTEXITCODE -eq 0) {
                return @{ Path = $command.Source; Prefix = $candidate.Prefix }
            }
        } catch { continue }
    }
    throw 'Python 3.12 or newer was not found. Install Python from https://www.python.org/downloads/windows/, reopen PowerShell, then run .\run_PDetector.ps1 again.'
}

try {
    $env:OPENBLAS_NUM_THREADS = '1'
    $env:OMP_NUM_THREADS = '1'
    if (-not $PDetectorArgs) { $PDetectorArgs = @('serve') }
    $pdetectorSetupOnly = $PDetectorArgs[0] -eq 'setup'
    if ($pdetectorSetupOnly -and $PDetectorArgs.Count -ne 1) {
        throw 'Usage: .\run_PDetector.ps1 setup'
    }
    $pdetectorCreated = $false
    if (-not (Test-Path -LiteralPath $pdetectorPython -PathType Leaf)) {
        $bootstrap = Find-PDetectorPython
        Write-Host 'PDetector first-run setup: creating .venv ...'
        & $bootstrap.Path @($bootstrap.Prefix) -m venv (Join-Path $PSScriptRoot '.venv')
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $pdetectorPython -PathType Leaf)) {
            throw 'Could not create .venv. Check that Python supports venv, then run .\run_PDetector.ps1 setup again.'
        }
        $pdetectorCreated = $true
    }
    & $pdetectorPython -c "import importlib.util, sys; sys.exit(0 if all(importlib.util.find_spec(name) is not None for name in ('numpy', 'scipy', 'matplotlib', 'torch', 'reportlab', 'pypdf')) else 1)"
    $pdetectorMissingPackages = $LASTEXITCODE -ne 0
    if ($pdetectorCreated -or $pdetectorMissingPackages -or $pdetectorSetupOnly) {
        Write-Host 'PDetector setup: installing dependencies. This may take a few minutes on first use (CPU PyTorch is included).'
        & $pdetectorPython -m pip install --disable-pip-version-check -r (Join-Path $PSScriptRoot 'pdetector\requirements.txt')
        if ($LASTEXITCODE -ne 0) {
            throw 'Dependency installation failed. Check the pip output and internet connection, then run .\run_PDetector.ps1 setup to retry.'
        }
    }
    if ($pdetectorSetupOnly) {
        Write-Host 'PDetector setup complete. Run .\run_PDetector.ps1 to start the app.'
        $pdetectorExit = 0
    } else {
        & $pdetectorPython -m pdetector @PDetectorArgs
        $pdetectorExit = $LASTEXITCODE
    }
} catch {
    Write-Host ('PDetector: ' + $_.Exception.Message) -ForegroundColor Red
    $pdetectorExit = 1
} finally {
    $env:OPENBLAS_NUM_THREADS = $pdetectorBlas
    $env:OMP_NUM_THREADS = $pdetectorOmp
    Pop-Location
}
exit $pdetectorExit
