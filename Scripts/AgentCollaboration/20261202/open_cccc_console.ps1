$ErrorActionPreference = 'Stop'
$env:CCCC_HOME = 'C:\Users\whghk\AppData\Local\CatrunAgentCoordinator\state'
$env:PATH = 'C:\Users\whghk\AppData\Local\CatrunAgentCoordinator\0.4.64;' + $env:PATH
Set-Location -LiteralPath 'C:\Users\whghk\Catrun'
$Host.UI.RawUI.WindowTitle = 'Catrun - Codex + Claude coordination'
Write-Host 'Catrun Codex + Claude / group g_ff81782e7768' -ForegroundColor Cyan
Write-Host 'Existing sessions are preserved. No new agent is launched by this console.'
Write-Host 'Live agent terminals: http://127.0.0.1:8848'
Write-Host 'Status: cccc actor list --group g_ff81782e7768'
Write-Host 'Messages: cccc tail --group g_ff81782e7768 -n 15'
Write-Host 'Live messages (Ctrl+C stops only this viewer): cccc tail --group g_ff81782e7768 -f'
Write-Host 'Instruction: cccc send "your task" --group g_ff81782e7768 --to claude_blender --mode request-reply'
Write-Host 'Use recipient codex_review for Unreal work.'
Write-Host ''
& cccc tail --group g_ff81782e7768 -n 4
