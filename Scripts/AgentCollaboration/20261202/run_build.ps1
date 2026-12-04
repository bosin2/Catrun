param([Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_]+$')][string]$Label)
$ErrorActionPreference = 'Stop'
$BuildRoot = 'C:\Users\whghk\Catrun'
$BuildLock = Join-Path $BuildRoot 'Saved\ClaudeParallel\editor.lock'
$BuildOwner = Join-Path $BuildLock 'owner.txt'
$BuildLogs = Join-Path $BuildRoot "Saved\AgentCollaboration\20261202\cccc\build_$Label"
$BuildBatch = 'C:\Program Files\Epic Games\UE_5.8\Engine\Build\BatchFiles\Build.bat'
$BuildToken = "cccc-build $Label pid=$PID id=$([guid]::NewGuid())"
function Get-ActiveEngineBuild {
    @(Get-CimInstance Win32_Process -ErrorAction Stop | Where-Object {
        $_.Name -in @('UnrealEditor.exe','UnrealEditor-Cmd.exe','blender.exe','UnrealBuildTool.exe') -or
        ($_.Name -eq 'dotnet.exe' -and $_.CommandLine -match 'UnrealBuildTool')
    })
}
if ((Get-ActiveEngineBuild).Count -or (Test-Path -LiteralPath $BuildLock)) { throw 'Shared engine/build is busy' }
if ((Get-PSDrive C).Free -lt 2GB) { throw 'Insufficient C: headroom for a native build' }
if (Test-Path -LiteralPath $BuildLogs) { throw 'Build label already exists' }
$BuildExit = $null
New-Item -ItemType Directory -Path $BuildLock -ErrorAction Stop | Out-Null
try {
    [IO.File]::WriteAllText($BuildOwner, $BuildToken)
    if ((Get-ActiveEngineBuild).Count) { throw 'Another engine/build started during lock acquisition' }
    New-Item -ItemType Directory -Path $BuildLogs | Out-Null
    $BuildArgs = @('CatrunEditor','Win64','Development',"-Project=$BuildRoot\Catrun.uproject",'-WaitMutex','-NoHotReloadFromIDE','-NoUBA','-MaxParallelActions=1')
    @{ owner=$BuildToken; executable=$BuildBatch; arguments=$BuildArgs; started_at=(Get-Date).ToString('o') } |
        ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $BuildLogs 'launch.json') -Encoding utf8
    Push-Location -LiteralPath $BuildRoot
    try {
        # Runs synchronously in this existing console; never starts a visible helper window.
        & $BuildBatch @BuildArgs 2>&1 | Tee-Object -FilePath (Join-Path $BuildLogs 'build.log')
        $BuildExit = $LASTEXITCODE
    } finally { Pop-Location }
    $BuildDll = Join-Path $BuildRoot 'Binaries\Win64\UnrealEditor-Catrun.dll'
    @{ exit_code=$BuildExit; finished_at=(Get-Date).ToString('o'); dll_sha256=if(Test-Path -LiteralPath $BuildDll){(Get-FileHash -LiteralPath $BuildDll).Hash}else{$null} } |
        ConvertTo-Json | Set-Content -LiteralPath (Join-Path $BuildLogs 'result.json') -Encoding utf8
    Write-Output "CCCC_BUILD_EXIT $BuildExit"
} finally {
    $BuildStillActive = $true
    try { $BuildStillActive = (Get-ActiveEngineBuild).Count -gt 0 } catch { }
    if (-not $BuildStillActive -and (Test-Path -LiteralPath $BuildOwner) -and ([IO.File]::ReadAllText($BuildOwner) -ceq $BuildToken)) {
        Remove-Item -LiteralPath $BuildOwner
        Remove-Item -LiteralPath $BuildLock
        Write-Output 'CCCC_BUILD_OWN_LOCK_RELEASED'
    } else { Write-Warning 'Retaining lock: active process or ownership not confirmed' }
}
if ($null -eq $BuildExit) { throw 'Native build exit was not observed' }
exit $BuildExit
