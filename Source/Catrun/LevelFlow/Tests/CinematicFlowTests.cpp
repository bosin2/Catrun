#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
#include "CatrunCinematicFlowTestTypes.h"
#include "CatrunCheckpointTestBackend.h"
#include "LevelFlow/CatrunEndingChoiceComponent.h"
#include "LevelFlow/CatrunEndingDirector.h"
#include "Monster/CatrunArmor.h"
#include "LevelFlow/CatrunEndingSequenceComponent.h"
#include "LevelFlow/CatrunEndingEntryMotion.h"
#include "Interaction/CatrunStage3Objectives.h"
#include "Animation/AnimInstance.h"
#include "Components/SkeletalMeshComponent.h"
#include "LevelSequence.h"
#include "LevelSequenceActor.h"
#include "LevelSequencePlayer.h"
#include "MovieScene.h"
#include "Sections/MovieSceneCameraCutSection.h"
#include "Tracks/MovieSceneCameraCutTrack.h"
#include "Interaction/CatrunPuzzleSuspension.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Camera/PlayerCameraManager.h"
#include "Camera/CameraModifier_CameraShake.h"
#include "Components/BoxComponent.h"
#include "Components/CapsuleComponent.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/LocalPlayer.h"
#include "Engine/World.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/WorldSettings.h"

namespace
{
struct FCinematicFlowFixture
{
    FCheckpointBackend Backend;
    UWorld* World;
    UGameInstance* Instance;
    AActor* Director;
    ACharacter* Player;
    APlayerController* PC;
    ACameraActor* OriginalCamera;
    ACameraActor* ArrivalCamera;
    ACameraActor* QuarterCamera;
    UCatrunCinematicFlowComponent* Flow;
    UCatrunEndingChoiceComponent* Choice;
    UCatrunCinematicFlowTestObserver* Observer;
    UBoxComponent* Leave;
    UBoxComponent* Stay;
    FText Failure;

    UBoxComponent* MakeBox(FVector Location)
    {
        auto* Actor = World->SpawnActor<AActor>();
        auto* Box = NewObject<UBoxComponent>(Actor);
        Actor->SetRootComponent(Box);
        Box->SetBoxExtent(FVector(60));
        Box->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
        Box->SetCollisionObjectType(ECC_WorldDynamic);
        Box->SetCollisionResponseToAllChannels(ECR_Ignore);
        Box->SetCollisionResponseToChannel(ECC_Pawn, ECR_Overlap);
        Box->SetGenerateOverlapEvents(true);
        Box->RegisterComponent(); Actor->SetActorLocation(Location);
        return Box;
    }

