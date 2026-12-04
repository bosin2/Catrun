param(
    [Parameter(Mandatory=$true)][ValidateSet('Author','QA','Reload','Reimport','Review','Diag','StepTurn','StepTurnV3','StepReload','StepQA','StepReimport','StepReview','StepBaseline')][string]$Mode,
    [Parameter(Mandatory=$true)][ValidatePattern('^Run_[A-Za-z0-9_]+$')][string]$RunName,
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9_]+$')][string]$Label,
    [ValidateSet('left','right')][string]$Side = 'left',
    [string]$ScriptRoot = 'C:\Users\whghk\Catrun\Scripts\CineSets\BlackCatEnding20261202',
    [string]$OutputRoot = 'C:\Users\whghk\Catrun\SourceArt\Cinematics\BlackCatEnding'
)
$ErrorActionPreference = 'Stop'
$CatRoot = 'C:\Users\whghk\Catrun'
$CatLock = Join-Path $CatRoot 'Saved\ClaudeParallel\blender.lock'
$CatOwner = Join-Path $CatLock 'owner.txt'
$CatLogs = Join-Path $CatRoot "Saved\AgentCollaboration\20261202\blackcat_ending\${Label}_runtime"
$CatScriptRoot = [IO.Path]::GetFullPath($ScriptRoot).TrimEnd('\')
$CatOutputRoot = [IO.Path]::GetFullPath($OutputRoot).TrimEnd('\')
$CatAllowedScriptRoots = @(
    'C:\Users\whghk\Catrun\Scripts\CineSets\BlackCatEnding20261202',
    'C:\Users\whghk\Catrun\.claude\worktrees\claude_author03\Scripts\CineSets\BlackCatEnding20261202'
)
$CatAllowedOutputRoots = @(
    'C:\Users\whghk\Catrun\SourceArt\Cinematics\BlackCatEnding',
    'D:\CatrunCandidates\BlackCatEnding'
)
if ($CatScriptRoot -notin $CatAllowedScriptRoots -or $CatOutputRoot -notin $CatAllowedOutputRoots) { throw 'Unapproved isolated script/output root' }
$CatOutput = Join-Path $CatOutputRoot $RunName
$CatSource = 'C:\Users\whghk\Desktop\CastleKit\BlackCat\Final\SK_BlackCat_Final.blend'
$CatFiles = @{ Author='author.py'; QA='qa_export.py'; Reload='verify_preservation.py'; Reimport='reimport.py'; Review='render_review.py'; Diag='diag_author04.py'; StepTurn='author_stepturn.py'; StepTurnV3='author_stepturn_v3.py'; StepReload='stepturn_reload.py'; StepQA='stepturn_qa.py'; StepReimport='stepturn_reimport.py'; StepReview='stepturn_review.py'; StepBaseline='stepturn_walk_baseline.py' }
$CatStepSource = 'D:\CatrunCandidates\BlackCatEnding\Run_20261203_Author04\SK_BlackCat_EndingE1.blend'
$CatStepSourceHash = 'e48b7daa31f15b1e1fd2097a7c54e75b413ed64b6fe94a75bd1feb6e2631fa4d'
$CatIsStepQA = $Mode -in @('StepReload','StepQA','StepReimport','StepReview','StepBaseline')
$CatStepCandidate = 'D:\CatrunCandidates\BlackCatEnding\Run_20261203_StepTurn01\SK_BlackCat_EndingE1.blend'
$CatStepCandidateHash = '5f698e512ba09507f877d006b2030cb4ef7385087dc66039f6922d6c815cfe34'
$CatIsStepAuthor = $Mode -in @('StepTurn','StepTurnV3')
$CatV3Addendum = Join-Path $CatRoot 'Saved\AgentCollaboration\20261202\cccc\BLACKCAT_STEPTURN_ADDENDUM_v3.md'
$CatV3AddendumHash = 'ccfba395d2af2822e0b1afa34d4021293a13c903457da3dd7656455e822fb738'
function Assert-CatV3Inputs {
    if ((Get-FileHash -LiteralPath $CatV3Addendum -Algorithm SHA256).Hash -ine $CatV3AddendumHash) { throw 'StepTurn v3 addendum changed' }
    if ((Get-FileHash -LiteralPath $CatStepCandidate -Algorithm SHA256).Hash -ine $CatStepCandidateHash) { throw 'StepTurn01 baseline changed' }
}
if ($CatIsStepQA) {
    if ($CatOutputRoot -ne 'D:\CatrunCandidates\BlackCatEnding' -or $RunName -notin @('Run_20261203_StepTurn01','Run_20261203_StepTurnV3_01')) { throw 'StepTurn QA must use the recorded candidate' }
    if ($RunName -eq 'Run_20261203_StepTurnV3_01') {
        Assert-CatV3Inputs
        $CatStepCandidate = 'D:\CatrunCandidates\BlackCatEnding\Run_20261203_StepTurnV3_01\SK_BlackCat_EndingE1.blend'
        $CatStepCandidateHash = 'cbe883631a12ed1c9d8fb65b963798c36b78f57ecba549bdfbefecffc9640b24'
    }
    if ((Get-FileHash -LiteralPath $CatStepCandidate -Algorithm SHA256).Hash -ine $CatStepCandidateHash) { throw 'StepTurn candidate changed' }
    if ((Get-FileHash -LiteralPath $CatStepSource -Algorithm SHA256).Hash -ine $CatStepSourceHash) { throw 'Accepted Author04 source changed' }
}
$CatFFmpeg = $null
if ($Mode -in @('StepReview','StepBaseline')) { $CatFFmpeg = (Get-Command ffmpeg.exe -CommandType Application -ErrorAction Stop).Source }
if ($CatIsStepAuthor) {
    $CatStepHold = Join-Path $CatRoot 'Saved\AgentCollaboration\20261202\cccc\STEPTURN_AUTHOR_HOLD.json'
    if (Test-Path -LiteralPath $CatStepHold) { throw 'StepTurn authoring held by root pending recorded preflight contract revision; read STEPTURN_AUTHOR_HOLD.json' }
    $CatExpectedStepRun = if ($Mode -eq 'StepTurnV3') { 'Run_20261203_StepTurnV3_01' } else { 'Run_20261203_StepTurn01' }
    if ($CatOutputRoot -ne 'D:\CatrunCandidates\BlackCatEnding' -or $RunName -ne $CatExpectedStepRun) { throw 'StepTurn candidate must match the recorded addendum output' }
    if ((Get-FileHash -LiteralPath $CatStepSource -Algorithm SHA256).Hash -ine $CatStepSourceHash) { throw 'Accepted Author04 source changed' }
    if ($Mode -eq 'StepTurnV3') { Assert-CatV3Inputs }
}
$CatScript = Join-Path $CatScriptRoot $CatFiles[$Mode]
if (-not (Test-Path -LiteralPath $CatScript -PathType Leaf)) { throw 'Required Blender script is missing' }
function Get-CatActiveEngine {
    @(Get-CimInstance Win32_Process -ErrorAction Stop | Where-Object {
        $_.Name -eq 'blender.exe'
    })
}
if ((Get-CatActiveEngine).Count -or (Test-Path -LiteralPath $CatLock)) { throw 'Blender is busy' }
if (Test-Path -LiteralPath $CatLogs) { throw 'Log output exists; use a new label' }
if (($Mode -in @('Author','Diag') -or $CatIsStepAuthor) -and (Test-Path -LiteralPath $CatOutput)) { throw 'Author/diagnostic output exists; use a new run' }
$CatToken = "codex-blackcat $Mode $Label pid=$PID id=$([guid]::NewGuid())"
$CatChild = $null
$CatExit = $null
New-Item -ItemType Directory -Path $CatLock -ErrorAction Stop | Out-Null
try {
    [IO.File]::WriteAllText($CatOwner, $CatToken)
    if ((Get-CatActiveEngine).Count) { throw 'Another Blender process started while acquiring lock' }
    New-Item -ItemType Directory -Path $CatLogs | Out-Null
    $CatArgs = @('--background','--factory-startup','--disable-autoexec')
    if ($Mode -in @('Author','Diag')) { $CatArgs += "`"$CatSource`"" }
    elseif ($CatIsStepAuthor) {
        if ((Get-FileHash -LiteralPath $CatStepSource -Algorithm SHA256).Hash -ine $CatStepSourceHash) { throw 'Accepted source changed before launch' }
        if ($Mode -eq 'StepTurnV3') { Assert-CatV3Inputs }
        $CatArgs += "`"$CatStepSource`""
    }
    elseif ($Mode -in @('QA','Review','StepQA','StepReview','StepBaseline')) { $CatArgs += ('"' + (Join-Path $CatOutput 'SK_BlackCat_EndingE1.blend') + '"') }
    $CatArgs += @('--python-exit-code','1','--python',"`"$CatScript`"",'--','--out',"`"$CatOutput`"")
    if ($Mode -in @('StepReview','StepBaseline')) { $CatArgs += @('--ffmpeg',"`"$CatFFmpeg`"") }
    if ($Mode -in @('Author','Diag') -or $CatIsStepAuthor) { $CatArgs += @('--side',$Side) }
    $CatScriptHashes = Get-ChildItem -LiteralPath (Split-Path -Parent $CatScript) -Filter '*.py' | Get-FileHash | Select-Object Path,Hash
    @{ mode=$Mode; run=$RunName; owner=$CatToken; script_root=$CatScriptRoot; output_root=$CatOutputRoot; output_path=$CatOutput; scripts=$CatScriptHashes } | ConvertTo-Json -Depth 4 |
        Set-Content -LiteralPath (Join-Path $CatLogs 'launch.json') -Encoding utf8
    $CatChild = Start-Process -FilePath 'C:\Program Files\Blender Foundation\Blender 5.2\blender.exe' -ArgumentList $CatArgs -WorkingDirectory $CatRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $CatLogs 'stdout.log') -RedirectStandardError (Join-Path $CatLogs 'stderr.log')
    Write-Output "BLACKCAT_STARTED pid=$($CatChild.Id) owner=$CatToken"
    $CatChild.WaitForExit()
    $CatChild.Refresh()
    $CatExit = $CatChild.ExitCode
    if ($CatIsStepAuthor -and (Get-FileHash -LiteralPath $CatStepSource -Algorithm SHA256).Hash -ine $CatStepSourceHash) { throw 'Accepted Author04 source changed during StepTurn' }
    if ($Mode -eq 'StepTurnV3') { Assert-CatV3Inputs }
    if ($CatIsStepQA) {
        if ((Get-FileHash -LiteralPath $CatStepCandidate -Algorithm SHA256).Hash -ine $CatStepCandidateHash) { throw 'StepTurn candidate changed during QA' }
        if ((Get-FileHash -LiteralPath $CatStepSource -Algorithm SHA256).Hash -ine $CatStepSourceHash) { throw 'Accepted Author04 source changed during QA' }
    }
    Write-Output "BLACKCAT_EXIT code=$CatExit owner=$CatToken"
    Get-Content -LiteralPath (Join-Path $CatLogs 'stdout.log') -Tail 6
    Get-Content -LiteralPath (Join-Path $CatLogs 'stderr.log') -Tail 8
} finally {
    $CatExited = $null -eq $CatChild
    if ($CatChild) { $CatChild.Refresh(); $CatExited = $CatChild.HasExited }
    if ($CatExited -and (Test-Path -LiteralPath $CatOwner) -and ([IO.File]::ReadAllText($CatOwner) -ceq $CatToken)) {
        Remove-Item -LiteralPath $CatOwner
        Remove-Item -LiteralPath $CatLock
        Write-Output 'BLACKCAT_OWN_LOCK_RELEASED'
    } elseif (-not $CatExited) {
        Write-Warning 'Own Blender child is still active; retaining its lock'
    }
}
if ($null -eq $CatExit) { throw 'No Blender exit code observed' }
exit $CatExit
