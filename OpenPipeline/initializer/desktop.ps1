param([Parameter(Mandatory=$true)][string]$ChatLink)
$ErrorActionPreference = 'Stop'

function Find-DesktopExecutable([string]$appDirectory) {
    foreach ($name in @('ChatGPT.exe', 'Codex.exe')) {
        $candidate = Join-Path $appDirectory $name
        if (Test-Path -LiteralPath $candidate -PathType Leaf) { return $candidate }
    }
}

$package = Get-AppxPackage -Name 'OpenAI.Codex' -ErrorAction SilentlyContinue |
    Sort-Object Version -Descending | Select-Object -First 1
$desktop = if ($package) { Find-DesktopExecutable (Join-Path $package.InstallLocation 'app') }

if (!$desktop) {
    # The desktop distribution ships codex.exe under app/resources.
    $desktop = Get-Command codex.exe -All -ErrorAction SilentlyContinue |
        Where-Object { $_.Source -match '\\OpenAI\.Codex_[^\\]+\\app\\resources\\codex\.exe$' } |
        ForEach-Object { Find-DesktopExecutable (Split-Path (Split-Path $_.Source)) } |
        Select-Object -First 1
}

if (!$desktop) { throw 'Codex Desktop was not found. Install the app and run p init again.' }
Start-Process -FilePath $desktop -ArgumentList $ChatLink
