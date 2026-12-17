param(
    [string]$OutputDir = (Join-Path $PSScriptRoot ("unity-runs\" + (Get-Date -Format "yyyyMMdd-HHmmss"))),
    [string]$Python = "python"
)
$ErrorActionPreference = "Stop"
$player = Join-Path $PSScriptRoot "ClarityLab\Build\ClarityLab.exe"
if (!(Test-Path -LiteralPath $player)) {
    throw "ClarityLab.exe lipseste. Construiti aplicatia conform instructiunilor din README."
}
if (Test-Path -LiteralPath $OutputDir) { throw "Alegeti un director nou: $OutputDir" }
$root = (New-Item -ItemType Directory -Path $OutputDir).FullName
foreach ($task in "Capture", "Profile") {
    $name = if ($task -eq "Capture") { "captures" } else { "profile" }
    $folder = Join-Path $root $name
    $log = Join-Path $root "$name.log"
    $arguments = "-force-d3d11 -screen-fullscreen 0 -popupwindow -screen-width 1920 -screen-height 1080 " +
                 "-lab$task `"$folder`" -logFile `"$log`""
    Write-Host "ClarityLab: $task"
    $process = Start-Process -FilePath $player -ArgumentList $arguments -PassThru -Wait
    if ($process.ExitCode -ne 0 -or !(Select-String -LiteralPath $log -SimpleMatch "ClarityLab complete:" -Quiet)) {
        throw "Eroare in $task. Consultati $log"
    }
}
& $Python (Join-Path $PSScriptRoot "unity_eval.py") $root
if ($LASTEXITCODE -ne 0) { throw "Evaluarea a esuat: $root" }
Write-Host "Rezultate: $root\analysis"
