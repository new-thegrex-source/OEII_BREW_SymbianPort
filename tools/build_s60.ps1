# Build the native S60 application. Run on the SDK drive.
param(
    [Parameter(Mandatory=$true)][string]$Sdk,
    [Security.SecureString]$Passphrase,
    [string]$Certificate,
    [string]$Key,
    [switch]$CompileOnly
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path "$PSScriptRoot\..").Path
$base = (Resolve-Path $Sdk).Path.TrimEnd('\')
if ($root.Substring(0,2) -ne $base.Substring(0,2)) {throw 'Use the same drive for the SDK and the project.'}
$epoc = Join-Path $base 'epoc32'
if (!$CompileOnly) {
    if (!$Certificate -or !$Key) { throw 'Specify -Certificate and -Key for local signing, or use -CompileOnly.' }
    $certificatePath = (Resolve-Path -LiteralPath $Certificate).Path
    $keyPath = (Resolve-Path -LiteralPath $Key).Path
}
$oldPath = $env:PATH
$oldRoot = $env:EPOCROOT
Push-Location $root
try {
    $env:EPOCROOT = $base.Substring(2) + '\'
    $env:PATH = "$epoc\tools;$epoc\gcc\bin;$oldPath"
    New-Item -ItemType Directory -Force build | Out-Null
    if (!$CompileOnly) {
        if (!(Test-Path -LiteralPath 'data\icon.png')) { throw 'Provide a local data\icon.png (see SYMBIAN.md).' }
        New-Item -ItemType Directory -Force Release\oe2\maps | Out-Null
        Copy-Item gamedata\orcsandelves2.bar,gamedata\orcsandelves2.mod Release\oe2
        foreach ($file in 'sound.zip','russian.zip') {
            if (!(Test-Path -LiteralPath "Release\oe2\$file")) {throw "Prepare $file first (see SYMBIAN.md)."}
        }
        & "$PSScriptRoot\build_icon.ps1"
    }
    Set-Location "$root\group"
    & cmd.exe /d /c 'call bldmake bldfiles && call abld build gcce urel > ..\build\symbian.log 2>&1'
    # Some ABLD versions report success on a failed compile. Check the log too.
    if ($LASTEXITCODE -ne 0 -or (Select-String -Quiet -Path ..\build\symbian.log -Pattern 'error:|error [0-9]|undefined reference|fatal error|make.*\*\*\*|cannot find')) {
        Get-Content ..\build\symbian.log -Tail 30
        throw 'GCCE failed. See build\symbian.log.'
    }
    if ($CompileOnly) {
        Copy-Item "$epoc\release\gcce\urel\oe2.exe","$epoc\data\oe2.rsc","$epoc\data\oe2_reg.rsc" -Destination "$root\build"
        Write-Output "Compiled oe2.exe and resources in $root\build"
        return
    }
    Set-Location "$root\sis"
    Copy-Item "$epoc\release\gcce\urel\oe2.exe","$epoc\data\oe2.rsc","$epoc\data\oe2_reg.rsc",..\build\oe2.mif,..\build\oe2.mbm -Destination .
    & makesis oe2.pkg oe2.sis
    if ($LASTEXITCODE -ne 0) {throw 'MakeSIS failed'}
    if (!$Passphrase) { $Passphrase = Read-Host -AsSecureString 'Signing key password' }
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($Passphrase)
    try {
        & signsis -s oe2.sis ..\build\OEII.sisx $certificatePath $keyPath ([Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr))
        if ($LASTEXITCODE -ne 0) {throw 'SignSIS failed'}
    } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
    & signsis -o ..\build\OEII.sisx
    if ($LASTEXITCODE -ne 0) {throw 'SignSIS cannot read the package'}
    Set-Location $root
    & python tools\verify_sis.py build\OEII.sisx
    if ($LASTEXITCODE -ne 0) {throw 'Package verification failed'}
    Copy-Item build\OEII.sisx Release\OEII.sisx
    $digest = Get-FileHash Release\OEII.sisx -Algorithm SHA256
    [IO.File]::WriteAllText((Join-Path $root 'Release\OEII.sha256'), $digest.Hash.ToLowerInvariant() + "  OEII.sisx`n", [Text.Encoding]::ASCII)
    $digest
} finally {
    Pop-Location
    $env:PATH = $oldPath
    $env:EPOCROOT = $oldRoot
}
