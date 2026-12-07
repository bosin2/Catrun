param([string]$Name='Game01',[switch]$CopyProgress,[switch]$Quick)
# Standalone (-game) speedrun walkthrough at 1920x1080 with forced Python. Saves go to the run's own user dir.
$root=(Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
$out=Join-Path $root "Saved\Speedrun\$Name"
New-Item -ItemType Directory -Force $out | Out-Null
if ($CopyProgress) {
  $saves=Join-Path $out 'User\Saved\SaveGames'; New-Item -ItemType Directory -Force $saves | Out-Null
  Copy-Item (Join-Path $root 'Saved\SaveGames\CatrunProgress.sav') $saves -ErrorAction SilentlyContinue
}
$env:CATRUN_SR_OUT=$out; $env:CATRUN_SR_GAME='1'; $env:CATRUN_SR_QUICK=$(if ($Quick) {'1'} else {''})
$a=@(('"{0}\Catrun.uproject"' -f $root),'/Game/Maps/MainMenu','-game','-ForceEnablePython',
 ('-ExecCmds="r.SetRes 1920x1080w,py {0}/Scripts/Speedrun/verify_speedrun.py"' -f $root.Replace('\','/')),
 '-RenderOffscreen','-d3d12','-unattended','-nop4','-NoSaveConfig','-NoCrashDialog','-nosplash','-NoLiveCoding','-SaveToUserDir',
 ('-UserDir="{0}\User"' -f $out),('-abslog="{0}\run.log"' -f $out),'-ResX=1920','-ResY=1080','-windowed')
$p=Start-Process -FilePath 'C:\Program Files\Epic Games\UE_5.8\Engine\Binaries\Win64\UnrealEditor.exe' -ArgumentList $a -WorkingDirectory $root -WindowStyle Hidden -PassThru
if (-not $p.WaitForExit(540000)) { $p.Kill(); "killed (timeout)" }
"exit $($p.ExitCode) $out"
