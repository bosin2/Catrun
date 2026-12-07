param([string]$Name='Run01',[switch]$CopyProgress)
# Offscreen PIE speedrun walkthrough. Saves go to the run's own user dir; the real saves are only read (copied) on request.
$root=(Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
$out=Join-Path $root "Saved\Speedrun\$Name"
New-Item -ItemType Directory -Force $out | Out-Null
if ($CopyProgress) {
  $saves=Join-Path $out 'User\Saved\SaveGames'; New-Item -ItemType Directory -Force $saves | Out-Null
  Copy-Item (Join-Path $root 'Saved\SaveGames\CatrunProgress.sav') $saves -ErrorAction SilentlyContinue
}
$env:CATRUN_SR_OUT=$out
$a=@(('"{0}\Catrun.uproject"' -f $root),
 ('-ExecCmds="Slate.bAllowThrottling 0,t.IdleWhenNotForeground 0,py {0}/Scripts/Speedrun/verify_speedrun.py"' -f $root.Replace('\','/')),
 '-RenderOffscreen','-d3d12','-unattended','-nop4','-NoSaveConfig','-NoCrashDialog','-nosplash','-SaveToUserDir',
 ('-UserDir="{0}\User"' -f $out),('-abslog="{0}\run.log"' -f $out),'-ResX=1920','-ResY=1080','-windowed',
 '-ini:EditorSettings:[/Script/UnrealEd.EditorPerformanceSettings]:bThrottleCPUWhenNotForeground=False',
 '-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.LevelEditorPlaySettings]:NewWindowWidth=1920',
 '-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.LevelEditorPlaySettings]:NewWindowHeight=1080',
 '-ini:EditorPerProjectUserSettings:[/Script/UnrealEd.LevelEditorPlaySettings]:LastExecutedPlayModeType=PlayMode_InEditorFloating')
$p=Start-Process -FilePath 'C:\Program Files\Epic Games\UE_5.8\Engine\Binaries\Win64\UnrealEditor.exe' -ArgumentList $a -WorkingDirectory $root -WindowStyle Hidden -PassThru -Wait
"exit $($p.ExitCode) $out"
