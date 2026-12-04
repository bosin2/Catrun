param(
    [Parameter(Mandatory=$true)][string]$PortalReceipt,
    [string]$Label='user_revision_integrate01'
)
$ErrorActionPreference='Stop'
$Root='D:/Catrun'
$Portal=Get-Content -LiteralPath $PortalReceipt -Raw | ConvertFrom-Json
if (-not $Portal.ok) { throw 'Portal authoring failed' }
$Plan=@{}
foreach ($item in @(@('s1','stage1','Stage1'),@('s2','stage2','Stage2'))) {
    $seq=$Portal.sequences.($item[0]).sequence
    if (-not $seq.StartsWith('/Game/Cinematics/OpeningEnding/ClaudePortal20261203/Run_')) { throw 'Unexpected portal candidate' }
    $asset=Join-Path $Root ('Content/'+$seq.Split('.')[0].Substring(6)+'.uasset')
    $map=Join-Path $Root ('Content/Maps/'+$item[2]+'.umap')
    $Plan[$item[1]]=@{sequence=$seq;sequence_sha256=(Get-FileHash -LiteralPath $asset).Hash.ToLower();map_sha256=(Get-FileHash -LiteralPath $map).Hash.ToLower()}
}
$PlanPath=Join-Path $Root ('Saved/CineSets20261202/portal_connection_'+$Label+'.json')
if (Test-Path -LiteralPath $PlanPath) { throw 'Fresh plan required' }
$Plan | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $PlanPath -Encoding utf8
$env:CATRUN_PORTAL_SEQUENCE_PLAN=$PlanPath
$env:CATRUN_THUMBNAIL_MODE='import'
$env:CATRUN_THUMBNAIL_CAPTURE="$Root/Saved/CineSets20261202/thumbnails_revision02/capture.json"
$env:CATRUN_PRIOR_STAGE3_RECEIPT="$Root/Saved/CineSets20261202/user_revision_stage3_01/layout_applied.json"
$env:CATRUN_ENDING_CREATIVE_RECEIPT="$Root/Saved/CineSets20261202/claude_end12/claude_ending.json"
$env:CATRUN_WALL_TRANSLUCENT_RECEIPT="$Root/Saved/CineSets20261202/wall_uniform01/wall_translucent.json"
$env:CATRUN_DAY_CONSUMER_RECEIPT="$Root/Saved/CineSets20261202/ending_epilogue04/epilogue_candidate.json"
$env:CATRUN_PRIOR_OPENING_CONNECTION_RECEIPT="$Root/Saved/CineSets20261202/claude_opening_connect02/opening_director_update.json"
$env:CATRUN_OPENING_CONSUMER_RECEIPT="$Root/Saved/CineSets20261202/claude_opening_consumer04/opening_consumer.json"
& pwsh -NoProfile -File "$Root/Scripts/CineSets/run.ps1" -Mode cmd -Script UserRevision20261204/integrate_batch.py -Label $Label
exit $LASTEXITCODE
