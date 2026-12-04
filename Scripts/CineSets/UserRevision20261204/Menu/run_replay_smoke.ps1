<#
Opt-in concurrent Unreal jobs. Films are read-only; cmd jobs may save only NEW
packages below the declared FreshPackageRoot. Scripts remain responsible for
that contract: this launcher is process isolation, not a Python sandbox.
Existing map/package edits and native builds must use the serial runner.
Do not start a native build while any owner.json reports a live UE process.

  pwsh -File Scripts/CineSets/run_parallel.ps1 -Mode film -Script path.py -Label unique -Map /Game/Maps/Stage3
  pwsh -File Scripts/CineSets/run_parallel.ps1 -Mode cmd -Script path.py -Label unique -FreshPackageRoot /Game/Cinematics/MyJob/Run_unique
#>
[CmdletBinding()]
param(
    [ValidateSet('cmd','film')][string]$Mode = 'cmd',
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_./\\-]+\.py$')][string]$Script,
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Label,
    [ValidatePattern('^/Game/[A-Za-z0-9_/]+$')][string]$Map = '/Game/Maps/Cinematic/Cine_Field',
    [string]$FreshPackageRoot = '',
    [switch]$EnableUMGToolSet,
    [switch]$EnableAudio,
    [ValidateRange(1,90)][int]$TimeoutMinutes = 45,
    [switch]$PlanOnly,
    [Parameter(Mandatory=$true)][string]$SeenRuntimeReceipt
)
$ErrorActionPreference = 'Stop'
$Root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../../../..'))
$ScriptRoot = [IO.Path]::GetFullPath((Join-Path $Root 'Scripts/CineSets'))
if ([IO.Path]::IsPathRooted($Script)) { throw 'Script must be relative to Scripts/CineSets' }
$PythonPath = [IO.Path]::GetFullPath((Join-Path $ScriptRoot $Script))
if (-not $PythonPath.StartsWith($ScriptRoot + '\', [StringComparison]::OrdinalIgnoreCase) -or
    -not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) { throw 'Script must exist inside Scripts/CineSets' }
$Entry = Get-Item -LiteralPath $PythonPath
while ($Entry.FullName -ine $ScriptRoot) {
    if ($Entry.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Linked script path is not allowed: $($Entry.FullName)" }
    $Entry = Get-Item -LiteralPath (Split-Path -Parent $Entry.FullName)
}
if ($EnableUMGToolSet -and $Mode -ne 'cmd') { throw 'UMG tools are only for cmd mode' }
if ($EnableAudio -and $Mode -ne 'film') { throw 'Audio playback is only for film mode' }
if ($Mode -eq 'cmd') {
    if ($FreshPackageRoot -cnotmatch '^/Game/[A-Za-z0-9_/]+$' -or
        -not $FreshPackageRoot.EndsWith('/Run_' + $Label, [StringComparison]::Ordinal)) {
        throw 'cmd requires a fresh /Game/.../Run_<Label> package root matching its unique label'
    }
    $PackageDisk = Join-Path $Root ('Content/' + $FreshPackageRoot.Substring(6))
    if (Test-Path -LiteralPath $PackageDisk) { throw "Package destination already exists: $PackageDisk" }
} elseif ($FreshPackageRoot) { throw 'film mode must not declare a package write destination' }
$Run = Join-Path $Root "Saved/CineSets20261202/$Label"
if (Test-Path -LiteralPath $Run) { throw "Run already exists: $Run" }
$Eng = 'C:\Program Files\Epic Games\UE_5.8\Engine\Binaries\Win64'
$Exe = Join-Path $Eng $(if ($Mode -eq 'cmd') { 'UnrealEditor-Cmd.exe' } else { 'UnrealEditor.exe' })
if (-not (Test-Path -LiteralPath $Exe -PathType Leaf)) { throw "Missing Unreal: $Exe" }
$py = $PythonPath.Replace('\','/')
$Log = Join-Path $Run 'ue.log'
$Plugins = if ($EnableUMGToolSet) { 'GeometryScripting,UMGToolSet' } else { 'GeometryScripting' }
# Keep an OS-selected loopback port reserved while assembling this launch. The
# reservation is released immediately before Unreal takes ownership of it.
$McpReservation = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, 0)
$McpReservation.Server.ExclusiveAddressUse = $true
$McpReservation.Start()
$McpPort = ([Net.IPEndPoint]$McpReservation.LocalEndpoint).Port
$Common = @('-unattended','-NoSplash','-nop4','-NoSaveConfig','-Multiprocess','-NoLiveCoding','-NoCrashDialog',
    '-SaveToUserDir', "-UserDir=`"$Run\User`"", "-abslog=`"$Log`"", "-EnablePlugins=$Plugins",
    "-ModelContextProtocolPort=$McpPort",
    '-ini:Engine:[/Script/PythonScriptPlugin.PythonScriptPluginSettings]:bRemoteExecution=False',
    '-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.EditorLoadingSavingSettings]:bAutoSaveEnable=False',
    '-ini:Engine:[DevOptions.Shaders]:NumUnusedShaderCompilingThreads=12')
if (-not $EnableAudio) { $Common += '-NoSound' }
else { $Common += '-ini:Engine:[Audio]:UnfocusedVolumeMultiplier=1.0' }
if ($Mode -eq 'cmd') {
    $Arguments = @("`"$Root\Catrun.uproject`"",'-run=pythonscript',"-script=`"$py`"",'-nullrhi',
        '-dpcvars=Editor.AsyncStaticMeshCompilation=0,Editor.AsyncSkinnedAssetCompilation=0') + $Common
} else {
    # Audio captures use the real audio clock. DeterministicAudio explicitly
    # selects the non-realtime renderer in this Engine, so it is not used here.
    $Timing = if ($EnableAudio) { @('-AudioMixer') } else { @('-UseFixedTimeStep','-FPS=30') }
    $Console = if ($EnableAudio) { 't.MaxFPS 30,t.IdleWhenNotForeground 0,au.NeverDisableSubmixes 1,DisableAllScreenMessages' } else { 't.IdleWhenNotForeground 0,DisableAllScreenMessages' }
    $Arguments = @("`"$Root\Catrun.uproject`"",$Map,'-game','-RenderOffscreen','-d3d12','-windowed',
        '-ResX=1920','-ResY=1080','-ForceEnablePython',
        "-ExecCmds=`"$Console,py $py`"") + $Timing + $Common
}
if ($PlanOnly) {
    @{ mode=$Mode; executable=$Exe; arguments=$Arguments; run=$Run; package_write_scope=$FreshPackageRoot;
       model_context_protocol_port=$McpPort; audio_enabled=[bool]$EnableAudio; clock_mode=$(if ($EnableAudio) {'realtime_maxfps30'} else {'fixed30_film_or_cmd'}); window_style='Hidden'; shared_editor_lock=$false; read_only=($Mode -eq 'film') } | ConvertTo-Json -Depth 4
    $McpReservation.Stop()
    exit 0
}
function Assert-NoBuild {
    $Editors = @(Get-CimInstance Win32_Process -ErrorAction Stop | Where-Object { $_.Name -in @('UnrealEditor.exe','UnrealEditor-Cmd.exe') })
    if ($Editors.Count -ge 2) { throw 'Two Unreal processes already active; wait for assigned slot' }
    # LiveCodingConsole persists while an editor is open, even when idle. Its
    # mere presence is not a build; reject the actual build/compiler/linker jobs.
    $Builds = @(Get-CimInstance Win32_Process -ErrorAction Stop | Where-Object {
        $_.Name -in @('UnrealBuildTool.exe','Build.exe','cl.exe','link.exe','clang-cl.exe','lld-link.exe') -or
        ($_.Name -eq 'dotnet.exe' -and $_.CommandLine -match 'UnrealBuildTool') -or
        ($_.Name -eq 'cmd.exe' -and $_.CommandLine -match '[/\\]Build\.bat')
    })
    if ($Builds.Count) { throw 'A native build/compiler/linker process is active. Coordinate its completion before launching parallel Unreal.' }
}
Assert-NoBuild
New-Item -ItemType Directory -Path $Run -ErrorAction Stop | Out-Null
$OwnerPath = Join-Path $Run 'owner.json'
$Claim = [IO.File]::Open($OwnerPath, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::Read)
$Claim.Dispose()
$Owner = [ordered]@{ token=[guid]::NewGuid().ToString('N'); launcher_pid=$PID; unreal_pid=$null;
    started_utc=[DateTime]::UtcNow.ToString('o'); ended_utc=$null; state='launching'; mode=$Mode;
    script=$PythonPath; package_write_scope=$FreshPackageRoot; map=$Map; native_exit_code=$null;
    user_dir=(Join-Path $Run 'User'); log=$Log; process_start_utc=$null; error=$null;
    model_context_protocol_port=$McpPort; audio_enabled=[bool]$EnableAudio;
    clock_mode=$(if ($EnableAudio) {'realtime_maxfps30'} else {'fixed30_film_or_cmd'}) }
function Write-Owner { $Owner | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $OwnerPath -Encoding utf8 }
Write-Owner
$PreviousRun = $env:CINESET_RUN
$PreviousScope = $env:CINESET_FRESH_PACKAGE_ROOT
$Process = $null
$ChildExitCode = $null
try {
    Assert-NoBuild
    $env:CINESET_RUN = $Run
    $env:CINESET_FRESH_PACKAGE_ROOT = $FreshPackageRoot
    $Seen = Get-Content -LiteralPath $SeenRuntimeReceipt -Raw | ConvertFrom-Json
    if (-not $Seen.checks.natural_seen_persisted -or -not $Seen.checks.media_progress_to_end -or -not $Seen.protected_unchanged) { throw 'Need genuine completed natural opening save evidence' }
    $SourceSave = Join-Path (Split-Path -Parent $SeenRuntimeReceipt) 'User/Saved/SaveGames/CatrunProgress.sav'
    $DestDir = Join-Path $Run 'User/Saved/SaveGames'
    New-Item -ItemType Directory -Path $DestDir -Force | Out-Null
    $DestSave = Join-Path $DestDir 'CatrunProgress.sav'
    if (Test-Path -LiteralPath $DestSave) { throw 'Fresh destination save must be absent' }
    Copy-Item -LiteralPath $SourceSave -Destination $DestSave
    $SourceSHA = (Get-FileHash -LiteralPath $SourceSave -Algorithm SHA256).Hash.ToLowerInvariant()
    $DestSHA = (Get-FileHash -LiteralPath $DestSave -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($SourceSHA -cne $DestSHA) { throw 'Isolated genuine seen save copy mismatch' }
    @{source_runtime=$SeenRuntimeReceipt; source_save=$SourceSave; destination_save=$DestSave; sha256=$SourceSHA; source_runtime_overall_ok=$Seen.ok; source_natural_completed=$true; scope='Copy of actual completed isolated profile, no shared/user save or synthetic flags'} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $Run 'profile_seed.json') -Encoding utf8
    $McpReservation.Stop()
    $Process = Start-Process -FilePath $Exe -ArgumentList $Arguments -WorkingDirectory $Root -WindowStyle Hidden -PassThru
    $Owner.unreal_pid = $Process.Id
    $Owner.process_start_utc = $Process.StartTime.ToUniversalTime().ToString('o')
    $Owner.state = 'running'
    Write-Owner
    "CINESET_PARALLEL_STARTED pid $($Process.Id) mcp_port $McpPort owner $OwnerPath log $Log"
    if (-not $Process.WaitForExit($TimeoutMinutes * 60000)) { throw 'Own Unreal process exceeded its configured timeout' }
    $Process.Refresh()
    $ChildExitCode = $Process.ExitCode
    $Owner.native_exit_code = $ChildExitCode
    $Owner.state = 'exited'
    "CINESET_PARALLEL_EXIT $ChildExitCode"
    Select-String -LiteralPath $Log -Pattern 'CINESET_|Traceback|Error: |Fatal error' -ErrorAction SilentlyContinue |
        Select-Object -Last 20 | ForEach-Object { $_.Line.Substring(0,[math]::Min(400,$_.Line.Length)) }
} catch {
    $Owner.error = $_.Exception.Message
    $Owner.state = 'launcher_failed'
    throw
} finally {
    $McpReservation.Stop()
    $env:CINESET_RUN = $PreviousRun
    $env:CINESET_FRESH_PACKAGE_ROOT = $PreviousScope
    if ($Process) {
        try {
            $Process.Refresh()
            if (-not $Process.HasExited) {
                # This retained Process object is our child; never enumerate or stop peers.
                $Process.Kill()
                [void]$Process.WaitForExit(10000)
                $Process.Refresh()
                $Owner.state = if ($Process.HasExited) { 'own_child_terminated' } else { 'own_child_exit_unconfirmed' }
            }
        } catch { $Owner.state='own_child_exit_unconfirmed'; $Owner.error=[string]$_ }
    }
    $Owner.ended_utc = [DateTime]::UtcNow.ToString('o')
    Write-Owner
}
# Native success is not semantic/visual success: callers must inspect their receipt.
if ($null -ne $ChildExitCode -and $ChildExitCode -ne 0) { exit $ChildExitCode }
