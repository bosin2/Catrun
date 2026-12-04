param([Parameter(ValueFromRemainingArguments=$true)][string[]]$CcccArgs)
$ErrorActionPreference='Stop'
$PreviousCcccHome=$env:CCCC_HOME
$PreviousTaskPath=$env:PATH
try {
    $env:CCCC_HOME='C:\Users\whghk\AppData\Local\CatrunAgentCoordinator\state'
    $env:PATH='C:\Users\whghk\AppData\Local\CatrunAgentCoordinator\0.4.64;'+$env:PATH
    & 'C:\Users\whghk\AppData\Local\CatrunAgentCoordinator\0.4.64\cccc.exe' @CcccArgs
    $CcccResult=$LASTEXITCODE
} finally {
    $env:CCCC_HOME=$PreviousCcccHome
    $env:PATH=$PreviousTaskPath
}
exit $CcccResult
