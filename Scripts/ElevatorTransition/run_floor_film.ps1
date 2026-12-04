<#
Elevator arrival floor check: one real -game d3d12 offscreen run (fixed 30 fps) under the shared editor lock.
Saves no package (-SaveToUserDir, isolated UserDir). Output: Saved\ElevatorFloor\<Name>\frames, report.json, game.log
#>
param([string]$Name = 'Before01', [int]$Every = 1, [string]$Probe = '', [string]$Map = '/Game/Maps/Stage2', [string]$GameScript = 'film_arrival_floor.py')
$ErrorActionPreference = 'Stop'
$Root = 'C:\Users\whghk\Catrun'
$Lock = Join-Path $Root 'Saved\ClaudeParallel\editor.lock'
$Ue = 'C:\Program Files\Epic Games\UE_5.8\Engine\Binaries\Win64\UnrealEditor.exe'
$Run = Join-Path $Root "Saved\ElevatorFloor\$Name"
New-Item -ItemType Directory -Force $Run | Out-Null
function Busy { @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -match '^(UnrealEditor|UnrealEditor-Cmd|UnrealBuildTool|Build)$' }) }
$deadline = (Get-Date).AddMinutes(60); $have = $false
while (-not $have) {
    if ((Get-Date) -gt $deadline) { 'FLOOR_WAIT_TIMEOUT'; exit 3 }
    if ((Busy).Count -eq 0 -and -not (Test-Path $Lock)) { try { New-Item -ItemType Directory $Lock -ErrorAction Stop | Out-Null; $have = $true } catch { } }
    if (-not $have) { Start-Sleep -Seconds 20 }
}
Set-Content -Path (Join-Path $Lock 'owner.txt') -Value "elevator-floor $Name $(Get-Date -Format s) pid $PID"
try {
    "FLOOR_LOCK_TAKEN $(Get-Date -Format s)"
    $env:FLOOR_RUN = $Run; $env:FLOOR_EVERY = "$Every"
    $uroot = $Root.Replace('\', '/')
    $a = @("`"$Root\Catrun.uproject`"", $Map, '-game', '-RenderOffscreen', '-d3d12', '-windowed', '-ResX=1280', '-ResY=720', '-ForceEnablePython', '-UseFixedTimeStep', '-FPS=30',
        "-ExecCmds=`"t.IdleWhenNotForeground 0,DisableAllScreenMessages,py $uroot/Scripts/ElevatorTransition/$GameScript`"",
        '-unattended', '-NoSplash', '-NoSound', '-nop4', '-NoSaveConfig', '-SaveToUserDir', '-Multiprocess', '-NoLiveCoding', '-NoCrashDialog',
        "-UserDir=`"$Root\Saved\ElevatorFloor\Users\$Name`"", "-abslog=`"$Run\game.log`"",
        '-ini:Engine:[/Script/PythonScriptPlugin.PythonScriptPluginSettings]:bRemoteExecution=False', '-ini:Engine:[DevOptions.Shaders]:NumUnusedShaderCompilingThreads=12')
    if ($Probe) {
        $a = @("`"$Root\Catrun.uproject`"", '-run=pythonscript', "-script=$uroot/Scripts/ElevatorTransition/$Probe", '-nullrhi', '-unattended', '-NoSplash', '-NoSound', '-nop4',
            '-NoSaveConfig', '-SaveToUserDir', '-Multiprocess', '-NoLiveCoding', "-UserDir=`"$Root\Saved\ElevatorFloor\Users\$Name`"", "-abslog=`"$Run\game.log`"")
        $Ue = $Ue.Replace('UnrealEditor.exe', 'UnrealEditor-Cmd.exe')
    }
    $p = Start-Process $Ue -ArgumentList $a -WorkingDirectory $Root -WindowStyle Hidden -PassThru
    "FLOOR_STARTED pid $($p.Id)"
    if (-not $p.WaitForExit(1800000)) { 'FLOOR_TIMEOUT'; Stop-Process -Id $p.Id -Force }
    "FLOOR_EXIT $($p.ExitCode) frames $((Get-ChildItem "$Run\frames" -ErrorAction SilentlyContinue).Count)"
    Select-String "$Run\game.log" -Pattern 'FLOOR_|FLOORPROBE_|Traceback|Fatal error|LogCatrunElevator' -ErrorAction SilentlyContinue | Select-Object -Last 15 | ForEach-Object { $_.Line.Substring(0, [math]::Min(300, $_.Line.Length)) }
} finally {
    if ((Get-Content (Join-Path $Lock 'owner.txt') -ErrorAction SilentlyContinue) -match 'elevator-floor') { Remove-Item -Recurse -Force $Lock }
    "FLOOR_LOCK_RELEASED $(Get-Date -Format s)"
}
