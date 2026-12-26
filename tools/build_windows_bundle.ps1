[CmdletBinding()]
param(
    [Parameter(Mandatory)] [ValidateSet('arm64', 'amd64')] [string] $Architecture,
    [Parameter(Mandatory)] [string] $OutputDirectory,
    [Parameter(Mandatory)] [string] $WorkDirectory,
    [string] $RuntimeZip,
    [string] $DependencyDirectory,
    [switch] $WithIphoneRecovery,
    [string] $NodeZip,
    [string] $IphoneDependencyDirectory,
    [ValidatePattern('^[a-f0-9]{40}$')] [string] $SourceCommit
)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
if ($SourceCommit) {
    $head = & git -C $repo rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or $head -cne $SourceCommit) { throw 'Check out the specified source commit before packaging.' }
    $changes = & git -C $repo status --porcelain --untracked-files=all
    if ($LASTEXITCODE -ne 0 -or $changes) { throw 'Build a versioned ZIP from a clean checkout.' }
}
$tag = "hum-local-windows-$Architecture"
if ($WithIphoneRecovery) {
    $tag += '-iphone-recovery'
} elseif ($NodeZip -or $IphoneDependencyDirectory) {
    throw 'Use -WithIphoneRecovery with -NodeZip or -IphoneDependencyDirectory.'
}
$runtimeVersion = '3.14.10'
$runtimeHashes = @{
    arm64 = 'a7dae9a65d9ffb674d6f3c6d0476cdd10adc77876bb4426007684f8886ac2f77'
    amd64 = 'cc28026a650970cc1570bb127312f1f9634eb67abfe157ae6ca1acbbc627d091'
}

function Invoke-Python([string[]] $Arguments) {
    & $python -I -X utf8 @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Portable Python failed (exit $LASTEXITCODE)." }
}

$out = [System.IO.Path]::GetFullPath($OutputDirectory)
$build = [System.IO.Path]::GetFullPath($WorkDirectory)
if (Test-Path -LiteralPath $build) { throw "Choose a new build directory: $build" }
$zipOutput = Join-Path $out "$tag.zip"
$checksum = "$zipOutput.sha256"
if ((Test-Path -LiteralPath $zipOutput) -or (Test-Path -LiteralPath $checksum)) {
    throw "The bundle or its checksum already exists: $zipOutput"
}
New-Item -ItemType Directory -Path $out, $build -Force | Out-Null

if (-not $RuntimeZip) {
    $RuntimeZip = Join-Path $build "python-$Architecture.zip"
    $uri = "https://www.python.org/ftp/python/$runtimeVersion/python-$runtimeVersion-$Architecture.zip"
    Invoke-WebRequest -UseBasicParsing -Uri $uri -OutFile $RuntimeZip
}
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $RuntimeZip).Hash -ne $runtimeHashes[$Architecture]) {
    throw 'The Python runtime ZIP differs from the Python Software Foundation release.'
}

$bundle = Join-Path $build $tag
$runtime = Join-Path $bundle 'runtime'
Expand-Archive -LiteralPath $RuntimeZip -DestinationPath $runtime
$python = Join-Path $runtime 'python.exe'
$signature = Get-AuthenticodeSignature -FilePath $python
if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notlike '*O=Python Software Foundation*') {
    throw 'The extracted python.exe lacks a valid Python Software Foundation signature.'
}

$requirements = Join-Path $PSScriptRoot 'windows-dependencies.txt'
Invoke-Python @('-m', 'ensurepip', '--upgrade')
if (-not $DependencyDirectory) {
    $DependencyDirectory = Join-Path $build 'wheels'
    Invoke-Python @('-m', 'pip', '--isolated', '--disable-pip-version-check', 'download',
                    '--only-binary=:all:', '--require-hashes', '--requirement', $requirements,
                    '--dest', $DependencyDirectory)
}
Invoke-Python @('-m', 'pip', '--isolated', '--disable-pip-version-check', 'install',
                '--no-index', '--only-binary=:all:', '--require-hashes', '--requirement',
                $requirements, '--find-links', (Resolve-Path -LiteralPath $DependencyDirectory).Path)

$sitePackages = Join-Path $runtime 'Lib/site-packages'
$package = New-Item -ItemType Directory -Path (Join-Path $sitePackages 'hum_local')
Get-ChildItem -LiteralPath (Join-Path $repo 'hum_local') -Filter '*.py' -File |
    Copy-Item -Destination $package.FullName

@'
@echo off
"%~dp0runtime\python.exe" -I -X utf8 -m hum_local.coach --archive "%LOCALAPPDATA%\HumLocal\captures"
if errorlevel 1 pause
'@ | Set-Content -Encoding Ascii -LiteralPath (Join-Path $bundle 'Coach.cmd')

@'
@echo off
"%~dp0runtime\python.exe" -I -X utf8 -m hum_local.coach --family "%LOCALAPPDATA%\HumLocal\family"
if errorlevel 1 pause
'@ | Set-Content -Encoding Ascii -LiteralPath (Join-Path $bundle 'Family coach.cmd')

