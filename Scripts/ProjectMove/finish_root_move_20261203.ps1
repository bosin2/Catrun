# Catrun 프로젝트 루트 이동 마무리 (2026-12-03)
# Claude 앱, Codex 앱/CLI, 탐색기의 Catrun 창을 모두 닫은 뒤 앱 밖의 별도 PowerShell 창에서 실행
# (Claude 앱 안 터미널 탭에서 실행하면 앱이 폴더를 잡고 있어 실패함):
#   powershell -ExecutionPolicy Bypass -File D:\Catrun\Scripts\ProjectMove\finish_root_move_20261203.ps1
$ErrorActionPreference = 'Stop'
$old  = 'C:\Users\whghk\Catrun'
$keep = 'C:\Users\whghk\Catrun_oldroot_20261203'
$dst  = 'D:\Catrun'
Set-Location 'D:\'

$item = Get-Item $old -Force
if ($item.LinkType -eq 'Junction') { "이미 junction입니다 -> $($item.Target)"; exit 0 }
if (-not (Test-Path "$dst\Catrun.uproject")) { throw "$dst 에 Catrun.uproject가 없습니다. 중단." }

# 1) 옛 C 폴더를 보관용 이름으로 변경 (잠겨 있으면 여기서 중단)
if (Test-Path $keep) { throw "$keep 이 이미 있습니다. 중단." }
try { [System.IO.Directory]::Move($old, $keep) } catch {
    throw "이름 변경 실패: 아직 다른 프로그램이 $old 를 쓰고 있습니다. Claude 앱·Codex 앱/CLI·탐색기 창을 모두 닫고, 별도 PowerShell 창(Win+R → powershell)에서 다시 실행하세요. ($($_.Exception.Message))"
}
if ((Test-Path $old) -or -not (Test-Path $keep)) { throw "이름 변경이 확인되지 않습니다. 중단." }
# 2) 옛 경로에 D로 가는 junction 생성 (하드코딩된 스크립트 호환)
New-Item -ItemType Junction -Path $old -Target $dst | Out-Null
# 3) 보관 폴더 안의 junction(D를 가리킴)은 링크만 제거 - 대상(D) 내용은 건드리지 않음
Get-ChildItem $keep -Force | Where-Object { $_.LinkType -eq 'Junction' } | ForEach-Object {
    [System.IO.Directory]::Delete($_.FullName, $false)
    "링크 제거: $($_.Name)"
}

"완료: $old -> $((Get-Item $old -Force).Target)"
"확인: DefaultEngine.ini = $(Test-Path "$old\Config\DefaultEngine.ini")"
"보관 폴더(루트 파일 사본만 남음): $keep"
