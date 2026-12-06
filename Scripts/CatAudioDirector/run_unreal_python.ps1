# Runs an Unreal Python script headless (editor must be closed). Usage: run_unreal_python.ps1 <script.py> <stdout.txt>
param([string]$Script, [string]$Out)
$exe = "C:\Program Files\Epic Games\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe"
$args = "`"C:\Users\PC\Desktop\Catrun\Catrun.uproject`" -run=pythonscript -script=`"$Script`" -unattended -nopause -nosplash -NullRHI -stdout -FullStdOutLogOutput"
$p = Start-Process -FilePath $exe -ArgumentList $args -RedirectStandardOutput $Out -NoNewWindow -Wait -PassThru
"exit $($p.ExitCode)"
