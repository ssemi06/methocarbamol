param(
    [Parameter(Mandatory, Position=0)] [ValidateSet('setup','plan','validate')] [string]$Action,
    [string]$Smiles,
    [string]$TargetId,
    [string]$Output,
    [string]$Model = 'gpt-6.1-sol',
    [string]$EnvironmentRoot,
    [string]$Python
)

$ErrorActionPreference = 'Stop'
$sourceCommit = 'e4ff392ef0e9bdd58799922444901d6e76e5e6fd'
if (-not $EnvironmentRoot) {
    $cache = [Environment]::GetFolderPath('LocalApplicationData')
    $EnvironmentRoot = Join-Path $cache 'synthesis-report/synthex'
}
$checkout = [IO.Path]::GetFullPath((Join-Path $EnvironmentRoot $sourceCommit))
if (-not $Python) {
    if ($env:OS -eq 'Windows_NT') { $Python = Join-Path $checkout '.venv/Scripts/python.exe' }
    else { $Python = Join-Path $checkout '.venv/bin/python' }
}

if ($Action -eq 'setup') {
    $null = Get-Command git, uv
    if (-not (Test-Path -LiteralPath $checkout)) {
        $null = New-Item -ItemType Directory -Force -Path $EnvironmentRoot
        & git clone --branch submission --single-branch https://github.com/schwallergroup/synthex.git $checkout
        if ($LASTEXITCODE -ne 0) { throw 'Cannot clone the pinned SynthEx source.' }
        & git -C $checkout checkout --detach $sourceCommit
        if ($LASTEXITCODE -ne 0) { throw 'Cannot check out the pinned SynthEx commit.' }
    }
    $actual = & git -C $checkout rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or $actual -ne $sourceCommit) { throw "Unexpected revision in $checkout" }
    & uv sync --directory $checkout --python 3.11 --frozen
    if ($LASTEXITCODE -ne 0) { throw 'uv could not install the upstream locked environment.' }
    $runtimeLock = Join-Path $PSScriptRoot 'sdk-requirements.txt'
    & uv pip install --python $Python -r $runtimeLock
    exit $LASTEXITCODE
}

if (-not $Output) { throw 'Supply -Output with the run directory.' }
if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) { throw 'Run setup first or supply -Python for an existing SynthEx environment.' }
$entryPoint = Join-Path $PSScriptRoot 'course/cli.py'
if ($Action -eq 'validate') {
    & $Python -B -X utf8 $entryPoint validate $Output
    exit $LASTEXITCODE
}
if (-not $Smiles -or -not $TargetId) { throw 'Plan requires -Smiles and -TargetId.' }
$oldKey = $env:OPENAI_API_KEY
try {
    $env:OPENAI_API_KEY = ''
    & $Python -B -X utf8 $entryPoint plan --backend codex --model $Model --smiles $Smiles --target-id $TargetId --output $Output --max-calls 20 --request-timeout 120 --run-timeout 600
    $result = $LASTEXITCODE
} finally {
    $env:OPENAI_API_KEY = $oldKey
}
exit $result
