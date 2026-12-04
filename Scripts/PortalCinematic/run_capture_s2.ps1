<#
Stage2-arrival-only capture (2026-12-02): offscreen d3d12 PIE on /Game/Maps/Stage2, capture_s2.py reloads it with
?FromStage1Portal and records the arrival. Saves nothing. Same shared lock / wait rules as run_editor.ps1.
#>
param([string]$Label = 'run')
$ErrorActionPreference = 'Stop'
$Root = 'C:\Users\whghk\Catrun'
$Here = Join-Path $Root 'Scripts\PortalCinematic'
$Out = Join-Path $Root 'Saved\PortalCinematic'
$Lock = Join-Path $Root 'Saved\ClaudeParallel\editor.lock'
$Eng = 'C:\Program Files\Epic Games\UE_5.8\Engine\Binaries\Win64'
New-Item -ItemType Directory -Force $Out | Out-Null

function Join-Quoted($a) { ($a | ForEach-Object { if ($_ -match '\s') { '"' + $_ + '"' } else { $_ } }) -join ' ' }
function Busy { @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -match '^(UnrealEditor|UnrealEditor-Cmd|UnrealBuildTool|Build)$' }) }
$deadline = (Get-Date).AddMinutes(40)
$have = $false
while (-not $have) {
    if ((Get-Date) -gt $deadline) { Write-Output 'PORTALCINE_WAIT_TIMEOUT'; exit 3 }
    if ((Busy).Count -eq 0 -and -not (Test-Path $Lock)) {
        try { New-Item -ItemType Directory $Lock -ErrorAction Stop | Out-Null; $have = $true } catch { }
    }
    if (-not $have) { Start-Sleep -Seconds 20 }
}
Set-Content -Path (Join-Path $Lock 'owner.txt') -Value "portal-cinematic capture-s2 $Label $(Get-Date -Format s) pid $PID"
$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
try {
    Write-Output "PORTALCINE_LOCK_TAKEN $(Get-Date -Format s)"
    $log = Join-Path $Out "capture-s2-$Label-$stamp.log"
    $user = Join-Path $Out "User-capture-s2-$Label-$stamp"
    $common = @('-unattended', '-NoSplash', '-NoSound', '-nop4', '-NoSaveConfig', '-SaveToUserDir', '-Multiprocess', '-NoLiveCoding',
        "-UserDir=$user", "-abslog=$log",
        '-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.EditorLoadingSavingSettings]:bAutoSaveEnable=False',
        '-ini:EditorPerProjectUserSettings:[/Script/LiveCoding.LiveCodingSettings]:bEnabled=False')
    $env:CATRUN_PORTAL_LABEL = $Label
    $script = (Join-Path $Here 'capture_s2.py').Replace('\', '/')
    $args_ = @("$Root\Catrun.uproject", '/Game/Maps/Stage2', '-RenderOffscreen', '-d3d12', '-onethread', '-windowed', '-ResX=1280', '-ResY=720',
        '-UseFixedTimeStep', '-FPS=30',
        '-ini:EditorSettings:[/Script/UnrealEd.EditorPerformanceSettings]:bThrottleCPUWhenNotForeground=False',
        '-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.LevelEditorPlaySettings]:LastExecutedPlayModeType=PlayMode_InEditorFloating,[/Script/UnrealEd.LevelEditorPlaySettings]:NewWindowWidth=1280,[/Script/UnrealEd.LevelEditorPlaySettings]:NewWindowHeight=720',
        "-ExecCmds=Slate.bAllowThrottling 0,t.IdleWhenNotForeground 0,py $script") + $common
    $p = Start-Process -FilePath (Join-Path $Eng 'UnrealEditor.exe') -ArgumentList (Join-Quoted $args_) -PassThru -WindowStyle Hidden
    Write-Output "PORTALCINE_STARTED pid=$($p.Id) log=$log"
    $limit = (Get-Date).AddMinutes(35)
    while (-not $p.HasExited) {
        if ((Get-Date) -gt $limit) { Stop-Process -Id $p.Id -Force; Write-Output 'PORTALCINE_KILLED_TIMEOUT'; break }
        if ( (Test-Path $log) -and (Select-String -Path $log -Pattern 'PORTALCINE_CAPTURE_DONE' -Quiet)) {
            Start-Sleep -Seconds 8
            if (-not $p.HasExited) { Stop-Process -Id $p.Id -Force }
            break
        }
        Start-Sleep -Seconds 5
    }
    Start-Sleep -Seconds 2
    $hits = @()
    if (Test-Path $log) { $hits = Select-String -Path $log -Pattern 'PORTALCINE_|Traceback|AssertionError|Error: ' | ForEach-Object { $_.Line.Substring(0, [Math]::Min(600, $_.Line.Length)) } }
    $hits | Select-Object -Last 40 | ForEach-Object { Write-Output $_ }
    Write-Output "PORTALCINE_EXIT $($p.ExitCode)"
} finally {
    if (Test-Path $Lock) { if ((Get-Content (Join-Path $Lock "owner.txt") -ErrorAction SilentlyContinue) -match "portal-cinematic") { Remove-Item -Recurse -Force $Lock } } else { Write-Output "PORTALCINE_LOCK_ALREADY_GONE" }
    Write-Output "PORTALCINE_LOCK_RELEASED $(Get-Date -Format s)"
}
