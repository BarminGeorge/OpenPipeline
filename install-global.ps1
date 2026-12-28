# Install the two launchers in a user-owned directory, without admin rights.
[CmdletBinding()]
param([string]$Directory, [switch]$UseLocalTemplate)
$ErrorActionPreference = 'Stop'
$userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
$paths = [Environment]::ExpandEnvironmentVariables($userPath) -split ';'
if (!$Directory) {
    $Directory = Join-Path $HOME '.local\bin'
    $existingBin = Join-Path $env:APPDATA 'npm'
    if ($paths -contains $existingBin -and (Test-Path -LiteralPath $existingBin -PathType Container)) {
        $Directory = $existingBin
    }
}
$Directory = [IO.Path]::GetFullPath($Directory)
$files = @('openpipeline', 'openpipeline.cmd', 'p.cmd')
foreach ($name in $files) {
    $target = Join-Path $Directory $name
    if ((Test-Path -LiteralPath $target) -and !(Select-String -LiteralPath $target -SimpleMatch 'OpenPipeline launcher' -Quiet)) {
        throw "Existing command: $target"
    }
}
[IO.Directory]::CreateDirectory($Directory) | Out-Null
foreach ($name in $files) {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot "bin\$name") -Destination (Join-Path $Directory $name)
}
$templatePointer = Join-Path $Directory 'openpipeline.template'
if ($UseLocalTemplate) {
    [IO.File]::WriteAllText($templatePointer, $PSScriptRoot.Replace('\', '/'))
} elseif (Test-Path -LiteralPath $templatePointer -PathType Leaf) {
    Remove-Item -LiteralPath $templatePointer
}
if ($paths -notcontains $Directory) {
    [Environment]::SetEnvironmentVariable('Path', "$userPath;$Directory", 'User')
    $env:Path += ";$Directory"
}
Write-Output "OpenPipeline launcher: $Directory\openpipeline.cmd"
