[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Label,
    [ValidateRange(1,10)][int]$TimeoutMinutes=5,
    [switch]$PlanOnly
)
$ErrorActionPreference='Stop'
$Root=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../../../..'))
$Run=Join-Path $Root "Saved/CineSets20261202/$Label"
$Script=Join-Path $PSScriptRoot 'chapter_thumbnails.py'
$Exe='C:/Program Files/Epic Games/UE_5.8/Engine/Binaries/Win64/UnrealEditor-Cmd.exe'
if (-not (Test-Path -LiteralPath (Join-Path $Root 'Catrun.uproject'))) { throw 'Unexpected project root' }
if (Test-Path -LiteralPath $Run) { throw 'Fresh capture label required' }
$Builds=@(Get-CimInstance Win32_Process | Where-Object {
    $_.Name -in @('UnrealBuildTool.exe','Build.exe','cl.exe','link.exe','clang-cl.exe','lld-link.exe') -or
    ($_.Name -eq 'dotnet.exe' -and $_.CommandLine -match 'UnrealBuildTool') -or
    ($_.Name -eq 'cmd.exe' -and $_.CommandLine -match '[/\\]Build\.bat')
})
if ($Builds.Count -and -not $PlanOnly) { throw 'Coordinated native build is still active' }
$Reservation=[Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback,0)
$Reservation.Start()
$Port=([Net.IPEndPoint]$Reservation.LocalEndpoint).Port
$Log=Join-Path $Run 'ue.log'
$Arguments=@("`"$Root/Catrun.uproject`"",'-run=pythonscript',"-script=`"$Script`"",
    '-AllowCommandletRendering','-RenderOffscreen','-d3d12','-onethread','-NoAsyncLoadingThread','-unattended','-NoSplash','-nop4',
    '-NoSound','-NoSaveConfig','-Multiprocess','-NoLiveCoding','-NoCrashDialog',
    '-SaveToUserDir',"-UserDir=`"$Run/User`"","-abslog=`"$Log`"",'-EnablePlugins=GeometryScripting',
    "-ModelContextProtocolPort=$Port",'-ini:Engine:[/Script/PythonScriptPlugin.PythonScriptPluginSettings]:bRemoteExecution=False',
    '-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.EditorLoadingSavingSettings]:bAutoSaveEnable=False',
    '-ini:Engine:[DevOptions.Shaders]:NumUnusedShaderCompilingThreads=12',
    '-dpcvars=Editor.AsyncStaticMeshCompilation=0,Editor.AsyncSkinnedAssetCompilation=0,p.EnableDeferredPhysicsCreation=0,p.Chaos.EnableAsyncInitBody=0')
if ($PlanOnly) {
    @{executable=$Exe;arguments=$Arguments;run=$Run;package_write_scope=@();window_style='Hidden';timeout_minutes=$TimeoutMinutes} | ConvertTo-Json -Depth 4
    $Reservation.Stop()
    exit 0
}
New-Item -ItemType Directory -Path $Run -ErrorAction Stop | Out-Null
$OwnerPath=Join-Path $Run 'owner.json'
$Owner=[ordered]@{token=[guid]::NewGuid().ToString('N');launcher_pid=$PID;unreal_pid=$null;
    started_utc=[DateTime]::UtcNow.ToString('o');ended_utc=$null;state='launching';native_exit_code=$null;
    script=$Script;log=$Log;package_write_scope=@();read_only=$true;window_style='Hidden';error=$null}
function Write-Owner { $Owner | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $OwnerPath -Encoding utf8 }
Write-Owner
$PreviousRun=$env:CINESET_RUN
$PreviousMode=$env:CATRUN_THUMBNAIL_MODE
$Process=$null
$ExitCode=$null
try {
    $env:CINESET_RUN=$Run
    $env:CATRUN_THUMBNAIL_MODE='capture'
    $Reservation.Stop()
    $Process=Start-Process -FilePath $Exe -ArgumentList $Arguments -WorkingDirectory $Root -WindowStyle Hidden -PassThru
    $Owner.unreal_pid=$Process.Id
    $Owner.state='running'
    Write-Owner
    "THUMBNAIL_CAPTURE_STARTED pid $($Process.Id) owner $OwnerPath"
    if (-not $Process.WaitForExit($TimeoutMinutes*60000)) { throw 'Own capture exceeded bounded timeout' }
    $Process.Refresh()
    $ExitCode=$Process.ExitCode
    $Owner.native_exit_code=$ExitCode
    $Owner.state='exited'
    "THUMBNAIL_CAPTURE_EXIT $ExitCode"
} catch {
    $Owner.error=$_.Exception.Message
    $Owner.state='failed'
    throw
} finally {
    $Reservation.Stop()
    $env:CINESET_RUN=$PreviousRun
    $env:CATRUN_THUMBNAIL_MODE=$PreviousMode
    if ($Process -and -not $Process.HasExited) {
        $Process.Kill()
        [void]$Process.WaitForExit(10000)
        $Owner.state='own_child_terminated'
    }
    $Owner.ended_utc=[DateTime]::UtcNow.ToString('o')
    Write-Owner
}
if ($ExitCode -ne 0) { exit $ExitCode }
$Receipt=Get-Content -LiteralPath (Join-Path $Run 'capture.json') -Raw | ConvertFrom-Json
if (-not $Receipt.ok -or -not $Receipt.protected_unchanged) { throw 'Capture receipt failed; native exit alone is insufficient' }
