[CmdletBinding()]
param(
    [switch]$Overwrite
)

$ErrorActionPreference = "Stop"

if ($env:OS -ne "Windows_NT") {
    throw "SplitView builds are supported on Windows."
}

$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$specPath = Join-Path $PSScriptRoot "SplitView.spec"
$distPath = Join-Path $projectRoot "dist"
$workPath = Join-Path $projectRoot "build\pyinstaller"
$builtExecutable = Join-Path $distPath "SplitView.exe"
$outputExecutable = Join-Path $projectRoot "SplitView.exe"

if ((Test-Path $outputExecutable) -and -not $Overwrite) {
    throw "SplitView.exe already exists. Pass -Overwrite to replace it."
}

$arguments = @(
    "-3.11",
    "-m",
    "PyInstaller",
    "--noconfirm",
    "--clean",
    "--distpath",
    $distPath,
    "--workpath",
    $workPath,
    $specPath
)

Push-Location $projectRoot
try {
    & py @arguments
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller failed with exit code $LASTEXITCODE."
    }
    if (-not (Test-Path $builtExecutable -PathType Leaf)) {
        throw "PyInstaller completed without creating $builtExecutable."
    }

    if ($Overwrite) {
        Copy-Item -LiteralPath $builtExecutable -Destination $outputExecutable -Force
    }
    else {
        Copy-Item -LiteralPath $builtExecutable -Destination $outputExecutable
    }
}
finally {
    Pop-Location
}

Write-Output "Built $outputExecutable"