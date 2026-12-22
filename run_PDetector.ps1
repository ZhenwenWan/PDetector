param([Parameter(ValueFromRemainingArguments=$true)][string[]]$PDetectorArgs)
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
$pdetectorBlas = $env:OPENBLAS_NUM_THREADS
$pdetectorOmp = $env:OMP_NUM_THREADS
$pdetectorExit = 1
$pdetectorPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$pdetectorRunLock = $null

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

function Get-PDetectorRequirementSignatures([string]$File, [hashtable]$Seen) {
    $resolved = [IO.Path]::GetFullPath($File)
    if ($Seen.ContainsKey($resolved)) { return }
    $Seen[$resolved] = $true
    $hasher = [System.Security.Cryptography.SHA256]::Create()
    try { [BitConverter]::ToString($hasher.ComputeHash([IO.File]::ReadAllBytes($resolved))).Replace('-', '') }
    finally { $hasher.Dispose() }
    foreach ($line in [IO.File]::ReadAllLines($resolved)) {
        if ($line -match '^\s*(?:-r\s*|--requirement(?:\s+|=)|-c\s*|--constraint(?:\s+|=))(.+?)\s*$') {
            $included = ($Matches[1] -replace '\s+#.*$', '').Trim().Trim('"').Trim("'")
            Get-PDetectorRequirementSignatures (Join-Path ([IO.Path]::GetDirectoryName($resolved)) $included) $Seen
        }
    }
}

try {
    # Keep one launcher/server per installation; updates must not touch a running app.
    try {
        $pdetectorRunLock = [System.IO.File]::Open((Join-Path $PSScriptRoot '.pdetector-launch.lock'), 'OpenOrCreate', 'ReadWrite', 'None')
    } catch {
        throw 'PDetector is already running in this folder. Stop it with Ctrl+C before starting or updating again.'
    }
    $env:OPENBLAS_NUM_THREADS = '1'
    $env:OMP_NUM_THREADS = '1'
    $pdetectorOffline = $PDetectorArgs -contains '--offline'
    $PDetectorArgs = @($PDetectorArgs | Where-Object { $_ -ne '--offline' })
    if (-not $PDetectorArgs) { $PDetectorArgs = @('serve') }
    $pdetectorSetupOnly = $PDetectorArgs[0] -eq 'setup'
    $pdetectorUpdateOnly = $PDetectorArgs[0] -eq 'update'
    if (($pdetectorSetupOnly -or $pdetectorUpdateOnly) -and $PDetectorArgs.Count -ne 1) {
        throw 'Usage: .\run_PDetector.ps1 setup | update'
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
    if (-not $pdetectorOffline -and ($PDetectorArgs[0] -eq 'serve' -or $pdetectorUpdateOnly)) {
        $pdetectorUpdater = Join-Path $PSScriptRoot 'pdetector_update.py'
        if (-not (Test-Path -LiteralPath $pdetectorUpdater)) {
            throw 'pdetector_update.py is missing. Restore the complete app download, or use --offline to start this copy.'
        }
        $pdetectorUpdateArgs = @('--root', $PSScriptRoot)
        if ($pdetectorUpdateOnly) { $pdetectorUpdateArgs += '--strict' }
        & $pdetectorPython $pdetectorUpdater @pdetectorUpdateArgs
        if ($LASTEXITCODE -eq 20) {
            # Reload the new launcher before checking the new release's dependencies.
            $pdetectorRunLock.Dispose()
            $pdetectorRunLock = $null
            $pdetectorHost = (Get-Process -Id $PID).Path
            & $pdetectorHost -NoProfile -File $PSCommandPath '--offline' @PDetectorArgs
            $pdetectorExit = $LASTEXITCODE
            exit $pdetectorExit
        }
        if ($LASTEXITCODE -ne 0) { throw 'Update did not complete safely. See the message above; the app has not been started.' }
    }
    $pdetectorRequirements = Join-Path $PSScriptRoot 'pdetector\requirements.txt'
    $pdetectorHasher = [System.Security.Cryptography.SHA256]::Create()
    try {
        $pdetectorSignatures = @(Get-PDetectorRequirementSignatures $pdetectorRequirements @{}) -join "`n"
        $pdetectorRequirementsHash = [BitConverter]::ToString($pdetectorHasher.ComputeHash([Text.Encoding]::UTF8.GetBytes($pdetectorSignatures))).Replace('-', '')
    } finally { $pdetectorHasher.Dispose() }
    $pdetectorRequirementsStamp = Join-Path $PSScriptRoot '.venv\pdetector-requirements.sha256'
    $pdetectorRequirementsChanged = -not (Test-Path -LiteralPath $pdetectorRequirementsStamp)
    if (-not $pdetectorRequirementsChanged) {
        $pdetectorRequirementsChanged = (Get-Content -LiteralPath $pdetectorRequirementsStamp -Raw).Trim() -ne $pdetectorRequirementsHash
    }
    & $pdetectorPython -c "import importlib.util, sys; sys.exit(0 if all(importlib.util.find_spec(name) is not None for name in ('numpy', 'scipy', 'matplotlib', 'torch', 'reportlab', 'pypdf')) else 1)"
    $pdetectorMissingPackages = $LASTEXITCODE -ne 0
    if ($pdetectorCreated -or $pdetectorMissingPackages -or $pdetectorSetupOnly -or $pdetectorRequirementsChanged) {
        Write-Host 'PDetector setup: installing dependencies. This may take a few minutes on first use (CPU PyTorch is included).'
        & $pdetectorPython -m pip install --disable-pip-version-check -r $pdetectorRequirements
        if ($LASTEXITCODE -ne 0) {
            throw 'Dependency installation failed. Check the pip output and internet connection, then run .\run_PDetector.ps1 setup to retry.'
        }
        Set-Content -LiteralPath $pdetectorRequirementsStamp -Value $pdetectorRequirementsHash -Encoding ASCII
    }
    if ($pdetectorSetupOnly) {
        Write-Host 'PDetector setup complete. Run .\run_PDetector.ps1 to start the app.'
        $pdetectorExit = 0
    } elseif ($pdetectorUpdateOnly) {
        Write-Host 'PDetector update complete. Run .\run_PDetector.ps1 to start the app.'
        $pdetectorExit = 0
    } else {
        & $pdetectorPython -m pdetector @PDetectorArgs
        $pdetectorExit = $LASTEXITCODE
    }
} catch {
    Write-Host ('PDetector: ' + $_.Exception.Message) -ForegroundColor Red
    $pdetectorExit = 1
} finally {
    if ($null -ne $pdetectorRunLock) { $pdetectorRunLock.Dispose() }
    $env:OPENBLAS_NUM_THREADS = $pdetectorBlas
    $env:OMP_NUM_THREADS = $pdetectorOmp
    Pop-Location
}
exit $pdetectorExit
