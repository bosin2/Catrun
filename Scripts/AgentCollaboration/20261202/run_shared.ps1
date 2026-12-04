param(
    [ValidateSet('Build','Author','Runtime','PIE','Tests','UITests','Progress')][string]$Mode,
    [string]$Script,
    [string]$Map = '/Game/Maps/Stage3',
    [string]$Filter = 'Catrun.Stage2.+Catrun.Stage3.',
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Label,
    [int]$WaitMinutes = 45,
    [string]$WipeMaterial,
    [string]$WipeImage,
    [string]$WipeWidget,
    [string]$WipeMaskOut
)
$ErrorActionPreference = 'Stop'
if ($WipeMaskOut) {
    if ($Mode -ne 'UITests' -or -not [IO.Path]::IsPathFullyQualified($WipeMaskOut)) { throw 'WipeMaskOut requires UITests and an absolute new directory' }
    $WipeMaskOut = [IO.Path]::GetFullPath($WipeMaskOut).TrimEnd('\')
    $MaskRoot = 'D:\CatrunCandidates\CutsceneMedia'
    if ((Split-Path -Parent $WipeMaskOut) -ine $MaskRoot -or (Split-Path -Leaf $WipeMaskOut) -notmatch '^Run_[A-Za-z0-9_]+$') { throw 'Mask export must use a new Run_* directory immediately inside D:\CatrunCandidates\CutsceneMedia' }
    if (Test-Path -LiteralPath $WipeMaskOut) { throw 'Mask export directory already exists' }
}
if ($Mode -eq 'UITests') {
    if ($WipeMaterial -notmatch '^/Game/UI/Transitions/CodexClaude_20261202/Run_[A-Za-z0-9_]+/M_UI_WatercolorWipe$') { throw 'Expected isolated watercolor UI material' }
    if ($WipeImage -notmatch '^/Game/UI/Transitions/CodexClaude_20261202/Run_[A-Za-z0-9_]+/T_WatercolorWipe_PreviewSource$') { throw 'Expected isolated watercolor preview image' }
    if ((Split-Path $WipeMaterial -Parent) -cne (Split-Path $WipeImage -Parent)) { throw 'UI material and preview must belong to the same run' }
    if ($WipeWidget -and $WipeWidget -notmatch '^/Game/UI/Transitions/CodexClaude_20261202/WidgetRun_[A-Za-z0-9_]+/WBP_WatercolorTransition\.WBP_WatercolorTransition_C$') { throw 'Expected isolated authored widget Blueprint class' }
    $Filter = 'Catrun.QA.WatercolorWipe.+Catrun.QA.WatercolorTransition.'
}
$Root = 'C:\Users\whghk\Catrun'
$Engine = 'C:\Program Files\Epic Games\UE_5.8\Engine'
$Lock = [IO.Path]::GetFullPath((Join-Path $Root 'Saved\ClaudeParallel\editor.lock'))
$ExpectedLock = [IO.Path]::GetFullPath('C:\Users\whghk\Catrun\Saved\ClaudeParallel\editor.lock')
if ($Lock -cne $ExpectedLock) { throw 'Unexpected shared lock path' }
$OwnerPath = Join-Path $Lock 'owner.txt'
$Token = "codex-collab $Mode $Label pid=$PID id=$([guid]::NewGuid())"
$Out = Join-Path $Root "Saved\AgentCollaboration\20261202\$Label"
if (Test-Path -LiteralPath $Out) { throw "Run already exists: $Out" }
New-Item -ItemType Directory -Path $Out | Out-Null
function Get-BusyProcesses {
    @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -match '^(UnrealEditor|UnrealEditor-Cmd|UnrealBuildTool|Build)$' })
}
$Deadline = (Get-Date).AddMinutes($WaitMinutes)
$Acquired = $false
while (-not $Acquired) {
    if ((Get-Date) -gt $Deadline) { throw 'Shared editor lock wait timed out' }
    if ((Get-BusyProcesses).Count -eq 0 -and -not (Test-Path -LiteralPath $Lock)) {
        try { New-Item -ItemType Directory -Path $Lock -ErrorAction Stop | Out-Null; $Acquired = $true } catch {}
    }
    if (-not $Acquired) { Start-Sleep -Seconds 5 }
}
[IO.File]::WriteAllText($OwnerPath, $Token)
$Child = $null
$McpReservation = $null
try {
    if ((Get-BusyProcesses).Count -gt 0) { throw 'Another editor/build started while acquiring the lock' }
    $env:CATRUN_COLLAB_RUN = $Out
    $Common = @("`"$Root\Catrun.uproject`"", '-unattended','-NoSplash','-NoSound','-nop4','-NoSaveConfig','-NoLiveCoding','-NoCrashDialog',
        "-abslog=`"$Out\ue.log`"", '-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.EditorLoadingSavingSettings]:bAutoSaveEnable=False')
    if ($Mode -notin @('Build','Progress')) {
        $McpReservation = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, 0)
        $McpReservation.Server.ExclusiveAddressUse = $true
        $McpReservation.Start()
        $McpPort = ([Net.IPEndPoint]$McpReservation.LocalEndpoint).Port
        $Common += "-ModelContextProtocolPort=$McpPort"
        @{ mode=$Mode; launcher_pid=$PID; model_context_protocol_port=$McpPort;
           reserved_address='127.0.0.1'; selected_utc=[DateTime]::UtcNow.ToString('o') } |
            ConvertTo-Json | Set-Content -LiteralPath (Join-Path $Out 'network.json') -Encoding UTF8
        Write-Output "COLLAB_MCP_PORT $McpPort"
    }
    $Exe = Join-Path $Engine 'Binaries\Win64\UnrealEditor-Cmd.exe'
    if ($Mode -eq 'Build') {
        $Exe = Join-Path $Engine 'Binaries\DotNET\UnrealBuildTool\UnrealBuildTool.exe'
        $Arguments = @('CatrunEditor','Win64','Development',"-Project=`"$Root\Catrun.uproject`"",'-WaitMutex','-NoUBA','-NoHotReloadFromIDE')
    } elseif ($Mode -eq 'Progress') {
        # The opt-in runner starts four isolated fresh editors. Keep one shared
        # lock around the whole sequence; its own marker and report checks apply.
        $Exe = (Get-Process -Id $PID).Path
        $ProgressRunner = Join-Path $Root 'Scripts\GameplayRepair\verify_stage_progress_process_20261125.ps1'
        $Arguments = @('-NoProfile','-File',"`"$ProgressRunner`"",'-Project',"`"$Root\Catrun.uproject`"")
    } elseif ($Mode -eq 'UITests') {
        # Actual Slate UI shaders need a real RHI; keep existing headless suites unchanged.
        $UIAssetDirectory = Join-Path $Root ('Content/' + (Split-Path $WipeMaterial -Parent).Substring('/Game/'.Length))
        $UIProtectedPaths = @(Get-ChildItem -LiteralPath $UIAssetDirectory -File | ForEach-Object { $_.FullName }) + @(
            (Join-Path $Root 'Content/Maps/MainMenu.umap'), (Join-Path $Root 'Content/Maps/Tutorial.umap'),
            (Join-Path $Root 'Content/Maps/Stage3.umap'), (Join-Path $Root 'Content/Maps/Cinematic/Cine_Field.umap'))
        $UIBefore = @{}
        if ($WipeWidget) { $UIProtectedPaths += Join-Path $Root ('Content/' + ($WipeWidget.Split('.')[0]).Substring('/Game/'.Length) + '.uasset') }
        foreach ($UIPath in $UIProtectedPaths) { $UIBefore[$UIPath] = (Get-FileHash -LiteralPath $UIPath -ErrorAction Stop).Hash }
        $UIBefore | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $Out 'protected_before.json') -Encoding UTF8
        $Exe = Join-Path $Engine 'Binaries\Win64\UnrealEditor.exe'
        $Arguments = $Common + @('/Engine/Maps/Entry','-RenderOffscreen','-d3d12','-windowed','-ResX=960','-ResY=540',
            '-SaveToUserDir',"-UserDir=`"$Out\User`"", "-ReportExportPath=`"$Out\Report`"",
            "-CatrunWipeQA=$WipeMaterial", "-CatrunWipeQAImage=$WipeImage", "-CatrunWipeQAOut=`"$Out\shots`"",
            "-ExecCmds=`"Automation RunTests $Filter`"",'-TestExit="Automation Test Queue Empty"')
        if ($WipeWidget) { $Arguments += "-CatrunWipeWidget=$WipeWidget" }
        if ($WipeMaskOut) {
            if (Test-Path -LiteralPath $WipeMaskOut) { throw 'Mask export directory was created before launch' }
            $Arguments += "-CatrunWipeMaskOut=`"$WipeMaskOut`""
        }
    } elseif ($Mode -eq 'Tests') {
        $Arguments = $Common + @('-nullrhi','-SaveToUserDir',"-UserDir=`"$Out\User`"", "-ReportExportPath=`"$Out\Report`"",
            "-ExecCmds=`"Automation RunTests $Filter`"",'-TestExit="Automation Test Queue Empty"')
    } else {
        if (-not $Script) { throw 'Script is required' }
        $PythonPath = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot $Script))
        if (-not $PythonPath.StartsWith($PSScriptRoot + '\', [StringComparison]::OrdinalIgnoreCase)) { throw 'Script must stay inside this run folder' }
        if (-not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) { throw "Missing script: $PythonPath" }
        $PythonPath = $PythonPath.Replace('\','/')
        if ($Mode -eq 'Author') {
            $Arguments = $Common + @('-run=pythonscript',"-script=`"$PythonPath`"",'-nullrhi','-dpcvars=Editor.AsyncStaticMeshCompilation=0,Editor.AsyncSkinnedAssetCompilation=0')
        } elseif ($Mode -eq 'PIE') {
            $Exe = Join-Path $Engine 'Binaries\Win64\UnrealEditor.exe'
            $env:CHAIN_FX_RUNTIME = '1'
            $Arguments = $Common + @($Map,'-RenderOffscreen','-d3d12','-windowed','-ResX=1280','-ResY=720',
                '-SaveToUserDir',"-UserDir=`"$Out\User`"",
                "-ExecCmds=`"t.IdleWhenNotForeground 0,DisableAllScreenMessages,py $PythonPath`"",
                '-ini:Engine:[/Script/PythonScriptPlugin.PythonScriptPluginSettings]:bRemoteExecution=False')
        } else {
            $Exe = Join-Path $Engine 'Binaries\Win64\UnrealEditor.exe'
            $Arguments = $Common + @($Map,'-game','-RenderOffscreen','-d3d12','-windowed','-ResX=1280','-ResY=720','-ForceEnablePython',
                '-UseFixedTimeStep','-FPS=30','-SaveToUserDir',"-UserDir=`"$Out\User`"",
                "-ExecCmds=`"t.IdleWhenNotForeground 0,DisableAllScreenMessages,py $PythonPath`"",
                '-ini:Engine:[/Script/PythonScriptPlugin.PythonScriptPluginSettings]:bRemoteExecution=False')
        }
    }
    if ($McpReservation) { $McpReservation.Stop() }
    $Child = Start-Process -FilePath $Exe -ArgumentList $Arguments -WorkingDirectory $Root -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $Out 'stdout.log') -RedirectStandardError (Join-Path $Out 'stderr.log')
    Write-Output "COLLAB_STARTED mode=$Mode pid=$($Child.Id) out=$Out"
    if (-not $Child.WaitForExit(30 * 60 * 1000)) {
        Stop-Process -Id $Child.Id -Force -ErrorAction SilentlyContinue
        throw 'Own child process exceeded 30 minutes; inspect logs before retrying'
    }
    $Child.Refresh()
    $Code = $Child.ExitCode
    Write-Output "COLLAB_EXIT mode=$Mode code=$Code"
    if ($Mode -eq 'UITests') {
        $UIAfter = @{}
        foreach ($UIPath in $UIProtectedPaths) { $UIAfter[$UIPath] = (Get-FileHash -LiteralPath $UIPath -ErrorAction Stop).Hash }
        $UIChanged = @($UIProtectedPaths | Where-Object { $UIBefore[$_] -cne $UIAfter[$_] })
        @{ unchanged=($UIChanged.Count -eq 0); changed=$UIChanged; after=$UIAfter } | ConvertTo-Json -Depth 4 |
            Set-Content -LiteralPath (Join-Path $Out 'preservation.json') -Encoding UTF8
        if ($UIChanged.Count) { throw 'UI test modified a protected map or authored asset' }
    }
    if ($Mode -in @('Tests','UITests')) {
        $Index = Join-Path $Out 'Report\index.json'
        if (-not (Test-Path -LiteralPath $Index)) { throw 'Automation report missing' }
        $Report = Get-Content -LiteralPath $Index -Raw -Encoding UTF8 | ConvertFrom-Json
        $InternalSkips = @($Report.tests | Where-Object {
            @($_.entries | Where-Object { $_.event.message -match '^Skipped:' }).Count -gt 0
        } | ForEach-Object { $_.fullTestPath })
        $ReportedPass = $Report.succeeded + $Report.succeededWithWarnings
        @{ reported_pass=$ReportedPass; executed_pass=($ReportedPass - $InternalSkips.Count);
           success=$Report.succeeded; warnings=$Report.succeededWithWarnings; failed=$Report.failed;
           engine_not_run=$Report.notRun; internal_skips=$InternalSkips; exit_code=$Code } |
            ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $Out 'automation_summary.json') -Encoding UTF8
        Write-Output "COLLAB_TESTS success=$($Report.succeeded) warnings=$($Report.succeededWithWarnings) failed=$($Report.failed) notRun=$($Report.notRun) internalSkipped=$($InternalSkips.Count)"
        foreach ($Test in $Report.tests) {
            if ($Test.state -eq 'Fail') { Write-Output "FAIL $($Test.fullTestPath)"; $Test.entries | Where-Object { $_.event.type -eq 'Error' } | ForEach-Object { Write-Output $_.event.message } }
        }
        if ($Report.failed -gt 0 -or $Report.notRun -gt 0 -or ($ReportedPass - $InternalSkips.Count) -eq 0) { throw 'Automation did not fully pass or execute any checks' }
        if ($Mode -eq 'UITests' -and ($InternalSkips.Count -gt 0 -or $ReportedPass -ne 2 -or $Report.succeededWithWarnings -gt 0)) { throw 'Both material and widget UI tests must execute without skips or warnings' }
    }
    if ($Code -ne 0) { throw "Child failed: $Code" }
} finally {
    if ($McpReservation) { $McpReservation.Stop() }
    # Remove only our exact owned lock, never somebody else's or any extra files.
    if ((Test-Path -LiteralPath $OwnerPath) -and ([IO.File]::ReadAllText($OwnerPath) -ceq $Token)) {
        if (($Child -and -not $Child.HasExited) -or (Get-BusyProcesses).Count -gt 0) { Write-Warning 'Child/editor/build still active; retaining lock' }
        else { Remove-Item -LiteralPath $OwnerPath -Force; Remove-Item -LiteralPath $Lock -Force }
    }
}
