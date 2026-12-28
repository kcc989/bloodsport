# Run on Windows 10/11 x64 in a trusted local NTFS directory, without admin.
param([string]$Probe = "$PSScriptRoot\..\..\target\platform-win64\files.exe")
$ErrorActionPreference = "Stop"
$exe = (Resolve-Path -LiteralPath $Probe).Path
$work = Join-Path (Get-Location).Path ("bs-files-" + [Guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $work | Out-Null
$jump = Join-Path $work "assets\jump"
Push-Location -LiteralPath $work
try {
    New-Item -ItemType Directory -Path "assets\nested","outside" | Out-Null
    [IO.File]::WriteAllBytes("$work\assets\nested\small", [Text.Encoding]::ASCII.GetBytes("good"))
    [IO.File]::WriteAllBytes("$work\assets\empty", [byte[]]::new(0))
    [IO.File]::WriteAllBytes("$work\outside\secret", [Text.Encoding]::ASCII.GetBytes("deny"))
    New-Item -ItemType HardLink -Path "assets\hard" -Target "$work\outside\secret" | Out-Null
    New-Item -ItemType Junction -Path $jump -Target "$work\outside" | Out-Null
    $bytes = [byte[]]::new(164001)
    for ($i = 0; $i -lt $bytes.Length; $i++) { $bytes[$i] = $i -band 255 }
    [IO.File]::WriteAllBytes("$work\assets\large", $bytes)
    & $exe
    if ($LASTEXITCODE -ne 0) { throw "File probe failed ($LASTEXITCODE)" }
} finally {
    Pop-Location
    # Unlink only this disposable junction before recursively deleting the fixture.
    if ([IO.Directory]::Exists($jump)) { [IO.Directory]::Delete($jump, $false) }
    Remove-Item -LiteralPath $work -Recurse -Force
}
