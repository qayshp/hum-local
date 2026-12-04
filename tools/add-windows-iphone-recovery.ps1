# Used by build_windows_bundle.ps1 when -WithIphoneRecovery is specified.
[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string] $Bundle,
    [Parameter(Mandatory)] [string] $Build,
    [Parameter(Mandatory)] [string] $Python,
    [string] $NodeZip,
    [string] $DependencyDirectory
)

$ErrorActionPreference = 'Stop'
function Assert-FileHash([string] $Path, [string] $Sha256) {
    if ((Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -ne $Sha256) {
        throw "Unexpected SHA-256 for $Path"
    }
}

function Get-VerifiedFile([string] $Uri, [string] $Path, [string] $Sha256) {
    Invoke-WebRequest -UseBasicParsing -Uri $Uri -OutFile $Path
    Assert-FileHash $Path $Sha256
}

function Invoke-RecoveryPython([string[]] $Arguments) {
    & $Python -I -X utf8 @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Recovery build Python failed (exit $LASTEXITCODE)." }
}

$requirements = Join-Path $PSScriptRoot 'windows-iphone-recovery-dependencies.txt'
if (-not $DependencyDirectory) {
    $DependencyDirectory = Join-Path $Build 'iphone-wheels'
    Invoke-RecoveryPython @('-m', 'pip', '--isolated', '--disable-pip-version-check', 'download',
        '--require-hashes', '--only-binary=:all:', '-r', $requirements, '--dest', $DependencyDirectory)
}
Invoke-RecoveryPython @('-m', 'pip', '--isolated', '--disable-pip-version-check', 'install', '--no-index',
    '--require-hashes', '--only-binary=:all:', '-r', $requirements, '--find-links', $DependencyDirectory)
Copy-Item -LiteralPath $requirements -Destination $Bundle

# Realm publishes a Windows x64 Node addon. The two Windows bundles both run it
# with this x64 Node, independently of the architecture of the Python process.
$name = 'node-v24.18.0-win-x64'
$nodeHash = '0ae68406b42d7725661da979b1403ec9926da205c6770827f33aac9d8f26e821'
if ($NodeZip) {
    Assert-FileHash $NodeZip $nodeHash
} else {
    $NodeZip = Join-Path $Build "$name.zip"
    Get-VerifiedFile "https://nodejs.org/dist/v24.18.0/$name.zip" $NodeZip $nodeHash
}
$nodeStage = Join-Path $Build 'node-distribution'
Invoke-RecoveryPython @('-m', 'zipfile', '-e', $NodeZip, $nodeStage)
$nodeDir = Join-Path $nodeStage $name
$nodeExe = Join-Path $nodeDir 'node.exe'
$npmCli = Join-Path $nodeDir 'node_modules/npm/bin/npm-cli.js'
$readerSource = Join-Path $PSScriptRoot 'ios-realm'
$realmStage = (New-Item -ItemType Directory -Path (Join-Path $Build 'realm-install')).FullName
$reader = (New-Item -ItemType Directory -Path (Join-Path $Bundle 'tools/ios-realm')).FullName
foreach ($file in @('package.json', 'package-lock.json')) {
    Copy-Item -LiteralPath (Join-Path $readerSource $file) -Destination $realmStage
    Copy-Item -LiteralPath (Join-Path $readerSource $file) -Destination $reader
}
Copy-Item -LiteralPath (Join-Path $readerSource 'read.mjs') -Destination $reader
Copy-Item -LiteralPath $nodeExe -Destination $reader
Copy-Item -LiteralPath (Join-Path $nodeDir 'LICENSE') -Destination (Join-Path $reader 'NODE-LICENSE')
& $nodeExe $npmCli --prefix $realmStage ci --ignore-scripts --no-audit --no-fund --no-bin-links
if ($LASTEXITCODE -ne 0) { throw "Locked Realm package installation failed (exit $LASTEXITCODE)." }

$stageModules = Join-Path $realmStage 'node_modules'
$modules = (New-Item -ItemType Directory -Path (Join-Path $reader 'node_modules')).FullName
Get-ChildItem -LiteralPath $stageModules -Directory | Where-Object Name -ne 'realm' |
    Copy-Item -Destination $modules -Recurse
$realm = (New-Item -ItemType Directory -Path (Join-Path $modules 'realm')).FullName
$sourceRealm = Join-Path $stageModules 'realm'
# Include upstream JavaScript and attribution. Its Android and Apple builds are
# hundreds of MB of unrelated binaries, stored outside the Node runtime paths.
foreach ($entry in @('package.json', 'README.md', 'dist')) {
    Copy-Item -LiteralPath (Join-Path $sourceRealm $entry) -Destination $realm -Recurse
}
$core = 'https://raw.githubusercontent.com/realm/realm-core/cccb3ca9e26ec452a29f2f0d4050d1e38b8a3d43'
Get-VerifiedFile 'https://raw.githubusercontent.com/realm/realm-js/v20.2.0/LICENSE' (Join-Path $realm 'LICENSE') '69849221bfb90053de2134ef5e6d540287b4b98062326492f1f96f5da685524b'
Get-VerifiedFile "$core/THIRD-PARTY-NOTICES" (Join-Path $realm 'THIRD-PARTY-NOTICES') 'e3b0c149c0cee5e161777ba79b178ebfb6a457fdf18158f7a054152d77a5bf56'
# The published @realm/fetch package carries Apache headers in its source files.
Copy-Item -LiteralPath (Join-Path $realm 'LICENSE') -Destination (Join-Path $modules '@realm/fetch/LICENSE')

$addonArchive = Join-Path $Build 'realm-v20.2.0-napi-v6-win32-x64.tar.gz'
$addonUrl = 'https://static.realm.io/realm-js-prebuilds/20.2.0/realm-v20.2.0-napi-v6-win32-x64.tar.gz'
Get-VerifiedFile $addonUrl $addonArchive '95e8666624304adbffe80253197cf8357c5325258307e336658268a6a6319aec'
$addonDir = (New-Item -ItemType Directory -Force -Path (Join-Path $realm 'prebuilds/node')).FullName
$addon = Join-Path $addonDir 'realm.node'
$unpack = @'
from pathlib import Path
import sys, tarfile
with tarfile.open(sys.argv[1], 'r:gz') as archive:
    member, = archive.getmembers()
    if not member.isfile() or member.name != 'prebuilds/node/realm.node':
        raise ValueError('Unexpected contents of official Realm addon archive.')
    Path(sys.argv[2]).write_bytes(archive.extractfile(member).read())
'@
Invoke-RecoveryPython @('-c', $unpack, $addonArchive, $addon)
Assert-FileHash $addon 'af30c823c4835580d3bbe5c3976c43cd1c67284d997bdfa0644135a18256ec2c'

@'
@echo off
"%~dp0runtime\python.exe" -I -X utf8 -m hum_local.ios_recovery_window --node "%~dp0tools\ios-realm\node.exe" --reader "%~dp0tools\ios-realm\read.mjs"
if errorlevel 1 pause
'@ | Set-Content -Encoding Ascii -LiteralPath (Join-Path $Bundle 'iPhone Recovery.cmd')

Push-Location -LiteralPath $reader
try {
    & '.\node.exe' -e "process.exit(process.arch === 'x64' && typeof require('realm') === 'function' ? 0 : 1)"
    if ($LASTEXITCODE -ne 0) { throw 'The packaged x64 Node and Realm addon could not load.' }
} finally {
    Pop-Location
}
Invoke-RecoveryPython @('-c', 'from hum_local.ios_encrypted import encrypted_backend; encrypted_backend()')
Invoke-RecoveryPython @('-m', 'hum_local.ios_recovery_window', '--help')
