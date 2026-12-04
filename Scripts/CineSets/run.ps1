<#
Opening/ending set work (2026-12-02). One Unreal process at a time under the shared editor lock.
Blender uses its own lock and may run concurrently when its outputs are isolated.
  -Mode cmd  : NullRHI commandlet running -Script (probe/author). GeometryScripting enabled for mesh authoring.
  -Mode film : real -game d3d12 offscreen run of -Map with -Script (screenshots). Saves no package.
Output: Saved\CineSets20261202\<Label>\ (log, json, shots)
#>
param([ValidateSet('cmd','film')][string]$Mode = 'cmd',
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_./\\-]+\.py$')][string]$Script,
    [ValidatePattern('^[A-Za-z0-9_-]+$')][string]$Label = 'run',
    [string]$Map = '/Game/Maps/Cinematic/Cine_Field', [switch]$BackupStage3,
    [switch]$EnableUMGToolSet)
$ErrorActionPreference = 'Stop'
if ($EnableUMGToolSet -and $Mode -ne 'cmd') { throw 'UMG authoring tools are only enabled for commandlet runs' }
$Root = 'C:\Users\whghk\Catrun'
$Lock = [IO.Path]::GetFullPath((Join-Path $Root 'Saved\ClaudeParallel\editor.lock'))
if ($Lock -cne 'C:\Users\whghk\Catrun\Saved\ClaudeParallel\editor.lock') { throw 'Unexpected shared lock path' }
$OwnerPath = Join-Path $Lock 'owner.txt'
$Token = "cine-sets $Mode $Label pid=$PID id=$([guid]::NewGuid())"
$ScriptRoot = [IO.Path]::GetFullPath((Join-Path $Root 'Scripts\CineSets'))
if ([IO.Path]::IsPathRooted($Script)) { throw 'Script must be relative to Scripts/CineSets' }
$PythonPath = [IO.Path]::GetFullPath((Join-Path $ScriptRoot $Script))
if (-not $PythonPath.StartsWith($ScriptRoot + '\', [StringComparison]::OrdinalIgnoreCase) -or [IO.Path]::GetExtension($PythonPath) -ine '.py') {
    throw 'Script must be a Python file inside Scripts/CineSets'
}
if (-not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) { throw "Missing script: $PythonPath" }
# A lexical child path must not escape through a file/directory link.
$Entry = Get-Item -LiteralPath $PythonPath
while ($Entry.FullName -ine $ScriptRoot) {
    if ($Entry.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Linked script path is not allowed: $($Entry.FullName)" }
    $Entry = Get-Item -LiteralPath (Split-Path -Parent $Entry.FullName)
}
$Eng = 'C:\Program Files\Epic Games\UE_5.8\Engine\Binaries\Win64'
$Run = Join-Path $Root "Saved\CineSets20261202\$Label"
if (Test-Path -LiteralPath $Run) { throw "Run already exists: $Run" }
New-Item -ItemType Directory -Path $Run | Out-Null
$PreviousRun = $env:CINESET_RUN
$p = $null
$ChildExitCode = $null
function Busy {
    try {
        @(Get-CimInstance Win32_Process -ErrorAction Stop | Where-Object {
            $_.Name -in @('UnrealEditor.exe','UnrealEditor-Cmd.exe','UnrealBuildTool.exe','Build.exe') -or
            ($_.Name -eq 'dotnet.exe' -and $_.CommandLine -match 'UnrealBuildTool')
        })
    } catch { @('unknown') }
}
$deadline = (Get-Date).AddMinutes(90); $have = $false
while (-not $have) {
    if ((Get-Date) -gt $deadline) { 'CINESET_WAIT_TIMEOUT'; exit 3 }
    if ((Busy).Count -eq 0 -and -not (Test-Path -LiteralPath $Lock)) { try { New-Item -ItemType Directory -Path $Lock -ErrorAction Stop | Out-Null; $have = $true } catch { } }
    if (-not $have) { Start-Sleep -Seconds 15 }
}
try {
    [IO.File]::WriteAllText($OwnerPath, $Token)
    if ((Busy).Count -ne 0) { throw 'Another editor/build started while acquiring the lock' }
    "CINESET_LOCK_TAKEN $(Get-Date -Format s)"
    $env:CINESET_RUN = $Run
    if ($BackupStage3) {
        $bk = Join-Path $Root "Saved\Backups\CineSets_$(Get-Date -Format 'yyyyMMdd_HHmmss_fff')_$([guid]::NewGuid().ToString('N').Substring(0,8))"
        New-Item -ItemType Directory -Path $bk | Out-Null
        $MapSource = Join-Path $Root 'Content\Maps\Stage3.umap'
        $MapBackup = Join-Path $bk 'Stage3.umap'
        $BeforeHash = (Get-FileHash -LiteralPath $MapSource).Hash
        Copy-Item -LiteralPath $MapSource -Destination $MapBackup -ErrorAction Stop
        $BackupHash = (Get-FileHash -LiteralPath $MapBackup).Hash
        if ($BackupHash -cne $BeforeHash -or (Get-FileHash -LiteralPath $MapSource).Hash -cne $BeforeHash) {
            throw "Stage3 backup hash mismatch or source changed during backup: $bk"
        }
        @{ source=$MapSource; backup=$MapBackup; sha256=$BeforeHash } | ConvertTo-Json |
            Set-Content -LiteralPath (Join-Path $Run 'backup.json') -Encoding UTF8
        "CINESET_BACKUP $bk $BackupHash"
    }
    $py = $PythonPath.Replace('\', '/')
    $log = "$Run\ue.log"
    $ProcessPlugins = if ($EnableUMGToolSet) { 'GeometryScripting,UMGToolSet' } else { 'GeometryScripting' }
    $common = @('-unattended', '-NoSplash', '-NoSound', '-nop4', '-NoSaveConfig', '-Multiprocess', '-NoLiveCoding', '-NoCrashDialog',
        "-abslog=`"$log`"", "-EnablePlugins=$ProcessPlugins",
        '-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.EditorLoadingSavingSettings]:bAutoSaveEnable=False',
        '-ini:Engine:[DevOptions.Shaders]:NumUnusedShaderCompilingThreads=12')
    if ($Mode -eq 'cmd') {
        $a = @("`"$Root\Catrun.uproject`"", '-run=pythonscript', "-script=`"$py`"", '-nullrhi',
            '-dpcvars=Editor.AsyncStaticMeshCompilation=0,Editor.AsyncSkinnedAssetCompilation=0') + $common
        $exe = Join-Path $Eng 'UnrealEditor-Cmd.exe'
    } else {
        $a = @("`"$Root\Catrun.uproject`"", $Map, '-game', '-RenderOffscreen', '-d3d12', '-windowed', '-ResX=1920', '-ResY=1080', '-ForceEnablePython',
            '-UseFixedTimeStep', '-FPS=30', '-SaveToUserDir', "-UserDir=`"$Run\User`"",
            "-ExecCmds=`"t.IdleWhenNotForeground 0,DisableAllScreenMessages,py $py`"",
            '-ini:Engine:[/Script/PythonScriptPlugin.PythonScriptPluginSettings]:bRemoteExecution=False') + $common
        $exe = Join-Path $Eng 'UnrealEditor.exe'
    }
    $p = Start-Process $exe -ArgumentList $a -WorkingDirectory $Root -WindowStyle Hidden -PassThru
    "CINESET_STARTED pid $($p.Id) log $log"
    if (-not $p.WaitForExit(2700000)) { throw 'CINESET_TIMEOUT: own editor exceeded 45 minutes' }
    $p.Refresh()
    $ChildExitCode = $p.ExitCode
    "CINESET_EXIT $ChildExitCode"
    Select-String -LiteralPath $log -Pattern 'CINESET_|Traceback|Error: |Fatal error' -ErrorAction SilentlyContinue | Select-Object -Last 40 | ForEach-Object { $_.Line.Substring(0, [math]::Min(400, $_.Line.Length)) }
} finally {
    $env:CINESET_RUN = $PreviousRun
    $ChildExited = $true
    if ($p) {
        $ChildExited = $false
        try {
            $p.Refresh()
            if (-not $p.HasExited) {
                Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
                [void]$p.WaitForExit(10000)
                $p.Refresh()
            }
            $ChildExited = $p.HasExited
        } catch { Write-Warning "Could not confirm own child exit: $_" }
    }
    if ((Test-Path -LiteralPath $OwnerPath) -and ([IO.File]::ReadAllText($OwnerPath) -ceq $Token)) {
        if (-not $ChildExited) { Write-Warning 'Own child still active or exit unconfirmed; retaining lock' }
        else {
            Remove-Item -LiteralPath $OwnerPath -Force
            Remove-Item -LiteralPath $Lock -Force
            "CINESET_LOCK_RELEASED $(Get-Date -Format s)"
        }
    }
}
# Reports and images still need inspection by the caller; propagate native failures.
if ($null -ne $ChildExitCode -and $ChildExitCode -ne 0) { exit $ChildExitCode }