    FCinematicFlowFixture()
    {
        Backend.bExists = false;
        const auto Init = UWorld::InitializationValues().AllowAudioPlayback(false).CreatePhysicsScene(true)
            .CreateNavigation(false).CreateAISystem(false);
        World = UWorld::CreateWorld(EWorldType::Game, false, NAME_None, nullptr, true, ERHIFeatureLevel::Num, &Init);
        GEngine->CreateNewWorldContext(EWorldType::Game).SetCurrentWorld(World);
        Instance = NewObject<UGameInstance>(); World->SetGameInstance(Instance); Instance->Init();
        Instance->GetSubsystem<UCatrunFlowSession>()->SetSaveBackendForTest(&Backend);
        World->InitializeActorsForPlay(FURL());
        Player = World->SpawnActor<ACharacter>();
        Player->GetCapsuleComponent()->SetCapsuleSize(20,24);
        Player->GetCapsuleComponent()->SetGenerateOverlapEvents(true);
        Player->SetActorLocation(FVector(0,0,50));
        Player->GetCharacterMovement()->SetMovementMode(MOVE_Walking);
        PC = World->SpawnActor<APlayerController>();
        PC->SetPlayer(NewObject<ULocalPlayer>(GEngine)); PC->Possess(Player);
        OriginalCamera = World->SpawnActor<ACameraActor>();
        ArrivalCamera = World->SpawnActor<ACameraActor>();
        QuarterCamera = World->SpawnActor<ACameraActor>();
        PC->SetViewTarget(OriginalCamera);
        Director = World->SpawnActor<AActor>();
        Choice = NewObject<UCatrunEndingChoiceComponent>(Director); Choice->RegisterComponent();
        Flow = NewObject<UCatrunCinematicFlowComponent>(Director); Flow->RegisterComponent();
        Leave = MakeBox(FVector(300,0,50)); Stay = MakeBox(FVector(-300,0,50));
        Observer = NewObject<UCatrunCinematicFlowTestObserver>(Director);
        Flow->OnPhaseChanged.AddDynamic(Observer, &UCatrunCinematicFlowTestObserver::PhaseChanged);
        World->GetWorldSettings()->NotifyBeginPlay();
    }
    UCatrunFlowSession* Session() { return Instance->GetSubsystem<UCatrunFlowSession>(); }
    bool Begin() { return Flow->BeginEnding(Player, ArrivalCamera, Choice, Failure); }
    bool BeginChoice() { return Flow->BeginPlayerChoice(Flow->GetPlaybackId(), QuarterCamera, Leave, Stay, Failure); }
    void Select(ECatrunEnding Ending)
    {
        Player->SetActorLocation((Ending == ECatrunEnding::Leave ? Leave : Stay)->GetComponentLocation());
        Player->GetCapsuleComponent()->UpdateOverlaps();
    }
    ~FCinematicFlowFixture()
    {
        Flow->AbortEnding(); Backend.Drain();
        Instance->Shutdown();
        World->EndPlay(EEndPlayReason::Quit); GEngine->DestroyWorldContext(World); World->DestroyWorld(false);
    }
};
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCinematicFlowAdmissionTest,"Catrun.LevelFlow.CinematicFlow.AdmissionAndOwnership",EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FCinematicFlowAdmissionTest::RunTest(const FString&)
{
    FCinematicFlowFixture F;
    auto* Routes=GetMutableDefault<UCatrunLevelFlowSettings>();
    TGuardValue<TArray<FCatrunStageRoute>> RestoreRoutes(Routes->Stages,TArray<FCatrunStageRoute>());
    auto& Final=Routes->Stages.AddDefaulted_GetRef(); Final.StageId=TEXT("Stage3");
    Final.Map=TSoftObjectPtr<UWorld>(FSoftObjectPath(F.World->GetOutermost()->GetName()));
    TestFalse(TEXT("Idle component does not tick"),F.Flow->IsComponentTickEnabled());
    TestFalse(TEXT("No null-player ownership"),F.Flow->BeginEnding(nullptr,F.ArrivalCamera,F.Choice,F.Failure));
    TestFalse(TEXT("No implicit camera"),F.Flow->BeginEnding(F.Player,nullptr,F.Choice,F.Failure));
    auto* Guard=UCatrunPuzzleSuspension::Get(F.Flow);
    TestTrue(TEXT("Foreign reveal owns suspension"),Guard->Acquire(F.Director));
    TestFalse(TEXT("Cannot steal reveal lease"),F.Begin());
    TestTrue(TEXT("Foreign suspension remains"),UCatrunPuzzleSuspension::IsSuspended(F.Flow));
    Guard->Release(F.Director);
    if (!TestTrue(TEXT("Explicit valid E1 starts"),F.Begin())) { AddError(F.Failure.ToString()); return false; }
    TestFalse(TEXT("Cannot restart active E1"),F.Begin());
    TestTrue(TEXT("Player locked in E1"),F.PC->IsMoveInputIgnored()&&F.PC->IsLookInputIgnored());
    TestEqual(TEXT("E1 camera owned"),F.PC->GetViewTarget(),static_cast<AActor*>(F.ArrivalCamera));
    TestTrue(TEXT("Legacy final completion is excluded"),!UCatrunLevelFlowSubsystem::Get(F.Flow)->CompleteStage());
    F.Flow->AbortEnding();
    TestFalse(TEXT("Owned control restored"),F.PC->IsMoveInputIgnored()||F.PC->IsLookInputIgnored());
    TestFalse(TEXT("Owned suspension released"),UCatrunPuzzleSuspension::IsSuspended(F.Flow));
    TestFalse(TEXT("Owned reservation released"),UCatrunLevelFlowSubsystem::Get(F.Flow)->IsTransitioning());
    TestEqual(TEXT("Original view restored"),F.PC->GetViewTarget(),static_cast<AActor*>(F.OriginalCamera));
    TestTrue(TEXT("Same real final-stage completion succeeds after reservation release"),UCatrunLevelFlowSubsystem::Get(F.Flow)->CompleteStage());
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCinematicRevealHandoffTest,"Catrun.LevelFlow.CinematicFlow.FinalRevealAtomicHandoff",EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FCinematicRevealHandoffTest::RunTest(const FString&)
{
    for (bool CancelDuringCallback : {false, true})
    {
        FCinematicFlowFixture F;
        auto* Reveal = NewObject<UCatrunPuzzleRevealComponent>(F.Director);
        Reveal->RegisterComponent();
        Reveal->bProbeCameraCollision = false;
        FMinimalViewInfo View;
        View.ProjectionMode = ECameraProjectionMode::Orthographic;
        View.OrthoWidth = 1200; View.Rotation = FRotator(-55,-135,0);
        View.Location = F.Player->GetActorLocation() - View.Rotation.Vector()*1200;
        F.PC->PlayerCameraManager->SetCameraCachePOV(View);
        auto* Gate = F.World->SpawnActor<AActor>();
        if (!TestTrue(TEXT("Actual final reveal starts"),Reveal->BeginReveal(TEXT("Final"),Gate,FBox(FVector(-50),FVector(50))))) return false;
        Reveal->NotifyCameraAtGate(Reveal->SessionId);
        auto* RevealCamera = Reveal->GetRevealCamera();
        auto* Guard = UCatrunPuzzleSuspension::Get(F.Flow);
        TestFalse(TEXT("Foreign owner cannot transfer the guard"),Guard->Transfer(F.Player,F.Flow));
        TestFalse(TEXT("Stale reveal callback cannot hand off"),F.Flow->BeginEndingFromReveal(F.Player,F.ArrivalCamera,F.Choice,Reveal,Reveal->SessionId-1,F.Failure));
        TestFalse(TEXT("Retiring camera cannot become E1 view"),F.Flow->BeginEndingFromReveal(F.Player,RevealCamera,F.Choice,Reveal,Reveal->SessionId,F.Failure));
        TestTrue(TEXT("Stale attempt preserves old suspension"),Guard->IsOwnedBy(Reveal));
        TestEqual(TEXT("Stale attempt preserves reveal view"),F.PC->GetViewTarget(),static_cast<AActor*>(RevealCamera));
        bool ObservedRetirement = false;
        F.Observer->DuringReveal = [&](ECatrunPuzzleRevealPhase Phase)
        {
            if (Phase != ECatrunPuzzleRevealPhase::Inactive) return;
            ObservedRetirement = true;
            TestTrue(TEXT("No enemy restoration at old-owner callback"),Guard->IsOwnedBy(F.Flow));
            TestTrue(TEXT("Input stays blocked at old-owner callback"),F.PC->IsMoveInputIgnored() && F.PC->IsLookInputIgnored());
            TestEqual(TEXT("Arrival camera already installed at callback"),F.PC->GetViewTarget(),static_cast<AActor*>(F.ArrivalCamera));
            TestEqual(TEXT("Movement already locked at callback"),F.Player->GetCharacterMovement()->MovementMode,MOVE_None);
            if (CancelDuringCallback) F.Flow->AbortEnding();
        };
        Reveal->OnPhaseChanged.AddDynamic(F.Observer,&UCatrunCinematicFlowTestObserver::RevealChanged);
        const bool Began=F.Flow->BeginEndingFromReveal(F.Player,F.ArrivalCamera,F.Choice,Reveal,Reveal->SessionId,F.Failure);
        TestEqual(TEXT("Synchronous cancellation determines result"),Began,!CancelDuringCallback);
        TestTrue(TEXT("Reveal retirement announced after transfer"),ObservedRetirement);
        TestTrue(TEXT("Old transient camera retired"),!IsValid(RevealCamera)||RevealCamera->IsActorBeingDestroyed());
        Reveal->CancelReveal();
        if (!CancelDuringCallback)
        {
            TestTrue(TEXT("Retired reveal cannot release new owner"),Guard->IsOwnedBy(F.Flow));
            TestTrue(TEXT("Transferred control enters actual E2"),F.BeginChoice());
            TestFalse(TEXT("Exactly one owned input layer released"),F.PC->IsMoveInputIgnored()||F.PC->IsLookInputIgnored());
        }
        F.Flow->AbortEnding();
        TestFalse(TEXT("No stranded input after handoff abort"),F.PC->IsMoveInputIgnored()||F.PC->IsLookInputIgnored());
        TestFalse(TEXT("No stranded suspension after handoff abort"),UCatrunPuzzleSuspension::IsSuspended(F.Flow));
        TestEqual(TEXT("Abort restores pre-reveal gameplay view"),F.PC->GetViewTarget(),static_cast<AActor*>(F.OriginalCamera));
    }
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCinematicFlowChoiceTest,"Catrun.LevelFlow.CinematicFlow.E2RestoresOnlyPlayerControl",EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FCinematicFlowChoiceTest::RunTest(const FString&)
{
    for (auto Ending:{ECatrunEnding::Leave,ECatrunEnding::Stay})
    {
        FCinematicFlowFixture F;
        if (!TestTrue(TEXT("E1 acquired"),F.Begin())||!TestTrue(TEXT("E1 completion enters E2"),F.BeginChoice())) { AddError(F.Failure.ToString()); return false; }
        TestFalse(TEXT("E2 allows input"),F.PC->IsMoveInputIgnored()||F.PC->IsLookInputIgnored());
        TestTrue(TEXT("E2 movement restored"),F.Player->GetCharacterMovement()->IsComponentTickEnabled());
        TestEqual(TEXT("E2 walking"),F.Player->GetCharacterMovement()->MovementMode,MOVE_Walking);
        TestEqual(TEXT("E2 fixed camera retained"),F.PC->GetViewTarget(),static_cast<AActor*>(F.QuarterCamera));
        TestTrue(TEXT("E2 enemies stay suspended"),UCatrunPuzzleSuspension::IsSuspended(F.Flow));
        TestTrue(TEXT("E2 HUD hidden"),UCatrunLevelFlowLibrary::ShouldHideGameplayHUD(F.Player));
        TestFalse(TEXT("E2 time stopped"),UCatrunLevelFlowSubsystem::Get(F.Flow)->IsGameplayTimeAdvancing());
        F.Select(Ending);
        TestEqual(TEXT("First actual overlap chooses ending"),F.Flow->GetEnding(),Ending);
        TestEqual(TEXT("Outcome emitted once"),F.Observer->OutcomeCount,1);
        TestTrue(TEXT("Outcome locks input again"),F.PC->IsMoveInputIgnored());
        TestFalse(TEXT("Choice is not watched content"),F.Session()->CanSkipEnding(Ending));
        TestFalse(TEXT("Unseen ending skip rejected"),F.Flow->SkipPreviouslySeenEnding(F.Flow->GetPlaybackId()));
        F.Select(Ending==ECatrunEnding::Leave?ECatrunEnding::Stay:ECatrunEnding::Leave);
        TestEqual(TEXT("Second choice cannot overwrite outcome"),F.Flow->GetEnding(),Ending);
        TestEqual(TEXT("No repeated outcome"),F.Observer->OutcomeCount,1);
    }
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCinematicFlowCompletionTest,"Catrun.LevelFlow.CinematicFlow.CompletionTokensAndPersistence",EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FCinematicFlowCompletionTest::RunTest(const FString&)
{
    FCinematicFlowFixture F;
    if (!TestTrue(TEXT("E1 acquired"),F.Begin())) return false;
    const int32 Old=F.Flow->GetPlaybackId(); F.Flow->AbortEnding();
    if (!TestTrue(TEXT("Next playback acquired"),F.Begin())) return false;
    const int32 Id=F.Flow->GetPlaybackId();
    TestFalse(TEXT("Stale E1 callback rejected"),F.Flow->BeginPlayerChoice(Old,F.QuarterCamera,F.Leave,F.Stay,F.Failure));
    TestFalse(TEXT("Early epilogue callback rejected"),F.Flow->EpiloguePlaybackFinished(Id));
    if (!TestTrue(TEXT("Choice activated"),F.BeginChoice())) return false;
    F.Select(ECatrunEnding::Leave);
    TestFalse(TEXT("Stale outcome callback rejected"),F.Flow->OutcomePlaybackFinished(Old));
    TestTrue(TEXT("Outcome moves to epilogue"),F.Flow->OutcomePlaybackFinished(Id));
    TestFalse(TEXT("Outcome is not full ending completion"),F.Session()->CanSkipEnding(ECatrunEnding::Leave));
    TestTrue(TEXT("Actual consumer completion accepted"),F.Flow->EpiloguePlaybackFinished(Id));
    TestEqual(TEXT("Completion phase"),F.Flow->GetPhase(),ECatrunCinematicPhase::Complete);
    TestFalse(TEXT("Duplicate completion rejected"),F.Flow->EpiloguePlaybackFinished(Id));
    F.Backend.Drain();
    TestTrue(TEXT("Completed A is saved"),F.Session()->CanSkipEnding(ECatrunEnding::Leave));
    TestFalse(TEXT("B stays unseen"),F.Session()->CanSkipEnding(ECatrunEnding::Stay));
    TestFalse(TEXT("Opening stays unseen"),F.Session()->CanSkipOpening());
    TestTrue(TEXT("Complete holds presentation until explicit return"),UCatrunPuzzleSuspension::IsSuspended(F.Flow));
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCinematicFlowCancelTest,"Catrun.LevelFlow.CinematicFlow.ReentrantCancellationAndForeignState",EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FCinematicFlowCancelTest::RunTest(const FString&)
{
    FCinematicFlowFixture F;
    F.Observer->DuringPhase=[&](ECatrunCinematicPhase Phase){ if (Phase==ECatrunCinematicPhase::Arrival) F.Flow->AbortEnding(); };
    TestFalse(TEXT("Synchronous cancellation invalidates acquisition"),F.Begin());
    TestEqual(TEXT("Idle announced once"),F.Observer->IdleCount,1);
    TestFalse(TEXT("No stranded input after callback"),F.PC->IsMoveInputIgnored());
    F.Observer->DuringPhase={};
    if (!TestTrue(TEXT("Can reacquire after callback unwinds"),F.Begin())) return false;
    auto* Foreign=F.World->SpawnActor<ACameraActor>(); F.PC->SetViewTarget(Foreign);
    F.PC->SetIgnoreMoveInput(true);
    F.Player->GetCharacterMovement()->SetMovementMode(MOVE_Flying);
    F.Player->GetCharacterMovement()->SetComponentTickEnabled(true);
    F.Flow->AbortEnding();
    TestEqual(TEXT("Foreign view retained"),F.PC->GetViewTarget(),static_cast<AActor*>(Foreign));
    TestTrue(TEXT("Foreign input layer retained"),F.PC->IsMoveInputIgnored());
    TestEqual(TEXT("Foreign movement retained"),F.Player->GetCharacterMovement()->MovementMode,MOVE_Flying);
    TestTrue(TEXT("Foreign movement tick retained"),F.Player->GetCharacterMovement()->IsComponentTickEnabled());
    F.PC->SetIgnoreMoveInput(false);
    TestFalse(TEXT("No cinematic history from abort"),F.Session()->CanSkipEnding(ECatrunEnding::Leave));
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCinematicFlowInvalidationTest,"Catrun.LevelFlow.CinematicFlow.PossessionAndChoiceLoss",EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FCinematicFlowInvalidationTest::RunTest(const FString&)
{
    FCinematicFlowFixture F;
    if (!TestTrue(TEXT("E1 acquired"),F.Begin())||!TestTrue(TEXT("Choice active"),F.BeginChoice())) return false;
    F.Choice->AbortChoice();
    F.Flow->TickComponent(0.f,LEVELTICK_All,nullptr);
    TestEqual(TEXT("Lost choice cancels director"),F.Flow->GetPhase(),ECatrunCinematicPhase::Idle);
    TestFalse(TEXT("No leaked guard"),UCatrunPuzzleSuspension::IsSuspended(F.Flow));
    if (!TestTrue(TEXT("Reacquire"),F.Begin())) return false;
    F.PC->UnPossess();
    TestEqual(TEXT("Possession loss cancels immediately"),F.Flow->GetPhase(),ECatrunCinematicPhase::Idle);
    TestFalse(TEXT("Controller lock removed"),F.PC->IsMoveInputIgnored());
    TestFalse(TEXT("Idle ticker disabled"),F.Flow->IsComponentTickEnabled());
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCinematicFlowFallingChoiceTest,"Catrun.LevelFlow.CinematicFlow.FallingChoiceAndReentrantE2Entry",EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FCinematicFlowFallingChoiceTest::RunTest(const FString&)
{
    for (bool Reentrant:{false,true})
    {
        FCinematicFlowFixture F;
        if (!TestTrue(TEXT("E1 acquired"),F.Begin())) return false;
        if (Reentrant) F.Observer->DuringPhase=[&](ECatrunCinematicPhase Phase)
        {
            if (Phase==ECatrunCinematicPhase::Choice) F.Select(ECatrunEnding::Stay);
        };
        if (!TestTrue(TEXT("E2 activation survives synchronous choice"),F.BeginChoice())) return false;
        if (!Reentrant)
        {
            F.Player->GetCharacterMovement()->SetMovementMode(MOVE_Falling);
            F.Select(ECatrunEnding::Leave);
        }
        else F.Flow->TickComponent(0.f,LEVELTICK_All,nullptr);
        TestEqual(TEXT("Real choice reaches Outcome"),F.Flow->GetPhase(),ECatrunCinematicPhase::Outcome);
        TestEqual(TEXT("No choice lost or duplicated"),F.Observer->OutcomeCount,1);
        TestTrue(TEXT("Selected player locked"),F.PC->IsMoveInputIgnored());
        F.Flow->AbortEnding();
        TestEqual(TEXT("Actual previous movement restored"),F.Player->GetCharacterMovement()->MovementMode,Reentrant?MOVE_Walking:MOVE_Falling);
    }
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCinematicFlowUnreadableHistoryTest,"Catrun.LevelFlow.CinematicFlow.UnreadableHistoryDoesNotTrapCompletion",EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FCinematicFlowUnreadableHistoryTest::RunTest(const FString&)
{
    FCinematicFlowFixture F;
    if (!TestTrue(TEXT("E1 acquired"),F.Begin())||!TestTrue(TEXT("E2 active"),F.BeginChoice())) return false;
    F.Backend.bExists=true; F.Backend.bReadFails=true;
    F.Session()->SetSaveBackendForTest(&F.Backend);
    F.Select(ECatrunEnding::Stay);
    TestFalse(TEXT("Unreadable history grants no skip"),F.Flow->CanSkipSelectedEnding());
    const int32 Id=F.Flow->GetPlaybackId();
    TestTrue(TEXT("Outcome completes"),F.Flow->OutcomePlaybackFinished(Id));
    TestTrue(TEXT("Playback completes despite unreadable save"),F.Flow->EpiloguePlaybackFinished(Id));
    TestFalse(TEXT("Failed persistence request is explicit"),F.Flow->WasSeenSaveAccepted());
    TestEqual(TEXT("User is not trapped in Epilogue"),F.Flow->GetPhase(),ECatrunCinematicPhase::Complete);
    TestEqual(TEXT("No failed-read overwrite"),F.Backend.Writes,0);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCinematicFlowTravelTest,"Catrun.LevelFlow.CinematicFlow.DeferredRejectedAndFailedMenuTravel",EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FCinematicFlowTravelTest::RunTest(const FString&)
{
    FCinematicFlowFixture F;
    if (!TestTrue(TEXT("E1 acquired"),F.Begin())||!TestTrue(TEXT("E2 activated"),F.BeginChoice())) return false;
    F.Select(ECatrunEnding::Leave);
    const int32 Id=F.Flow->GetPlaybackId();
    if (!TestTrue(TEXT("Outcome completes"),F.Flow->OutcomePlaybackFinished(Id))
        ||!TestTrue(TEXT("Epilogue completes"),F.Flow->EpiloguePlaybackFinished(Id))) return false;
    F.Backend.Drain();
    auto* Context=GEngine->GetWorldContextFromWorld(F.World);
    Context->TravelURL=TEXT("/Game/Maps/Stage2?ForeignTravel");
    TestFalse(TEXT("Existing foreign travel rejects return"),F.Flow->ReturnToMenuAfterEnding(Id));
    TestFalse(TEXT("Rejection is retryable"),F.Flow->IsReturnPending());
    TestTrue(TEXT("Rejected return retains player lock"),F.PC->IsMoveInputIgnored());
    TestTrue(TEXT("Rejected return retains hostile suspension"),UCatrunPuzzleSuspension::IsSuspended(F.Flow));
    TestEqual(TEXT("Rejected return retains completed presentation"),F.Flow->GetPhase(),ECatrunCinematicPhase::Complete);
    TestEqual(TEXT("Does not overwrite foreign URL"),Context->TravelURL,FString(TEXT("/Game/Maps/Stage2?ForeignTravel")));
    Context->TravelURL.Reset();
    auto* Service=UCatrunLevelFlowSubsystem::Get(F.Flow);
    TestFalse(TEXT("Unrelated owner cannot submit reserved menu travel"),Service->ReturnToMenuForPresentation(F.Director,{}));
    if (!TestTrue(TEXT("Owning completed director submits menu travel"),F.Flow->ReturnToMenuAfterEnding(Id))) return false;
    TestEqual(TEXT("Actual engine travel destination"),Context->TravelURL,FString(TEXT("/Game/Maps/MainMenu")));
    TestTrue(TEXT("Return is pending until engine changes worlds"),F.Flow->IsReturnPending());
    TestTrue(TEXT("Deferred frame keeps control locked"),F.PC->IsMoveInputIgnored()&&F.PC->IsLookInputIgnored());
    TestTrue(TEXT("Deferred frame keeps AI suspended"),UCatrunPuzzleSuspension::IsSuspended(F.Flow));
    TestEqual(TEXT("No gameplay camera flash"),F.PC->GetViewTarget(),static_cast<AActor*>(F.QuarterCamera));
    TestEqual(TEXT("Consumer never receives Idle before travel"),F.Observer->IdleCount,0);
    TestFalse(TEXT("Duplicate return rejected"),F.Flow->ReturnToMenuAfterEnding(Id));
    AddExpectedError(TEXT("Travel failed; progress retained:"),EAutomationExpectedErrorFlags::Contains,1);
    GEngine->OnTravelFailure().Broadcast(F.World,ETravelFailure::InvalidURL,TEXT("Injected ending menu travel failure"));
    TestFalse(TEXT("Async failure permits retry"),F.Flow->IsReturnPending());
    TestTrue(TEXT("Failure retains presentation input"),F.PC->IsMoveInputIgnored());
    TestTrue(TEXT("Failure retains AI suspension"),UCatrunPuzzleSuspension::IsSuspended(F.Flow));
    TestEqual(TEXT("Failure keeps Complete"),F.Flow->GetPhase(),ECatrunCinematicPhase::Complete);
    Context->TravelURL.Reset(); // Test consumes the engine failure handler's recovery URL, not production code.
    TestTrue(TEXT("Retry submits new menu travel"),F.Flow->ReturnToMenuAfterEnding(Id));
    F.Flow->AbortEnding();
    TestTrue(TEXT("Explicit abort clears only its own URL"),Context->TravelURL.IsEmpty());
    TestFalse(TEXT("Explicit abort restores input"),F.PC->IsMoveInputIgnored());
    TestFalse(TEXT("Explicit abort releases AI"),UCatrunPuzzleSuspension::IsSuspended(F.Flow));
    TestFalse(TEXT("Explicit abort releases reservation"),Service->IsTransitioning());
    return true;
}
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCinematicSequenceBridgeTest,"Catrun.LevelFlow.CinematicFlow.RealSequenceBridge",EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FCinematicSequenceBridgeTest::RunTest(const FString&)
{
    // Real transient LevelSequence players/camera cuts. This exercises lifecycle and
    // binding, not saved gameplay locomotion or production animation/art acceptance.
    for (int32 Scenario = 0; Scenario < 4; ++Scenario)
    {
        FCinematicFlowFixture F;
        auto* Bridge = NewObject<UCatrunEndingSequenceComponent>(F.Director); Bridge->RegisterComponent();
        Bridge->Objectives = F.World->SpawnActor<ACatrunStage3Objectives>();
        Bridge->Flow = F.Flow; Bridge->Choice = F.Choice;
        Bridge->FirstCamera = F.ArrivalCamera; Bridge->QuarterView = F.QuarterCamera;
        Bridge->PresentationCameras = {F.ArrivalCamera, F.QuarterCamera};
        Bridge->LeaveBox = F.Leave; Bridge->StayBox = F.Stay;
        // A stable gameplay-instance sentinel lets the negative case prove that a
        // still sequence-owned instance cannot unlock E2. Real AnimBP/WASD is a saved-runtime gate.
        auto* SavedInstance = NewObject<UAnimInstance>(F.Player->GetMesh());
        F.Player->GetMesh()->AnimScriptInstance = SavedInstance;
        auto MakeSequence = [&F]()
        {
            auto* Sequence = NewObject<ULevelSequence>(F.Director); Sequence->Initialize();
            auto* Movie = Sequence->GetMovieScene();
            Movie->SetDisplayRate(FFrameRate(30,1)); Movie->SetTickResolutionDirectly(FFrameRate(30,1));
            Movie->SetPlaybackRange(0,6);
            const FGuid CameraId = Movie->AddPossessable(TEXT("Camera"), ACameraActor::StaticClass());
            Sequence->BindPossessableObject(CameraId, *F.ArrivalCamera, F.World);
            const FGuid PlayerId = Movie->AddPossessable(TEXT("ActualPlayer"), ACharacter::StaticClass());
            Movie->TagBinding(TEXT("CatrunEndingPlayer"), UE::MovieScene::FFixedObjectBindingID(PlayerId, MovieSceneSequenceID::Root));
            auto* Cuts = CastChecked<UMovieSceneCameraCutTrack>(Movie->AddCameraCutTrack(UMovieSceneCameraCutTrack::StaticClass()));
            Cuts->AddNewCameraCut(FMovieSceneObjectBindingID(UE::MovieScene::FRelativeObjectBindingID(CameraId)),0)->SetRange(TRange<FFrameNumber>(0,6));
            FMovieSceneSequencePlaybackSettings Settings; Settings.bPauseAtEnd = true;
            ALevelSequenceActor* Actor = nullptr;
            ULevelSequencePlayer::CreateLevelSequencePlayer(F.World, Sequence, Settings, Actor);
            return Actor;
        };
        Bridge->Arrival = MakeSequence(); Bridge->LeaveOutcome = MakeSequence(); Bridge->StayOutcome = MakeSequence();
        if (!TestNotNull(TEXT("Real E1 sequence player created"), Bridge->Arrival.Get())) return false;
        auto* OriginalOverrides = Bridge->Arrival->BindingOverrides.Get();
        const FTransform OriginalArrivalCamera = F.ArrivalCamera->GetActorTransform();
        const FTransform OriginalLeaveBox = F.Leave->GetComponentTransform();
        UObject* OriginalInstanceData = Bridge->Arrival->DefaultInstanceData;
        if (Scenario == 1)
        {
            Bridge->bUseEntryRelativeArrival = true;
            Bridge->ArrivalReferenceEntry = FTransform(FRotator(0,30,0),FVector(1000,200,0));
            Bridge->ArrivalReferenceFirstCamera = OriginalArrivalCamera;
            Bridge->ArrivalReferenceLeaveBox = OriginalLeaveBox;
            Bridge->ArrivalReferenceStayBox = F.Stay->GetComponentTransform();
        }
        TestFalse(TEXT("Production arming remains blocked without actual-entry staging"), Bridge->ArmForFinalGate(F.Player,F.Failure));
        TestTrue(TEXT("Scene gate is explicit"),F.Failure.ToString().Contains(TEXT("Actual-entry capsule staging")));
        Bridge->bAllowUnstagedTest = true;
        TestFalse(TEXT("Missing epilogue consumer cannot arm"), Bridge->ArmForFinalGate(F.Player,F.Failure));
        Bridge->OnEpilogueRequested.AddDynamic(F.Observer,&UCatrunCinematicFlowTestObserver::EpilogueRequested);
        Bridge->OnFailure.AddDynamic(F.Observer,&UCatrunCinematicFlowTestObserver::SequenceFailed);
        if (!TestTrue(TEXT("Real configured sequences arm"),Bridge->ArmForFinalGate(F.Player,F.Failure)))
        { AddError(F.Failure.ToString()); return false; }
        const auto Bound = Bridge->Arrival->GetSequencePlayer()->GetBoundObjects(Bridge->Arrival->FindNamedBinding(TEXT("CatrunEndingPlayer")));
        TestTrue(TEXT("Only possessed pawn resolves"),Bound.Num()==1 && Bound[0]==F.Player);
        Bridge->Objectives->bFinalGateOpen = true;
        Bridge->Objectives->OnFinalGateOpening.Broadcast();
        Bridge->TickComponent(.01f,LEVELTICK_All,nullptr);
        auto* ArrivalPlayer = Bridge->Arrival->GetSequencePlayer();
        TestTrue(TEXT("Gate event actually plays E1"),ArrivalPlayer->IsPlaying());
        if (Scenario == 1)
        {
            FTransform Origin;
            TestTrue(TEXT("Actual entry defines arrival scene origin"),UCatrunEndingSequenceComponent::MakeArrivalOrigin(
                Bridge->ArrivalReferenceEntry,F.Player->GetActorTransform(),Origin));
            TestTrue(TEXT("First camera is adapted before first sequence picture"),
                F.ArrivalCamera->GetActorTransform().Equals(OriginalArrivalCamera*Origin,.001));
            TestTrue(TEXT("Choice box follows actual entry scene"),F.Leave->GetComponentTransform().Equals(OriginalLeaveBox*Origin,.001));
            TestTrue(TEXT("Runtime instance data is privately owned"),Bridge->Arrival->DefaultInstanceData != OriginalInstanceData);
            ArrivalPlayer->Stop();
            Bridge->TickComponent(.01f,LEVELTICK_All,nullptr);
            TestEqual(TEXT("Stopped playback is failure, never choice"),F.Flow->GetPhase(),ECatrunCinematicPhase::Idle);
            TestEqual(TEXT("Failure emitted once"),F.Observer->SequenceFailureCount,1);
        }
        else if (Scenario == 3)
        {
            // World travel may end all sequence actors before the director.
            // Their UObjects remain valid, but RestoreState on their torn-down
            // evaluation state asserted in the real Stage3 -> MainMenu run.
            for (auto* SequenceActor : {Bridge->Arrival.Get(), Bridge->LeaveOutcome.Get(), Bridge->StayOutcome.Get()})
            {
                SequenceActor->RouteEndPlay(EEndPlayReason::RemovedFromWorld);
                TestTrue(TEXT("Ended sequence player UObject can remain alive"),IsValid(SequenceActor->GetSequencePlayer()));
                TestFalse(TEXT("Ended sequence evaluation state is retired"),SequenceActor->GetSequencePlayer()->IsValid());
            }
            Bridge->EndPlay(EEndPlayReason::RemovedFromWorld);
            TestFalse(TEXT("Director ending after its sequence actors safely disarms"),Bridge->IsArmed());
            TestEqual(TEXT("World teardown releases ending flow"),F.Flow->GetPhase(),ECatrunCinematicPhase::Idle);
        }
        else
        {
            if (Scenario == 2) F.Player->GetMesh()->AnimScriptInstance = NewObject<UAnimInstance>(F.Player->GetMesh());
            for (int32 I=0; I<10 && ArrivalPlayer->IsPlaying(); ++I) ArrivalPlayer->Update(.05f);
            TestTrue(TEXT("Natural E1 end pauses actual sequence"),ArrivalPlayer->IsPaused());
            Bridge->TickComponent(.01f,LEVELTICK_All,nullptr);
            if (Scenario == 2)
            {
                TestEqual(TEXT("Unrestored animation refuses E2"),F.Flow->GetPhase(),ECatrunCinematicPhase::Idle);
                TestEqual(TEXT("Animation ownership failure emitted"),F.Observer->SequenceFailureCount,1);
            }
            else
            {
                TestEqual(TEXT("Natural completion enters choice"),F.Flow->GetPhase(),ECatrunCinematicPhase::Choice);
                TestFalse(TEXT("E2 restores movement input"),F.PC->IsMoveInputIgnored());
                F.Select(ECatrunEnding::Leave); Bridge->TickComponent(.01f,LEVELTICK_All,nullptr);
                auto* OutcomePlayer = Bridge->LeaveOutcome->GetSequencePlayer();
                TestTrue(TEXT("Actual first-choice sequence starts"),OutcomePlayer->IsPlaying());
                TestFalse(TEXT("Other outcome never starts"),Bridge->StayOutcome->GetSequencePlayer()->IsPlaying());
                for (int32 I=0; I<10 && OutcomePlayer->IsPlaying(); ++I) OutcomePlayer->Update(.05f);
                Bridge->TickComponent(.01f,LEVELTICK_All,nullptr);
                TestEqual(TEXT("Natural outcome invokes real consumer boundary once"),F.Observer->EpilogueCount,1);
                TestEqual(TEXT("Outcome does not prematurely mark completion"),F.Flow->GetPhase(),ECatrunCinematicPhase::Epilogue);
            }
        }
        Bridge->Disarm();
        TestEqual(TEXT("Runtime binding copy restored"),Bridge->Arrival->BindingOverrides.Get(),OriginalOverrides);
        TestEqual(TEXT("Arrival instance data restored"),Bridge->Arrival->DefaultInstanceData.Get(),OriginalInstanceData);
        TestTrue(TEXT("Arrival camera placement restored"),F.ArrivalCamera->GetActorTransform().Equals(OriginalArrivalCamera,.001));
        TestTrue(TEXT("Choice box placement restored"),F.Leave->GetComponentTransform().Equals(OriginalLeaveBox,.001));
        TestEqual(TEXT("Sequence cleanup preserves original gameplay view"),F.PC->GetViewTarget(),static_cast<AActor*>(F.OriginalCamera));
        TestFalse(TEXT("No input leak"),F.PC->IsMoveInputIgnored() || F.PC->IsLookInputIgnored());
        TestFalse(TEXT("No AI suspension leak"),UCatrunPuzzleSuspension::IsSuspended(F.Flow));
        TestEqual(TEXT("No accidental epilogue on failure"),F.Observer->EpilogueCount,Scenario==0 ? 1 : 0);
        Bridge->DestroyComponent();
    }
    return true;
}
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCinematicArrivalBasisTest,"Catrun.LevelFlow.CinematicFlow.EntryRelativeSceneBasis",EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FCinematicArrivalBasisTest::RunTest(const FString&)
{
    const FTransform Reference(FRotator(0,-90,0),FVector(-250,-4150,26.2));
    for (const double Heading : {-120.,-90.,-60.})
    {
        const FTransform Actual(FRotator(0,Heading,0),FVector(120,-4220,28.2));
        FTransform Origin;
        TestTrue(TEXT("Planar unit actual entry accepted"),UCatrunEndingSequenceComponent::MakeArrivalOrigin(Reference,Actual,Origin));
        for (const FVector Local : {FVector::ZeroVector,FVector(100,0,0),FVector(0,300,80)})
            TestTrue(TEXT("Camera and character offsets retain their local relationship"),
                Origin.TransformPosition(Reference.TransformPosition(Local)).Equals(Actual.TransformPosition(Local),.001));
    }
    FTransform Origin;
    TestFalse(TEXT("Scaled scene cannot silently rescale the gameplay capsule"),UCatrunEndingSequenceComponent::MakeArrivalOrigin(
        Reference,FTransform(FRotator::ZeroRotator,FVector::ZeroVector,FVector(2)),Origin));
    TestFalse(TEXT("Tilted entry cannot tilt the whole hall scene"),UCatrunEndingSequenceComponent::MakeArrivalOrigin(
        Reference,FTransform(FRotator(10,0,0),FVector::ZeroVector),Origin));
    return true;
}
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCinematicEntryMotionTest,"Catrun.LevelFlow.CinematicFlow.LiveEntrySweepAndEndpoint",EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FCinematicEntryMotionTest::RunTest(const FString&)
{
    // Offset/scaled mesh and nonzero pivot: compare transformed points, rather
    // than duplicating the implementation's quaternion arithmetic.
    const FTransform Mesh(FRotator(0,-90,0),FVector(4,7,-24),FVector(2));
    const FTransform Step(FRotator(0,104,0),FVector(3,4,0),FVector(100));
    const FTransform Held(FQuat::Identity,FVector::ZeroVector,FVector(100));
    FTransform Delta;
    TestTrue(TEXT("Finite planar endpoint accepted"),FCatrunEndingEntryMotion::MakeActorDelta(Mesh,Step,Held,Delta));
    for (const FVector Point : {FVector::ZeroVector,FVector(1,0,0),FVector(0,1,1)})
        TestTrue(TEXT("Held pose after transfer matches the pre-transfer StepTurn point"),
            (Held*Mesh*Delta).TransformPosition(Point).Equals((Step*Mesh).TransformPosition(Point),.001));
    FTransform Tilted=Step; Tilted.SetRotation(FRotator(15,104,0).Quaternion());
    TestFalse(TEXT("Tilting the capsule is rejected"),FCatrunEndingEntryMotion::MakeActorDelta(Mesh,Tilted,Held,Delta));
    for (const bool Blocked : {false,true})
    {
        FCinematicFlowFixture F;
        auto* Floor=F.MakeBox(FVector(0,0,14));
        Floor->SetBoxExtent(FVector(2000,2000,10));
        Floor->SetCollisionResponseToAllChannels(ECR_Block);
        Floor->SetCollisionObjectType(ECC_WorldStatic);
        Floor->SetGenerateOverlapEvents(false);
        if (Blocked)
        {
            auto* Wall=F.MakeBox(FVector(70,0,70));
            Wall->SetBoxExtent(FVector(5,100,50));
            Wall->SetCollisionResponseToAllChannels(ECR_Block);
            Wall->SetGenerateOverlapEvents(false);
        }
        FCatrunEndingEntryMotion Motion;
        const FTransform SmallTurn(FRotator(0,90,0),FVector(3,4,0));
        if (!TestTrue(TEXT("Starts at supported actual player entry"),Motion.Begin(F.Player,100.,SmallTurn,FTransform::Identity,F.Failure)))
        { AddError(F.Failure.ToString()); return false; }
        if (!TestTrue(TEXT("Flow acquires movement"),F.Begin())) return false;
        const FVector Entry=F.Player->GetActorLocation();
        TestTrue(TEXT("First two seconds do not warp the player"),Motion.Advance(59,F.Failure));
        TestTrue(TEXT("Entry remains exact"),F.Player->GetActorLocation().Equals(Entry,.001));
        const bool Walked=Motion.Advance(120,F.Failure);
        if (Blocked)
        {
            TestFalse(TEXT("A wall blocks the walk"),Walked);
            TestTrue(TEXT("Blocked capsule never crosses wall"),F.Player->GetActorLocation().X<70);
            TestFalse(TEXT("Blocked walk never consumes turn"),Motion.HasConsumedEndpoint());
        }
        else
        {
            TestTrue(TEXT("Supported swept walk completes"),Walked);
            TestTrue(TEXT("Walk starts at actual entry, preserves heading and height"),
                F.Player->GetActorLocation().Equals(Entry+FVector(100,0,0),.01));
            TestFalse(TEXT("Embedded turn remains in the mesh until its boundary"),Motion.HasConsumedEndpoint());
            TestTrue(TEXT("Boundary transfers endpoint"),Motion.Advance(208,F.Failure));
            const FTransform Once=F.Player->GetActorTransform();
            TestTrue(TEXT("Duplicate evaluation is accepted without double transfer"),Motion.Advance(208,F.Failure));
            TestTrue(TEXT("Duplicate retains exact transform"),Once.Equals(F.Player->GetActorTransform(),.001));
            TestTrue(TEXT("Held animation preserves capsule endpoint"),Motion.Advance(599,F.Failure));
            TestTrue(TEXT("Held still retains endpoint"),Once.Equals(F.Player->GetActorTransform(),.001));
            TestFalse(TEXT("Backward seek cannot consume again"),Motion.Advance(207,F.Failure));
            F.Player->SetActorLocation(F.Player->GetActorLocation()+FVector(0,2,0));
            TestFalse(TEXT("Foreign displacement during held pose is detected"),Motion.Advance(599,F.Failure));
        }
        F.Flow->AbortEnding();
        TestFalse(TEXT("Flow abort restores control after staging"),F.PC->IsMoveInputIgnored());
    }
    return true;
}
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCinematicPresentationLifetimeTest,"Catrun.LevelFlow.CinematicFlow.PresentationLifetime",EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FCinematicPresentationLifetimeTest::RunTest(const FString&)
{
    FCinematicFlowFixture F;
    auto* Arrival = F.ArrivalCamera->GetCameraComponent();
    auto* Quarter = F.QuarterCamera->GetCameraComponent();
    Arrival->bConstrainAspectRatio = true;
    Quarter->bConstrainAspectRatio = false;
    auto* Shake = Cast<UCameraModifier_CameraShake>(F.PC->PlayerCameraManager->FindCameraModifierByClass(UCameraModifier_CameraShake::StaticClass()));
    if (!TestNotNull(TEXT("Player has camera-shake modifier"), Shake)) return false;
    Shake->EnableModifier();
    if (!TestTrue(TEXT("Ending starts"), F.Begin())) return false;
    TestFalse(TEXT("Camera bars cannot stack with ending mask"), bool(Arrival->bConstrainAspectRatio));
    TestTrue(TEXT("Active ending suppresses gate shake"), F.Flow->IsEndingCameraShakeSuppressed());
    if (!TestTrue(TEXT("Choice starts"), F.BeginChoice())) return false;
    TestTrue(TEXT("Choice retains shake suppression despite returning movement"), Shake->IsDisabled());
    TestFalse(TEXT("Choice camera remains unconstrained"), bool(Quarter->bConstrainAspectRatio));
    F.Select(ECatrunEnding::Stay);
    const int32 Id = F.Flow->GetPlaybackId();
    TestEqual(TEXT("Overlap selects outcome"), F.Flow->GetPhase(), ECatrunCinematicPhase::Outcome);
    TestTrue(TEXT("Outcome hands off"), F.Flow->OutcomePlaybackFinished(Id));
    TestTrue(TEXT("Epilogue retains presentation ownership"), Shake->IsDisabled());
    TestFalse(TEXT("Epilogue cannot restore camera bars early"), bool(Arrival->bConstrainAspectRatio));
    TestTrue(TEXT("Epilogue completes"), F.Flow->EpiloguePlaybackFinished(Id));
    TestTrue(TEXT("Complete retains suppression through pending menu travel"), Shake->IsDisabled());
    F.Flow->AbortEnding();
    TestTrue(TEXT("Cleanup restores original camera constraint"), bool(Arrival->bConstrainAspectRatio));
    TestFalse(TEXT("Cleanup preserves originally unconstrained camera"), bool(Quarter->bConstrainAspectRatio));
    TestFalse(TEXT("Cleanup restores previously enabled modifier"), Shake->IsDisabled());
    TestFalse(TEXT("Cleanup removes viewport mask"), F.Flow->HasEndingLetterbox());
    Shake->DisableModifier(true);
    if (!TestTrue(TEXT("Second ending starts with foreign disabled shake"), F.Begin())) return false;
    F.Flow->AbortEnding();
    TestTrue(TEXT("Cleanup never enables a previously disabled modifier"), Shake->IsDisabled());
    return true;
}
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunEndingSanctuaryTest,"Catrun.LevelFlow.CinematicFlow.SanctuaryBoundaryAndRestore",EAutomationTestFlags::EditorContext|EAutomationTestFlags::EngineFilter)
bool FCatrunEndingSanctuaryTest::RunTest(const FString&)
{
    FCinematicFlowFixture F;
    F.PC->SetViewTarget(F.Player);
    auto* Director=F.World->SpawnActor<ACatrunEndingDirector>();
    Director->SanctuaryVolume->SetWorldLocation(FVector(1000,0,50));
    Director->SanctuaryVolume->SetBoxExtent(FVector(100,100,150));
    F.Player->SetActorLocation(FVector(1000,0,50));
    TestFalse(TEXT("Unconfigured directors do not suppress Stage3 gameplay"),ACatrunEndingDirector::IsPlayerInSanctuary(F.Player));
    Director->bEnableSanctuary=true;
    TestTrue(TEXT("Inside room protects before any cinematic starts"),ACatrunEndingDirector::IsPlayerInSanctuary(F.Player));
    TestTrue(TEXT("Shared gameplay HUD rule hides minimap/status/notices"),UCatrunLevelFlowLibrary::ShouldHideGameplayHUD(F.Player));
    TestFalse(TEXT("Room protection never takes puzzle suspension"),UCatrunPuzzleSuspension::IsSuspended(F.Player));
    TestFalse(TEXT("Room protection leaves movement input enabled"),F.PC->IsMoveInputIgnored());
    TestTrue(TEXT("Path crossing room is rejected even with both endpoints outside"),ACatrunEndingDirector::DoesArmorPathEnterSanctuary(F.Player,FVector(700,0,50),FVector(1300,0,50),30));
    TestFalse(TEXT("Path outside room stays available"),ACatrunEndingDirector::DoesArmorPathEnterSanctuary(F.Player,FVector(700,250,50),FVector(1300,250,50),30));
    auto* Armor=F.World->SpawnActor<ACatrunArmor>(FVector(700,0,50),FRotator::ZeroRotator);
    auto* Movement=Armor->GetCharacterMovement();
    Movement->SetComponentTickEnabled(true);Movement->Velocity=FVector(300,0,0);
    Armor->bFollowingMark=true;Armor->bHasDestination=true;
    TestTrue(TEXT("An active pursuit is suppressed on room admission"),Armor->RefreshSanctuaryProtection());
    TestFalse(TEXT("Pursuit target is discarded"),Armor->IsFollowingMark()||Armor->HasDestination());
    TestFalse(TEXT("Movement component cannot coast into the room"),Movement->IsComponentTickEnabled());
    TestTrue(TEXT("Pursuit momentum is cleared"),Movement->Velocity.IsNearlyZero());
    F.Player->SetActorLocation(FVector(700,0,50));
    TestFalse(TEXT("Room exit restores HUD eligibility"),UCatrunLevelFlowLibrary::ShouldHideGameplayHUD(F.Player));
    TestFalse(TEXT("Room exit releases only sanctuary suppression"),Armor->RefreshSanctuaryProtection());
    TestTrue(TEXT("Originally enabled movement ticking restored"),Movement->IsComponentTickEnabled());
    Movement->SetComponentTickEnabled(false);
    F.Player->SetActorLocation(FVector(1000,0,50));Armor->RefreshSanctuaryProtection();
    F.Player->SetActorLocation(FVector(700,0,50));Armor->RefreshSanctuaryProtection();
    TestFalse(TEXT("Foreign disabled movement remains disabled"),Movement->IsComponentTickEnabled());
    if (!TestTrue(TEXT("Ending starts with sanctuary owner"),Director->Flow->BeginEnding(F.Player,F.ArrivalCamera,Director->Choice,F.Failure)))return false;
    TestTrue(TEXT("Ending keeps protection outside the physical room"),ACatrunEndingDirector::IsPlayerInSanctuary(F.Player));
    Director->Flow->AbortEnding();
    TestFalse(TEXT("Abort outside room releases protection"),ACatrunEndingDirector::IsPlayerInSanctuary(F.Player));
    F.Player->SetActorLocation(FVector(1000,0,50));
    TestTrue(TEXT("Abort never removes the room's own protection"),ACatrunEndingDirector::IsPlayerInSanctuary(F.Player));
    Director->Destroy();
    TestFalse(TEXT("Destroyed director cannot strand gameplay suppression"),ACatrunEndingDirector::IsPlayerInSanctuary(F.Player));
    return true;
}
#endif
