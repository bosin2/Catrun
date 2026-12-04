<#
Runs the Catrun automation suite under the shared editor lock (Saved\ClaudeParallel\editor.lock).
Judge by Report\index.json succeeded/failed counts, not the exit code.
#>
param([string]$Filter = 'Catrun', [string]$Name = 'PortalTests')
$ErrorActionPreference = 'Stop'
$Root = 'C:\Users\whghk\Catrun'
$Lock = Join-Path $Root 'Saved\ClaudeParallel\editor.lock'
function Busy { @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -match '^(UnrealEditor|UnrealEditor-Cmd|UnrealBuildTool|Build)$' }) }
$deadline = (Get-Date).AddMinutes(60); $have = $false
while (-not $have) {
    if ((Get-Date) -gt $deadline) { Write-Output 'TESTS_WAIT_TIMEOUT'; exit 3 }
    if ((Busy).Count -eq 0 -and -not (Test-Path $Lock)) { try { New-Item -ItemType Directory $Lock -ErrorAction Stop | Out-Null; $have = $true } catch { } }
    if (-not $have) { Start-Sleep -Seconds 20 }
}
Set-Content -Path (Join-Path $Lock 'owner.txt') -Value "portal-tests $Name $(Get-Date -Format s) pid $PID"
try {
    $Out = Join-Path $Root ("Saved\PortalCinematic\Tests\{0}_{1}" -f $Name, (Get-Date -Format 'yyyyMMdd_HHmmss'))
    New-Item -ItemType Directory -Force $Out | Out-Null
    $a = @("`"$Root\Catrun.uproject`"", '-unattended', '-nop4', '-nosplash', '-nosound', '-nullrhi', '-NoSaveConfig', '-NoCrashDialog',
        '-SaveToUserDir', "-UserDir=`"$Out\User`"", "-abslog=`"$Out\run.log`"", "-ReportExportPath=`"$Out\Report`"",
        "-ExecCmds=`"Automation RunTests $Filter`"", '-TestExit="Automation Test Queue Empty"')
    $p = Start-Process -FilePath 'C:\Program Files\Epic Games\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe' -ArgumentList $a -WorkingDirectory $Root -WindowStyle Hidden -PassThru
    if (-not $p.WaitForExit(50 * 60 * 1000)) { Stop-Process -Id $p.Id -Force; Write-Output 'TESTS_KILLED_TIMEOUT' }
    $idx = Join-Path $Out 'Report\index.json'
    if (Test-Path $idx) {
        $j = Get-Content $idx -Raw -Encoding UTF8 | ConvertFrom-Json
        Write-Output ("TESTS succeeded={0} succeededWithWarnings={1} failed={2} notRun={3} report={4}" -f $j.succeeded, $j.succeededWithWarnings, $j.failed, $j.notRun, $idx)
        foreach ($t in $j.tests) { if ($t.state -ne 'Success') { Write-Output ("  {0} {1}" -f $t.state, $t.fullTestPath) ; foreach ($e in $t.entries) { if ($e.event.type -eq 'Error') { Write-Output ("     " + $e.event.message.Substring(0, [Math]::Min(300, $e.event.message.Length))) } } } }
    } else { Write-Output "TESTS_NO_REPORT $Out" }
} finally {
    if (Test-Path $Lock) { Remove-Item -Recurse -Force $Lock }
}
