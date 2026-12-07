param([string]$Name='perf',[string]$Map='/Game/Maps/Stage2',[string]$CVars='')
# Standalone -game run at 1920x1080 (offscreen, vsync off) with a 900-frame CSV capture; quits when done.
$root=(Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
$out=Join-Path $root "Saved\LevelFix\$Name"; New-Item -ItemType Directory -Force $out | Out-Null
$a=@(('"{0}\Catrun.uproject"' -f $root),$Map,'-game','-RenderOffscreen','-d3d12','-ResX=1920','-ResY=1080','-windowed','-unattended','-nosplash','-NoSound',
 ('-dpcvars=r.VSync=0,t.MaxFPS=0,r.ScreenPercentage=100{0}' -f $CVars),'-ExecCmds="CsvProfile Frames=900"','-csvExitOnCompletion',
 ('-abslog="{0}\run.log"' -f $out),('-csvOutputFolder="{0}"' -f $out),'-SaveToUserDir',('-UserDir="{0}\User"' -f $out))
$p=Start-Process -FilePath 'C:\Program Files\Epic Games\UE_5.8\Engine\Binaries\Win64\UnrealEditor.exe' -ArgumentList $a -WorkingDirectory $root -WindowStyle Hidden -PassThru
if(-not $p.WaitForExit(420000)){ Stop-Process -Id $p.Id -Force; "timeout $out" } else { "exit $($p.ExitCode) $out" }
