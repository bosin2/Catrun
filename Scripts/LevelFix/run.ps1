param([string]$Name='Run01',[string]$Map='/Game/Maps/Stage2',[int]$Dither=1)
$root=(Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
$out=Join-Path $root "Saved\LevelFix\$Name"
New-Item -ItemType Directory -Force $out | Out-Null
$env:CATRUN_LF_OUT=$out; $env:CATRUN_LF_MAP=$Map
$a=@(('"{0}\Catrun.uproject"' -f $root),
 ('-ExecCmds="Slate.bAllowThrottling 0,t.IdleWhenNotForeground 0,py {0}/Scripts/LevelFix/verify_runtime.py"' -f $root.Replace('\','/')),
 '-RenderOffscreen','-d3d12','-unattended','-nop4','-NoSaveConfig','-NoCrashDialog','-nosplash','-SaveToUserDir',
 ('-UserDir="{0}\User"' -f $out),('-abslog="{0}\run.log"' -f $out),'-ResX=1920','-ResY=1080','-windowed',
 ('-dpcvars=catrun.LevelFix.WallDither={0}{1}' -f $Dither,$env:CATRUN_LF_CVARS),
 '-ini:EditorSettings:[/Script/UnrealEd.EditorPerformanceSettings]:bThrottleCPUWhenNotForeground=False',
 '-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.LevelEditorPlaySettings]:NewWindowWidth=1920',
 '-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.LevelEditorPlaySettings]:NewWindowHeight=1080')
$p=Start-Process -FilePath 'C:\Program Files\Epic Games\UE_5.8\Engine\Binaries\Win64\UnrealEditor.exe' -ArgumentList $a -WorkingDirectory $root -WindowStyle Hidden -PassThru -Wait
"exit $($p.ExitCode) $out"
