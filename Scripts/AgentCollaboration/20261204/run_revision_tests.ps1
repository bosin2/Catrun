<# Focused, isolated NullRHI tests. Never builds or modifies shared assets. #>
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_]+$')][string]$Label,
    [ValidateRange(1,15)][int]$TimeoutMinutes = 5,
    [switch]$PlanOnly
)
$ErrorActionPreference = 'Stop'
$Root = 'D:\Catrun'
$Run = Join-Path $Root "Saved\CineSets20261202\$Label"
$Exe = 'C:\Program Files\Epic Games\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe'
$Tests = @(
    'Catrun.Rendering.WallTransparency.SwitchAndRestore',
    'Catrun.UI.WatercolorTransition.PreparePictureKeepsFullRevealAndReusesBrush',
    'Catrun.UI.WatercolorTransition.PreparedPaintRequiresLaterFrameAndResets'
)
$Reservation = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback,0)
$Reservation.Server.ExclusiveAddressUse = $true
$Reservation.Start()
$Port = ([Net.IPEndPoint]$Reservation.LocalEndpoint).Port
$Arguments = @("`"$Root\Catrun.uproject`"",'-nullrhi','-unattended','-NoSplash','-NoSound','-nop4',
    '-NoSaveConfig','-NoLiveCoding','-NoCrashDialog','-Multiprocess','-SaveToUserDir',
    "-UserDir=`"$Run\User`"", "-abslog=`"$Run\ue.log`"", "-ReportExportPath=`"$Run\Report`"",
    ('-ExecCmds="Automation RunTests '+($Tests -join '+')+'"'),'-TestExit="Automation Test Queue Empty"',
    "-ModelContextProtocolPort=$Port",
    '-ini:Engine:[/Script/PythonScriptPlugin.PythonScriptPluginSettings]:bRemoteExecution=False',
    '-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.EditorLoadingSavingSettings]:bAutoSaveEnable=False')
if ($PlanOnly) {
    @{executable=$Exe;arguments=$Arguments;run=$Run;expected_tests=$Tests;window_style='Hidden';
      maximum_total_UE_processes=2;timeout_minutes=$TimeoutMinutes} | ConvertTo-Json -Depth 5
    $Reservation.Stop()
    exit 0
}
function Assert-Available {
    $Processes = @(Get-CimInstance Win32_Process)
    $Builds = @($Processes | Where-Object {
        $_.Name -in @('UnrealBuildTool.exe','Build.exe','cl.exe','link.exe','clang-cl.exe','lld-link.exe') -or
        ($_.Name -eq 'dotnet.exe' -and $_.CommandLine -match 'UnrealBuildTool') -or
        ($_.Name -eq 'cmd.exe' -and $_.CommandLine -match '[/\\]Build\.bat')
    })
    if ($Builds.Count -or (Test-Path -LiteralPath (Join-Path $Root 'Saved\ClaudeParallel\editor.lock'))) {
        throw 'Native build or serial editor lock active; await root coordination'
    }
    if (@($Processes | Where-Object {$_.Name -in @('UnrealEditor.exe','UnrealEditor-Cmd.exe')}).Count -ge 2) {
        throw 'Two UE processes already active'
    }
}
function Protected-Hashes {
    $Hashes = @{}
    foreach ($Entry in @(@('Content','*.umap'),@('Config','*.ini'),@('Saved\SaveGames','*'))) {
        $Folder = Join-Path $Root $Entry[0]
        if (Test-Path -LiteralPath $Folder) {
            Get-ChildItem -LiteralPath $Folder -File -Recurse -Filter $Entry[1] | ForEach-Object {
                $Hashes[$_.FullName] = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash
            }
        }
    }
    return $Hashes
}
$Process = $null
$Owner = $null
$RunCreated = $false
$Result = @{ok=$false;exit_code=$null;error=$null;expected_tests=$Tests}
try {
    Assert-Available
    if (-not (Test-Path -LiteralPath $Exe)) { throw 'Unreal executable missing' }
    if (Test-Path -LiteralPath $Run) { throw 'Fresh run label required' }
    $Before = Protected-Hashes
    New-Item -ItemType Directory -Path (Join-Path $Run 'User') -Force | Out-Null
    $RunCreated = $true
    $Before | ConvertTo-Json -Depth 3 | Set-Content -LiteralPath (Join-Path $Run 'protected_before.json') -Encoding utf8
    Assert-Available
    $Reservation.Stop()
    $Process = Start-Process -FilePath $Exe -ArgumentList $Arguments -WorkingDirectory $Root -WindowStyle Hidden -PassThru
    $OwnedStart = $Process.StartTime.ToUniversalTime()
    $Owner = @{pid=$Process.Id;process_start_utc=$OwnedStart.ToString('o');executable=$Exe;arguments=$Arguments;
        expected_tests=$Tests;model_context_protocol_port=$Port;window_style='Hidden';finished=$false}
    $Owner | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $Run 'owner.json') -Encoding utf8
    Write-Output "REVISION_TESTS_STARTED pid $($Process.Id) run $Run"
    $Deadline = [DateTime]::UtcNow.AddMinutes($TimeoutMinutes)
    while (-not $Process.WaitForExit(1000)) {
        if ([DateTime]::UtcNow -gt $Deadline) {
            # Stop only this launch's still-matching process, never another UE.
            $Live = Get-Process -Id $Process.Id -ErrorAction SilentlyContinue
            if ($Live -and $Live.StartTime.ToUniversalTime() -eq $OwnedStart) {
                Stop-Process -InputObject $Live -ErrorAction Stop
                $Process.WaitForExit()
            }
            throw 'Owned test process exceeded bounded timeout'
        }
    }
    $Process.Refresh()
    $Result.exit_code = $Process.ExitCode
    $Report = Get-Content -LiteralPath (Join-Path $Run 'Report\index.json') -Raw | ConvertFrom-Json
    $Rows = @($Report.tests | Select-Object fullTestPath,state,warnings,errors)
    $Result.passed = $Report.succeeded
    $Result.failed = $Report.failed
    $Result.not_run = $Report.notRun
    $Result.warnings = $Report.succeededWithWarnings
    $Result.tests = $Rows
    $Result.expected_tests_matched = $Rows.Count -eq $Tests.Count -and @($Tests | Where-Object {$_ -notin $Rows.fullTestPath}).Count -eq 0
    $After = Protected-Hashes
    $Result.protected_unchanged = $Before.Count -eq $After.Count -and @($Before.Keys | Where-Object {
        -not $After.ContainsKey($_) -or $After[$_] -cne $Before[$_]
    }).Count -eq 0
    $Result.ok = $Result.exit_code -eq 0 -and $Result.expected_tests_matched -and $Result.protected_unchanged -and
        $Report.failed -eq 0 -and $Report.notRun -eq 0 -and @($Rows | Where-Object {$_.state -ne 'Success'}).Count -eq 0
} catch {
    $Result.error = $_.ToString()
} finally {
    $Reservation.Stop()
    $Result.finished_utc = [DateTime]::UtcNow.ToString('o')
    if ($Owner) {
        $Owner.finished = $Process.HasExited
        $Owner.exit_code = $Result.exit_code
        $Owner | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $Run 'owner.json') -Encoding utf8
    }
    if ($RunCreated) {
        $Result | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $Run 'result.json') -Encoding utf8
    }
}
$Result | ConvertTo-Json -Depth 6
if (-not $Result.ok) { exit 1 }
exit 0
