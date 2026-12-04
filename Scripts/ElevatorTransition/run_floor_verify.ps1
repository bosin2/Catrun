<#
Read-only elevator PIE checks, d3d12, isolated saves, shared editor lock.
Executes the repository harness. Every run has new evidence and an identity token;
old reports are never copied into a new result or overwritten.
#>
param([ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Name = ('Verify_' + (Get-Date -Format 'yyyyMMdd_HHmmss_fff')))
$ErrorActionPreference = 'Stop'
$root = 'C:\Users\whghk\Catrun'
$Lock = [IO.Path]::GetFullPath("$root\Saved\ClaudeParallel\editor.lock")
if ($Lock -cne 'C:\Users\whghk\Catrun\Saved\ClaudeParallel\editor.lock') { throw 'Unexpected shared lock path' }
$vr = Join-Path $root "Saved\ElevatorFloor\$Name"
if (Test-Path -LiteralPath $vr) { throw "Run already exists: $vr" }
New-Item -ItemType Directory -Path $vr | Out-Null
$verify = Join-Path $root 'Scripts\Regression20261126\elevator_redirect_verify.py'
$runtime = Join-Path $root 'Scripts\ElevatorTransition\verify_runtime.py'
$reportPath = Join-Path $vr 'Evidence\report.json'
$runId = [guid]::NewGuid().ToString()
$ownerPath = Join-Path $Lock 'owner.txt'
$owner = "elevator-floor verify $Name pid=$PID id=$runId"
$q = $null
$oldOut = $env:CATRUN_ELEVATOR_VERIFY_OUT; $oldId = $env:CATRUN_ELEVATOR_VERIFY_ID
function BusyProcesses { @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -match '^(UnrealEditor|UnrealEditor-Cmd|UnrealBuildTool|Build)$' }) }
function Hashes {
    $modulePath = Join-Path $root 'Binaries\Win64\UnrealEditor.modules'
    $modules = Get-Content -LiteralPath $modulePath -Raw | ConvertFrom-Json
    $dll = Join-Path "$root\Binaries\Win64" $modules.Modules.Catrun
    Get-ChildItem "$root\Content\Maps\*.umap", $dll, $modulePath, "$root\Content\Cinematics\ElevatorTransition" -Recurse -File |
        Sort-Object FullName -Unique | Get-FileHash | ForEach-Object { "$($_.Hash) $($_.Path)" }
}
$deadline = (Get-Date).AddMinutes(60); $have = $false
while (-not $have) {
    if ((Get-Date) -gt $deadline) { throw 'Shared editor lock wait timed out' }
    if ((BusyProcesses).Count -eq 0 -and -not (Test-Path -LiteralPath $Lock)) { try { New-Item -ItemType Directory -Path $Lock -ErrorAction Stop | Out-Null; $have = $true } catch { } }
    if (-not $have) { Start-Sleep -Seconds 5 }
}
[IO.File]::WriteAllText($ownerPath, $owner)
try {
    if ((BusyProcesses).Count -ne 0) { throw 'Another editor/build started while acquiring lock' }
    $before = Hashes
    $before | Set-Content -LiteralPath (Join-Path $vr 'hashes_before.txt') -Encoding UTF8
    $env:CATRUN_ELEVATOR_VERIFY_OUT = Join-Path $vr 'Evidence'
    $env:CATRUN_ELEVATOR_VERIFY_ID = $runId
    @{ run_id=$runId; started_utc=[DateTime]::UtcNow.ToString('o'); harness=$verify; runtime=$runtime;
       source_hashes=@(Get-FileHash -LiteralPath $verify,$runtime | Select-Object Path,Hash); report=$reportPath } |
        ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $vr 'manifest.json') -Encoding UTF8
    $verifyArg = $verify.Replace('\','/')
    $b = @("`"$root\Catrun.uproject`"", '/Game/Maps/Stage2', "-ExecCmds=`"Slate.bAllowThrottling 0,t.IdleWhenNotForeground 0,py $verifyArg`"",
        '-Multiprocess', '-RenderOffscreen', '-d3d12', '-unattended', '-nop4', '-NoSaveConfig', '-NoCrashDialog', '-nosplash', '-onethread', '-NoAsyncLoadingThread', '-SaveToUserDir', '-NoLiveCoding', '-NoSound',
        "-UserDir=`"$vr\User`"", "-abslog=`"$vr\editor.log`"", '-ResX=1280', '-ResY=720', '-windowed',
        '-dpcvars=Editor.AsyncStaticMeshCompilation=0,Editor.AsyncSkinnedAssetCompilation=0,p.EnableDeferredPhysicsCreation=0,p.Chaos.EnableAsyncInitBody=0',
        '-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocolEngine.ModelContextProtocolSettings]:bAutoStartServer=False',
        '-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.EditorLoadingSavingSettings]:bAutoSaveEnable=False',
        '-ini:EditorSettings:[/Script/UnrealEd.EditorPerformanceSettings]:bThrottleCPUWhenNotForeground=False', '-ini:Engine:[/Script/PythonScriptPlugin.PythonScriptPluginSettings]:bRemoteExecution=False',
        '-ini:Engine:[DevOptions.Shaders]:NumUnusedShaderCompilingThreads=14', '-ini:Engine:[DevOptions.Shaders]:ShaderCompilerCoreCountThreshold=999')
    $q = Start-Process 'C:\Program Files\Epic Games\UE_5.8\Engine\Binaries\Win64\UnrealEditor.exe' -ArgumentList $b -WorkingDirectory $root -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $vr 'stdout.log') -RedirectStandardError (Join-Path $vr 'stderr.log')
    "ELEVATOR_STARTED pid=$($q.Id) out=$vr"; $end = (Get-Date).AddMinutes(25)
    while (-not $q.HasExited -and (Get-Date) -lt $end) {
        Start-Sleep -Seconds 3
        # Ignore unrelated plugin LogPython errors; only this harness's failure tag stops its child.
        if ((Test-Path -LiteralPath "$vr\editor.log") -and (Select-String -LiteralPath "$vr\editor.log" -Pattern 'E23_TEST_FAILED_RETAINED_EDITOR' -Quiet)) {
            Stop-Process -Id $q.Id -Force -ErrorAction SilentlyContinue
            break
        }
        $q.Refresh()
    }
    if (-not $q.HasExited -and (Get-Date) -ge $end) { Stop-Process -Id $q.Id -Force -ErrorAction SilentlyContinue; throw 'Own editor exceeded 25 minute timeout' }
    if (-not $q.WaitForExit(10000)) { throw 'Own editor has not exited' }
    $q.Refresh()
    $after = Hashes
    $after | Set-Content -LiteralPath (Join-Path $vr 'hashes_after.txt') -Encoding UTF8
    $unchanged = -not (Compare-Object $before $after)
    if (-not (Test-Path -LiteralPath $reportPath)) { throw 'Fresh runtime report missing' }
    $report = Get-Content -LiteralPath $reportPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $failed = @($report.checks | Where-Object { -not $_.passed })
    $count = @($report.checks).Count
    $valid = $report.run_id -ceq $runId -and $report.success -eq $true -and $failed.Count -eq 0 -and $count -ge 74 -and $unchanged -and $q.ExitCode -eq 0
    @{ success=$valid; run_id=$runId; checks=$count; failed=$failed.Count; unchanged=$unchanged; exit_code=$q.ExitCode; report=$reportPath } |
        ConvertTo-Json | Set-Content -LiteralPath (Join-Path $vr 'summary.json') -Encoding UTF8
    "ELEVATOR_RESULT success=$valid checks=$count failed=$($failed.Count) unchanged=$unchanged exit=$($q.ExitCode)"
    if (-not $valid) { throw "Fresh elevator verification failed; inspect $reportPath" }
} finally {
    $env:CATRUN_ELEVATOR_VERIFY_OUT = $oldOut; $env:CATRUN_ELEVATOR_VERIFY_ID = $oldId
    if ($q -and -not $q.HasExited) { Stop-Process -Id $q.Id -Force -ErrorAction SilentlyContinue; [void]$q.WaitForExit(10000) }
    if ((Test-Path -LiteralPath $ownerPath) -and ([IO.File]::ReadAllText($ownerPath) -ceq $owner)) {
        if ($q -and -not $q.HasExited) { Write-Warning 'Own child still active; retaining lock' }
        else { Remove-Item -LiteralPath $ownerPath -Force; Remove-Item -LiteralPath $Lock -Force; "LOCK_RELEASED $(Get-Date -Format s)" }
    }
}
