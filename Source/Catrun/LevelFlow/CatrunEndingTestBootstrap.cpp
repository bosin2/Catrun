#include "CatrunEndingTestBootstrap.h"
#include "CatrunEndingDirector.h"
#include "CatrunEndingSequenceComponent.h"
#include "CatrunLevelFlow.h"
#include "Interaction/CatrunStage3Objectives.h"
#include "Interaction/CatrunStatuePuzzle.h"
#include "Components/SceneComponent.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "TimerManager.h"

ACatrunEndingTestBootstrap::ACatrunEndingTestBootstrap()
{
    PrimaryActorTick.bCanEverTick = false;
    RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("TestStart"));
}
bool ACatrunEndingTestBootstrap::IsEndingTestWorld(const UWorld* World)
{
    return World && World->IsGameWorld() && UWorld::RemovePIEPrefix(World->GetOutermost()->GetName())
        == TEXT("/Game/Maps/Tests/Stage3_EndingTest_20261204");
}
void ACatrunEndingTestBootstrap::BeginPlay()
{
    Super::BeginPlay();
    if (!bEnableTestSetup || !IsEndingTestWorld(GetWorld())) return;
    auto* Session=UCatrunLevelFlowLibrary::GetFlowSession(this);
    if (!Session || !Session->EnableNonPersistentEndingTestSession())
    { Fail(TEXT("Nonpersistent test session could not be established")); return; }
    StartedAt = FPlatformTime::Seconds();
    GetWorldTimerManager().SetTimer(PrepareTimer, this, &ThisClass::Prepare, .1f, true);
}
void ACatrunEndingTestBootstrap::Fail(const FString& Reason)
{
    SetupFailure = Reason;
    GetWorldTimerManager().ClearTimer(PrepareTimer);
    UE_LOG(LogTemp, Error, TEXT("CatrunEndingTest setup failed: %s"), *Reason);
}
void ACatrunEndingTestBootstrap::Prepare()
{
    if (!bEnableTestSetup || !IsEndingTestWorld(GetWorld())) { Fail(TEXT("Test world identity changed")); return; }
    const auto* Session=UCatrunLevelFlowLibrary::GetFlowSession(this);
    if (!Session || !Session->IsNonPersistentEndingTestSession()) { Fail(TEXT("Test session persistence guard missing")); return; }
    if (FPlatformTime::Seconds()-StartedAt > 15.) { Fail(TEXT("Player/director readiness timeout")); return; }
    auto* Cat = UGameplayStatics::GetPlayerCharacter(this,0);
    auto* PC = Cat ? Cast<APlayerController>(Cat->GetController()) : nullptr;
    if (!PC || !PC->IsLocalController() || PC->IsMoveInputIgnored() || GetWorld()->GetTimeSeconds()<1.) return;
    ACatrunStage3Objectives* Objectives = nullptr;
    ACatrunEndingDirector* Director = nullptr;
    for (TActorIterator<ACatrunStage3Objectives> It(GetWorld()); It; ++It)
    { if (Objectives) { Fail(TEXT("Multiple objective owners")); return; } Objectives=*It; }
    for (TActorIterator<ACatrunEndingDirector> It(GetWorld()); It; ++It)
    { if (Director) { Fail(TEXT("Multiple ending directors")); return; } Director=*It; }
    if (!Objectives || !Objectives->HasActorBegunPlay() || !Director || !Director->Sequences || !Director->Sequences->IsArmed()) return;
    auto* Puzzle = Objectives->Puzzle.Get();
    if (!Puzzle || !Puzzle->HasActorBegunPlay() || Objectives->Devices.Num()!=3
        || !Objectives->FinalLeafLeft || !Objectives->FinalLeafRight) { Fail(TEXT("Incomplete copied Stage3 wiring")); return; }
    const FVector GateCenter=(Objectives->FinalLeafLeft->GetActorLocation()+Objectives->FinalLeafRight->GetActorLocation())*.5;
    if (FVector::DistSquared2D(GetActorLocation(),GateCenter)<=FMath::Square(410.f))
    { Fail(TEXT("Test spawn must remain outside the final 400cm trigger")); return; }
    if (!Cat->TeleportTo(GetActorLocation(),GetActorRotation(),false,false))
    { Fail(TEXT("Test spawn is blocked")); return; }
    Cat->GetCharacterMovement()->StopMovementImmediately();
    // Explicit test prerequisites, not simulated completion of the puzzle gameplay.
    // All mutations belong to this duplicated world. The real final gate/reveal/ending remains native.
    Puzzle->InitializePuzzle();
    bool FoundRequired=false;
    for (auto& Link : Puzzle->Links)
    {
        if (!Link.Statue || !Link.Plate || !Link.Gate || Link.RequiredGateTravel<=0)
        { Fail(TEXT("Copied puzzle has an invalid initialized link")); return; }
        FoundRequired |= Link.PuzzleId==Objectives->LockedPuzzleId;
    }
    if (!FoundRequired) { Fail(TEXT("Required final-gate puzzle missing")); return; }
    for (auto& Device : Objectives->Devices)
    {
        Device.bReleased=true;
        for (const auto& Link : Device.ChainLinks) if (IsValid(Link)) Link->SetActorHiddenInGame(true);
        if (Device.LockBolt) Device.LockBolt->SetActorHiddenInGame(true);
    }
    for (auto& Link : Puzzle->Links)
    {
        Link.Statue->SetActorLocation(Link.SeatLocation,false);
        Link.Plate->SetActorLocation(Link.InitialPlate-FVector(0,0,Puzzle->Settings->PlateTravel),false);
        Link.GateOffset=-Link.RequiredGateTravel;
        Link.Gate->SetActorLocation(Link.InitialGate+FVector(0,0,Link.GateOffset),false);
        Link.bPressed=Link.bCompleted=Link.bExternalGateUnlocked=Link.bGateOpening=true;
        Link.bRevealPending=Link.bSeating=false;
        Link.PushVelocity=FVector::ZeroVector;
        Puzzle->OnCheckpointRestored.Broadcast(Link.PuzzleId);
    }
    bReady=Objectives->AllReleased() && Puzzle->IsPuzzleSeated(Objectives->LockedPuzzleId)
        && !Objectives->bFinalGateOpen && !Objectives->bFinalRevealPending;
    if (!bReady) { Fail(TEXT("Seeded prerequisites failed validation")); return; }
    GetWorldTimerManager().ClearTimer(PrepareTimer);
    UE_LOG(LogTemp, Display, TEXT("CatrunEndingTest ready: copied-world prerequisites seeded, walk forward to the native gate"));
}
void ACatrunEndingTestBootstrap::EndPlay(const EEndPlayReason::Type Reason)
{
    GetWorldTimerManager().ClearTimer(PrepareTimer);
    Super::EndPlay(Reason);
}