@'
@echo off
setlocal
set "family=%LOCALAPPDATA%\HumLocal\family"
if not exist "%family%\captures\" (
    "%~dp0runtime\python.exe" -I -X utf8 -m hum_local.history_viewer
) else (
    "%~dp0runtime\python.exe" -I -X utf8 -m hum_local.history_viewer --captures "%family%\captures" --roster "%family%\roster.json"
)
if errorlevel 1 pause
'@ | Set-Content -Encoding Ascii -LiteralPath (Join-Path $bundle 'Family history.cmd')

@'
@echo off
"%~dp0runtime\python.exe" -I -X utf8 -m hum_local.coach --demo
if errorlevel 1 pause
'@ | Set-Content -Encoding Ascii -LiteralPath (Join-Path $bundle 'Coach demo.cmd')

@'
@echo off
"%~dp0runtime\python.exe" -I -X utf8 -m hum_local.coach --angles right --demo
if errorlevel 1 pause
'@ | Set-Content -Encoding Ascii -LiteralPath (Join-Path $bundle 'Angle demo.cmd')

@'
@echo off
"%~dp0runtime\python.exe" -I -X utf8 -m hum_local.coach --angles right
if errorlevel 1 pause
'@ | Set-Content -Encoding Ascii -LiteralPath (Join-Path $bundle 'Angle coach.cmd')

@'
@echo off
"%~dp0runtime\python.exe" -I -X utf8 -m hum_local.coach --garden
if errorlevel 1 pause
'@ | Set-Content -Encoding Ascii -LiteralPath (Join-Path $bundle 'Garden.cmd')

@'
@echo off
"%~dp0runtime\python.exe" -I -X utf8 -m hum_local.coach --garden --demo
if errorlevel 1 pause
'@ | Set-Content -Encoding Ascii -LiteralPath (Join-Path $bundle 'Garden demo.cmd')

@'
@echo off
"%~dp0runtime\python.exe" -I -X utf8 -m hum_local.history_viewer --captures "%LOCALAPPDATA%\HumLocal\captures"
if errorlevel 1 pause
'@ | Set-Content -Encoding Ascii -LiteralPath (Join-Path $bundle 'History.cmd')

@'
@echo off
"%~dp0runtime\python.exe" -I -X utf8 -m hum_local %*
'@ | Set-Content -Encoding Ascii -LiteralPath (Join-Path $bundle 'hum-local.cmd')

Copy-Item -LiteralPath (Join-Path $repo 'docs/windows-quickstart.md') -Destination (Join-Path $bundle 'Read me.md')
Copy-Item -LiteralPath $requirements -Destination $bundle
if ($SourceCommit) {
    [ordered]@{
        source_commit = $SourceCommit
        architecture = $Architecture
        python_version = $runtimeVersion
        iphone_recovery = [bool]$WithIphoneRecovery
    } | ConvertTo-Json | Set-Content -Encoding Ascii -LiteralPath (Join-Path $bundle 'build-info.json')
}
$bundleTools = New-Item -ItemType Directory -Path (Join-Path $bundle 'tools')
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'apple_health_brushings.py') -Destination $bundleTools.FullName
if ($WithIphoneRecovery) {
    & (Join-Path $PSScriptRoot 'add-windows-iphone-recovery.ps1') -Bundle $bundle -Build $build `
        -Python $python -NodeZip $NodeZip -DependencyDirectory $IphoneDependencyDirectory
}
Invoke-Python @('-c', 'import tkinter, bleak, hum_local.live_capture; r = tkinter.Tk(); r.withdraw(); r.destroy()')
Invoke-Python @('-m', 'hum_local', 'demo')
Invoke-Python @('-m', 'hum_local.coach', '--help')
Invoke-Python @('-m', 'hum_local.history_viewer', '--help')
Invoke-Python @('-m', 'hum_local.weekly_email', '--help')
Invoke-Python @('-m', 'hum_local.hardware_trial', '--help')
Invoke-Python @('-m', 'hum_local.stored_alignment', '--help')
Invoke-Python @('-m', 'hum_local.iphone_feedback', '--help')
Invoke-Python @((Join-Path $bundleTools.FullName 'apple_health_brushings.py'), '--help')

# Create the full ZIP in the staging directory before publishing it.
# Generated bytecode can include the local build path. Ship the Python sources.
$stagedZip = Join-Path $build "$tag.zip"
$archiveSource = @'
from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZipFile

root = Path(sys.argv[1])
with ZipFile(sys.argv[2], 'x', compression=ZIP_DEFLATED) as archive:
    archive.write(root, root.name)
    for path in sorted(root.rglob('*')):
        member = path.relative_to(root.parent)
        if '__pycache__' in member.parts or path.suffix in {'.pyc', '.pyo'}:
            continue
        archive.write(path, member)
'@
Invoke-Python @('-c', $archiveSource, $bundle, $stagedZip)
Copy-Item -LiteralPath $stagedZip -Destination $zipOutput
$hash = (Get-FileHash -LiteralPath $zipOutput -Algorithm SHA256).Hash.ToLowerInvariant()
"$hash  $tag.zip" | Set-Content -LiteralPath $checksum -Encoding Ascii
Write-Host "Created $zipOutput"
