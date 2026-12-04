#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
#include "Interaction/CatrunStage3Objectives.h"
#include "Interaction/CatrunPuzzleRevealComponent.h"
#include "Interaction/CatrunPuzzleSuspension.h"
#include "CatrunStage3ObjectivesTestTypes.h"
#include "Components/CapsuleComponent.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "Camera/CameraActor.h"
#include "LevelFlow/CatrunLevelFlow.h"
#include "LevelFlow/CatrunProgressSave.h"
#include "LevelFlow/Tests/CatrunCheckpointTestBackend.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FStage3AllLocksTest, "Catrun.Stage3.AllThreeLocksRequired", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FStage3AllLocksTest::RunTest(const FString&)
{
    const auto Init = UWorld::InitializationValues().AllowAudioPlayback(false).CreatePhysicsScene(false).CreateNavigation(false).CreateAISystem(false);
    UWorld* World = UWorld::CreateWorld(EWorldType::Game, false, NAME_None, nullptr, true, ERHIFeatureLevel::Num, &Init);
    GEngine->CreateNewWorldContext(EWorldType::Game).SetCurrentWorld(World);
    auto* Objectives = World->SpawnActor<ACatrunStage3Objectives>();
    TestFalse(TEXT("An unwired objective never unlocks"), Objectives->AllReleased());
    Objectives->Devices.SetNum(3);
    for (int32 Mask = 0; Mask < 8; ++Mask)
    {
        for (int32 I = 0; I < 3; ++I) Objectives->Devices[I].bReleased = (Mask & (1 << I)) != 0;
        TestEqual(FString::Printf(TEXT("Release combination %d"), Mask), Objectives->AllReleased(), Mask == 7);
    }
    TestFalse(TEXT("Missing player cannot activate a device"), Objectives->TryRelease(0, nullptr));
    World->DestroyWorld(false);
    GEngine->DestroyWorldContext(World);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FStage3ClockTest, "Catrun.Stage3.FreshAttemptClock", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FStage3ClockTest::RunTest(const FString&)
{
    auto* Session = NewObject<UCatrunFlowSession>(NewObject<UGameInstance>());
    const FString Package(TEXT("/Game/Maps/Stage3"));
    const float Budget = GetDefault<UCatrunLevelFlowSettings>()->GetClockBudget(TEXT("Stage3"));
    Session->Arrive(Package);
    TestEqual(TEXT("Stage3 starts at its budget"), Session->GetRemainingSeconds(TEXT("Stage3")), Budget);
    Session->AdvanceClock(3.25f);
    TestEqual(TEXT("Stage3 countdown advances"), Session->GetRemainingSeconds(TEXT("Stage3")), Budget - 3.25f);
    Session->Arrive(Package);
    TestEqual(TEXT("Stage3 retry refills the timer"), Session->GetRemainingSeconds(TEXT("Stage3")), Budget);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FStage3CheckpointTest, "Catrun.Stage3.ChapterUnlockRoundTrip", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FStage3CheckpointTest::RunTest(const FString&)
{
    FCheckpointBackend Backend;
    Backend.bExists = false;
    auto* Session = NewObject<UCatrunFlowSession>(NewObject<UGameInstance>());
    Session->SetSaveBackendForTest(&Backend, FSimpleDelegate::CreateLambda([&Backend] { Backend.Drain(); }));
    const FString Package(TEXT("/Game/Maps/Stage3"));
    Session->AcceptTravel(Package, true, true, ECatrunArrivalRestart::Continue);
    Session->Arrive(Package);
    Session->SaveCurrentCheckpoint(Package);
    Backend.Drain();
    const auto* Save = UCatrunProgressSave::Decode(Backend.Bytes);
    if (!TestNotNull(TEXT("Stage3 chapter checkpoint decodes"), Save)) return false;
    TestEqual(TEXT("Continue points to Stage3"), Save->StageId, FName(TEXT("Stage3")));
    TestEqual(TEXT("Stage3 remains unlocked"), Save->HighestUnlockedStageId, FName(TEXT("Stage3")));
    return true;
}

namespace Stage3FinalGateTest
{
    constexpr float GateCurveTolerance = 1e-4f;

    UCatrunStage3ObjectivesTestObserver* ObserveOpening(ACatrunStage3Objectives* Objectives)
    {
        auto* Observer = NewObject<UCatrunStage3ObjectivesTestObserver>(Objectives->GetWorld());
        Objectives->OnFinalGateOpening.AddDynamic(Observer, &UCatrunStage3ObjectivesTestObserver::Opening);
        return Observer;
    }

    AActor* SpawnLeaf(UWorld* World, const FVector& Location)
    {
        AActor* Leaf = World->SpawnActor<AActor>();
        USceneComponent* Root = NewObject<USceneComponent>(Leaf, TEXT("Root"));
        Root->SetMobility(EComponentMobility::Movable);
        Leaf->SetRootComponent(Root);
        Root->RegisterComponent();
        Leaf->SetActorLocation(Location);
        return Leaf;
    }

    struct FRig
    {
        UWorld* World = nullptr;
        ACatrunStage3Objectives* Objectives = nullptr;
        AActor* Left = nullptr;
        AActor* Right = nullptr;
        FVector Start = FVector(100.f, 50.f, 0.f);

        FRig()
        {
            const auto Init = UWorld::InitializationValues().AllowAudioPlayback(false).CreatePhysicsScene(false).CreateNavigation(false).CreateAISystem(false);
            World = UWorld::CreateWorld(EWorldType::Game, false, NAME_None, nullptr, true, ERHIFeatureLevel::Num, &Init);
            GEngine->CreateNewWorldContext(EWorldType::Game).SetCurrentWorld(World);
            Left = SpawnLeaf(World, Start);
            Right = SpawnLeaf(World, Start);
            // Leaves must be assigned before BeginPlay, which records their start positions.
            Objectives = World->SpawnActorDeferred<ACatrunStage3Objectives>(ACatrunStage3Objectives::StaticClass(), FTransform::Identity);
            Objectives->FinalLeafLeft = Left;
            Objectives->FinalLeafRight = Right;
            Objectives->FinishSpawning(FTransform::Identity);
            if (!Objectives->HasActorBegunPlay()) Objectives->DispatchBeginPlay();
        }
        ~FRig()
        {
            World->DestroyWorld(false);
            GEngine->DestroyWorldContext(World);
        }
        float LeftOffset() const { return Start.X - Left->GetActorLocation().X; }
        float RightOffset() const { return Right->GetActorLocation().X - Start.X; }
    };
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FStage3FinalGateCurveTest, "Catrun.Stage3.FinalGateCurve", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FStage3FinalGateCurveTest::RunTest(const FString&)
{
    using T = ACatrunStage3Objectives;
    TestEqual(TEXT("Closed at start"), T::FinalGateOffsetAt(0.f), 0.f);
    TestEqual(TEXT("Still during the unlatch hold"), T::FinalGateOffsetAt(T::FinalGateHold), 0.f);
    TestEqual(TEXT("Fully open at 3.45 s"), T::FinalGateOffsetAt(T::FinalGateDuration), T::FinalGateTravel);
    TestEqual(TEXT("Stays open afterwards"), T::FinalGateOffsetAt(10.f), T::FinalGateTravel);
    float Previous = 0.f;
    bool bMonotonicOutward = true;
    for (int32 Ms = 0; Ms <= 3450; ++Ms)
    {
        const float Offset = T::FinalGateOffsetAt(Ms * .001f);
        if (Offset < 0.f || Offset + Stage3FinalGateTest::GateCurveTolerance < Previous || Offset > T::FinalGateTravel) bMonotonicOutward = false;
        Previous = Offset;
    }
    TestTrue(TEXT("Leaves only move outward (no seam overlap) and never overshoot"), bMonotonicOutward);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FStage3FinalGateTimingTest, "Catrun.Stage3.FinalGateReachesStopsAt345", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FStage3FinalGateTimingTest::RunTest(const FString&)
{
    Stage3FinalGateTest::FRig Rig;
    Rig.Objectives->bFinalGateOpen = true;
    constexpr float Dt = 1.f / 60.f;
    int32 Ticks = 0;
    while (Rig.Objectives->IsActorTickEnabled() && Ticks < 208)
    {
        Rig.Objectives->Tick(Dt);
        ++Ticks;
        if (Ticks == 206)
            TestTrue(TEXT("Not yet at the stops just before 3.45 s"), Rig.LeftOffset() < ACatrunStage3Objectives::FinalGateTravel);
    }
    TestFalse(TEXT("Tick disabled by tick 208"), Rig.Objectives->IsActorTickEnabled());
    TestTrue(TEXT("Reached the stops at 207 ticks (3.45 s) +/- 1"), Ticks >= 206 && Ticks <= 208);
    TestEqual(TEXT("Left leaf fully open"), Rig.LeftOffset(), ACatrunStage3Objectives::FinalGateTravel, .01f);
    TestEqual(TEXT("Right leaf fully open"), Rig.RightOffset(), ACatrunStage3Objectives::FinalGateTravel, .01f);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FStage3FinalGateIndependentTest, "Catrun.Stage3.FinalGateIgnoresCatStateAndSeat", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FStage3FinalGateIndependentTest::RunTest(const FString&)
{
    // No player pawn (GameplayAvailable == false, the same early-out as a Busy/hidden/input-blocked cat),
    // no released devices and no seated statue: an opening that has started must still finish on time.
    Stage3FinalGateTest::FRig Rig;
    Rig.Objectives->Devices.SetNum(3);
    Rig.Objectives->Puzzle = nullptr;
    Rig.Objectives->bFinalGateOpen = true;
    for (int32 I = 0; I < 10; ++I) Rig.Objectives->Tick(.1f);
    TestEqual(TEXT("Progress at 1.0 s follows the curve"), Rig.LeftOffset(), ACatrunStage3Objectives::FinalGateOffsetAt(1.f), .05f);
    TestTrue(TEXT("Still opening at 1.0 s"), Rig.Objectives->IsActorTickEnabled());
    for (int32 I = 0; I < 49; ++I) Rig.Objectives->Tick(.05f);
    TestFalse(TEXT("Finished at 3.45 s total"), Rig.Objectives->IsActorTickEnabled());
    TestEqual(TEXT("Left leaf fully open"), Rig.LeftOffset(), ACatrunStage3Objectives::FinalGateTravel, .01f);
    TestEqual(TEXT("Right leaf fully open"), Rig.RightOffset(), ACatrunStage3Objectives::FinalGateTravel, .01f);
    return true;
}
namespace Stage3FinalGateTest
{
    /** Final gate with a possessed cat, so the native reveal camera can take the screen. */
    struct FRevealRig
    {
        UWorld* World = nullptr;
        ACatrunStage3Objectives* Objectives = nullptr;
        AActor* Left = nullptr;
        AActor* Right = nullptr;
        ACharacter* Cat = nullptr;
        APlayerController* PC = nullptr;
        FVector Start = FVector(100.f, 50.f, 0.f);

        FRevealRig()
        {
            const auto Init = UWorld::InitializationValues().AllowAudioPlayback(false).CreatePhysicsScene(true).CreateNavigation(false).CreateAISystem(false);
            World = UWorld::CreateWorld(EWorldType::Game, false, NAME_None, nullptr, true, ERHIFeatureLevel::Num, &Init);
            GEngine->CreateNewWorldContext(EWorldType::Game).SetCurrentWorld(World);
            Left = SpawnLeaf(World, Start);
            Right = SpawnLeaf(World, Start);
            Cat = World->SpawnActor<ACharacter>();
            Cat->GetCapsuleComponent()->SetCapsuleSize(20, 26);
            Cat->SetActorLocation(Start + FVector(0, 320, 26));
            Cat->GetCharacterMovement()->SetMovementMode(MOVE_Walking);
            World->InitializeActorsForPlay(FURL());
            PC = World->SpawnActor<APlayerController>();
            PC->Possess(Cat); PC->SetViewTarget(Cat);
            Objectives = World->SpawnActorDeferred<ACatrunStage3Objectives>(ACatrunStage3Objectives::StaticClass(), FTransform::Identity);
            Objectives->FinalLeafLeft = Left;
            Objectives->FinalLeafRight = Right;
            Objectives->FinishSpawning(FTransform::Identity);
            if (!Objectives->HasActorBegunPlay()) Objectives->DispatchBeginPlay();
        }
        ~FRevealRig()
        {
            if (IsValid(Objectives) && !Objectives->HasAnyFlags(RF_BeginDestroyed | RF_FinishDestroyed)
                && IsValid(Objectives->FinalReveal)) Objectives->FinalReveal->CancelReveal();
            GEngine->DestroyWorldContext(World);
            World->DestroyWorld(false);
        }
        float LeftOffset() const { return Start.X - Left->GetActorLocation().X; }
    };
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FStage3FinalGateRevealTest, "Catrun.Stage3.FinalGateWaitsForRevealCameraThenReturns", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FStage3FinalGateRevealTest::RunTest(const FString&)
{
    using T = ACatrunStage3Objectives;
    Stage3FinalGateTest::FRevealRig Rig;
    auto* Observer = Stage3FinalGateTest::ObserveOpening(Rig.Objectives);
    auto* R = Rig.Objectives->FinalReveal.Get();
    if (!TestNotNull(TEXT("Final gate owns a native reveal"), R)) return false;
    TestTrue(TEXT("Lock bound covers travel, opening, hold and return"),
        R->MaximumLockTime >= T::FinalRevealTravel + T::FinalGateDuration + T::FinalRevealHoldAfterOpen + T::FinalRevealReturn && R->MaximumLockTime <= 15.f);
    Rig.Objectives->BeginFinalGate();
    TestTrue(TEXT("Final gate waits for the camera"), Rig.Objectives->bFinalRevealPending);
    TestEqual(TEXT("Camera travels first"), R->Phase, ECatrunPuzzleRevealPhase::ToGate);
    TestTrue(TEXT("Reveal is tagged as the final gate"), R->PuzzleId == T::FinalRevealId());
    TestFalse(TEXT("Presenter edge has not risen yet"), Rig.Objectives->bFinalGateOpen);
    TestEqual(TEXT("No opening notification while the camera is travelling"), Observer->Openings, 0);
    TestTrue(TEXT("Player movement is locked like D1/D2"), Rig.PC->IsMoveInputIgnored() && Rig.PC->IsLookInputIgnored());
    TestTrue(TEXT("Hostiles and exits are suspended"), UCatrunPuzzleSuspension::IsSuspended(Rig.Objectives));
    TestFalse(TEXT("Final gate pans without camera collision probes"), R->bProbeCameraCollision);
    const FVector CameraBefore = R->GetRevealCamera() ? R->GetRevealCamera()->GetActorLocation() : FVector::ZeroVector;
    for (int32 I = 0; I < 15; ++I) Rig.Objectives->Tick(.1f);
    TestEqual(TEXT("Leaves stay shut while the camera travels"), Rig.LeftOffset(), 0.f);
    TestFalse(TEXT("Still not open during travel"), Rig.Objectives->bFinalGateOpen);
    R->TickComponent(T::FinalRevealTravel + .01f, LEVELTICK_All, nullptr);
    TestEqual(TEXT("Camera arrived"), R->Phase, ECatrunPuzzleRevealPhase::Opening);
    if (R->GetRevealCamera())
        TestTrue(TEXT("Camera actually moved toward the gate"), FVector::Dist(R->GetRevealCamera()->GetActorLocation(), CameraBefore) > 10.f);
    constexpr float Dt = 1.f / 60.f;
    Rig.Objectives->Tick(Dt);
    TestTrue(TEXT("Opening starts on arrival"), Rig.Objectives->bFinalGateOpen && !Rig.Objectives->bFinalRevealPending);
    TestEqual(TEXT("Opening starts from the closed pose"), Rig.LeftOffset(), 0.f);
    TestEqual(TEXT("Camera arrival emits one opening notification"), Observer->Openings, 1);
    Rig.Objectives->BeginFinalGate();
    TestEqual(TEXT("A duplicate opening request does not notify again"), Observer->Openings, 1);
    for (int32 I = 0; I < 206; ++I) Rig.Objectives->Tick(Dt);
    TestTrue(TEXT("Not at the stops just before 3.45 s"), Rig.LeftOffset() < T::FinalGateTravel);
    Rig.Objectives->Tick(Dt);
    TestEqual(TEXT("The 3.45 s opening profile is unchanged"), Rig.LeftOffset(), T::FinalGateTravel, .01f);
    TestEqual(TEXT("Camera holds on the open gate"), R->Phase, ECatrunPuzzleRevealPhase::Opening);
    TestTrue(TEXT("Hold keeps ticking"), Rig.Objectives->IsActorTickEnabled());
    int32 HoldTicks = 0;
    while (Rig.Objectives->IsActorTickEnabled() && HoldTicks < 200) { Rig.Objectives->Tick(Dt); ++HoldTicks; }
    TestTrue(TEXT("Hold lasts about one second"), FMath::Abs(HoldTicks * Dt - T::FinalRevealHoldAfterOpen) <= 3.f * Dt);
    TestEqual(TEXT("Camera returns after the hold"), R->Phase, ECatrunPuzzleRevealPhase::Returning);
    TestTrue(TEXT("Input still locked during the return"), Rig.PC->IsMoveInputIgnored());
    R->TickComponent(T::FinalRevealReturn + .01f, LEVELTICK_All, nullptr);
    TestEqual(TEXT("Reveal finished"), R->Phase, ECatrunPuzzleRevealPhase::Inactive);
    TestFalse(TEXT("Controls return to the player"), Rig.PC->IsMoveInputIgnored() || Rig.PC->IsLookInputIgnored());
    TestFalse(TEXT("Suspension is released"), UCatrunPuzzleSuspension::IsSuspended(Rig.Objectives));
    TestTrue(TEXT("View is back on the cat"), Rig.PC->GetViewTarget() == Rig.Cat);
    TestTrue(TEXT("Gate stays open"), Rig.Objectives->bFinalGateOpen && FMath::IsNearlyEqual(Rig.LeftOffset(), T::FinalGateTravel, .01f));
    Rig.Objectives->BeginFinalGate();
    TestEqual(TEXT("Fully-open completion and later requests never emit a second opening"), Observer->Openings, 1);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FStage3FinalGateRevealFallbackTest, "Catrun.Stage3.FinalGateRevealFallbacks", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FStage3FinalGateRevealFallbackTest::RunTest(const FString&)
{
    using T = ACatrunStage3Objectives;
    {
        // Disabled presentation: open at once, never lock the player.
        Stage3FinalGateTest::FRevealRig Rig;
        auto* Observer = Stage3FinalGateTest::ObserveOpening(Rig.Objectives);
        Rig.Objectives->FinalReveal->bEnabled = false;
        Rig.Objectives->BeginFinalGate();
        TestTrue(TEXT("Disabled reveal opens immediately"), Rig.Objectives->bFinalGateOpen && !Rig.Objectives->bFinalRevealPending);
        TestEqual(TEXT("Disabled reveal still notifies once"), Observer->Openings, 1);
        TestFalse(TEXT("No input lock without a reveal"), Rig.PC->IsMoveInputIgnored());
        for (int32 I = 0; I < 40; ++I) Rig.Objectives->Tick(.1f);
        TestFalse(TEXT("No hold without a reveal"), Rig.Objectives->IsActorTickEnabled());
        TestEqual(TEXT("Fully open"), Rig.LeftOffset(), T::FinalGateTravel, .01f);
        Rig.Objectives->BeginFinalGate();
        TestEqual(TEXT("Disabled reveal never repeats its notification"), Observer->Openings, 1);
    }
    {
        // Reveal cancelled during travel (capture, stage end, external view): the gate still opens.
        Stage3FinalGateTest::FRevealRig Rig;
        auto* Observer = Stage3FinalGateTest::ObserveOpening(Rig.Objectives);
        Rig.Objectives->BeginFinalGate();
        TestTrue(TEXT("Pending before cancel"), Rig.Objectives->bFinalRevealPending);
        TestEqual(TEXT("Pending cancellation has not notified"), Observer->Openings, 0);
        Rig.Objectives->FinalReveal->CancelReveal();
        Rig.Objectives->Tick(.1f);
        TestTrue(TEXT("Cancelled travel falls back to opening"), Rig.Objectives->bFinalGateOpen && !Rig.Objectives->bFinalRevealPending);
        TestEqual(TEXT("Cancelled reveal notifies on the actual opening"), Observer->Openings, 1);
        TestFalse(TEXT("Cancel released input"), Rig.PC->IsMoveInputIgnored());
        for (int32 I = 0; I < 40; ++I) Rig.Objectives->Tick(.1f);
        TestFalse(TEXT("Finishes without waiting for a dead reveal"), Rig.Objectives->IsActorTickEnabled());
        Rig.Objectives->BeginFinalGate();
        TestEqual(TEXT("An open gate never starts a second reveal"), Rig.Objectives->FinalReveal->SessionId, 1);
        TestEqual(TEXT("Cancelled reveal never repeats its notification"), Observer->Openings, 1);
    }
    return true;
}
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FStage3FinalGateOpeningOwnershipTest, "Catrun.Stage3.FinalGateOpeningFallbackOwnership", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FStage3FinalGateOpeningOwnershipTest::RunTest(const FString&)
{
    {
        Stage3FinalGateTest::FRevealRig Rig;
        auto* Observer = Stage3FinalGateTest::ObserveOpening(Rig.Objectives);
        auto* Guard = UCatrunPuzzleSuspension::Get(Rig.Objectives);
        UObject* OtherOwner = NewObject<UCatrunStage3ObjectivesTestObserver>(Rig.World);
        if (!TestTrue(TEXT("Another presentation acquires suspension"), Guard && Guard->Acquire(OtherOwner))) return false;
        Rig.Objectives->BeginFinalGate();
        TestEqual(TEXT("Contended reveal still emits the opening once"), Observer->Openings, 1);
        TestFalse(TEXT("Contended reveal never owns input"), Rig.PC->IsMoveInputIgnored() || Rig.PC->IsLookInputIgnored());
        TestEqual(TEXT("Contended reveal leaves the current view alone"), Rig.PC->GetViewTarget(), static_cast<AActor*>(Rig.Cat));
        Rig.Objectives->Tick(ACatrunStage3Objectives::FinalGateDuration);
        Rig.Objectives->BeginFinalGate();
        TestEqual(TEXT("Contended fallback completes the original gate motion"), Rig.LeftOffset(), ACatrunStage3Objectives::FinalGateTravel, .01f);
        TestEqual(TEXT("Contended fallback never repeats notification"), Observer->Openings, 1);
        TestTrue(TEXT("The other presentation still owns suspension"), UCatrunPuzzleSuspension::IsSuspended(Rig.Objectives));
        Guard->Release(OtherOwner);
        TestFalse(TEXT("The actual owner can still release suspension"), UCatrunPuzzleSuspension::IsSuspended(Rig.Objectives));
    }
    {
        Stage3FinalGateTest::FRevealRig Rig;
        auto* Observer = Stage3FinalGateTest::ObserveOpening(Rig.Objectives);
        Rig.Objectives->BeginFinalGate();
        auto* Reveal = Rig.Objectives->FinalReveal.Get();
        Reveal->TickComponent(Reveal->MaximumLockTime + .01f, LEVELTICK_All, nullptr);
        TestEqual(TEXT("Timed-out reveal is inactive"), Reveal->Phase, ECatrunPuzzleRevealPhase::Inactive);
        TestEqual(TEXT("Timeout alone is not a gate opening"), Observer->Openings, 0);
        Rig.Objectives->Tick(.1f);
        TestEqual(TEXT("Timeout fallback emits the actual opening once"), Observer->Openings, 1);
        TestFalse(TEXT("Timeout releases only the original reveal's input"), Rig.PC->IsMoveInputIgnored() || Rig.PC->IsLookInputIgnored());
        TestFalse(TEXT("Timeout releases the original reveal's suspension"), UCatrunPuzzleSuspension::IsSuspended(Rig.Objectives));
    }
    {
        Stage3FinalGateTest::FRig Rig; // No player exists: camera acquisition fails.
        auto* Observer = Stage3FinalGateTest::ObserveOpening(Rig.Objectives);
        Rig.Objectives->FinalLeafRight = nullptr;
        Rig.Objectives->BeginFinalGate();
        TestEqual(TEXT("Missing gate wiring does not announce an opening"), Observer->Openings, 0);
        Rig.Objectives->FinalLeafRight = Rig.Right;
        Rig.Objectives->BeginFinalGate();
        Rig.Objectives->BeginFinalGate();
        TestEqual(TEXT("Unavailable player/camera fallback emits once after valid wiring"), Observer->Openings, 1);
    }
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FStage3FinalGateOpeningReentryTest, "Catrun.Stage3.FinalGateOpeningNotificationIsReentrantSafe", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FStage3FinalGateOpeningReentryTest::RunTest(const FString&)
{
    for (bool bUseReveal : {false, true})
    {
        Stage3FinalGateTest::FRevealRig Rig;
        Rig.Objectives->FinalReveal->bEnabled = bUseReveal;
        auto* Observer = Stage3FinalGateTest::ObserveOpening(Rig.Objectives);
        Rig.Objectives->FinalReveal->OnPhaseChanged.AddDynamic(Observer, &UCatrunStage3ObjectivesTestObserver::RevealPhase);
        Observer->DuringRevealPhase = [&](ECatrunPuzzleRevealPhase Phase)
        {
            if (Phase != ECatrunPuzzleRevealPhase::ToGate) return;
            Rig.Objectives->BeginFinalGate();
            Rig.Objectives->BeginFinalGate();
            TestFalse(TEXT("Reentrant ToGate requests cannot open the gate before camera arrival"), Rig.Objectives->bFinalGateOpen);
            TestEqual(TEXT("Reentrant ToGate requests cannot emit an early opening"), Observer->Openings, 0);
        };
        Observer->DuringOpening = [&]()
        {
            TestTrue(TEXT("Opening callback sees the committed open edge"), Rig.Objectives->bFinalGateOpen);
            TestFalse(TEXT("Opening callback never sees a pending reveal"), Rig.Objectives->bFinalRevealPending);
            TestEqual(TEXT("Opening is announced before leaf travel, not at fully open"), Rig.LeftOffset(), 0.f);
            Rig.Objectives->BeginFinalGate();
            Rig.Objectives->Tick(100.f);
            TestEqual(TEXT("Reentrant Tick cannot consume gate time during notification"), Rig.LeftOffset(), 0.f);
            TestEqual(TEXT("Reentrant Begin cannot emit a second opening"), Observer->Openings, 1);
            TestEqual(TEXT("Notification does not change the reveal's input ownership"), Rig.PC->IsMoveInputIgnored(), bUseReveal);
            TestEqual(TEXT("Notification does not change suspension ownership"), UCatrunPuzzleSuspension::IsSuspended(Rig.Objectives), bUseReveal);
        };
        Rig.Objectives->BeginFinalGate();
        if (bUseReveal)
        {
            Rig.Objectives->BeginFinalGate();
            TestEqual(TEXT("Duplicate requests while travelling do not announce an opening"), Observer->Openings, 0);
            Rig.Objectives->FinalReveal->TickComponent(ACatrunStage3Objectives::FinalRevealTravel + .01f, LEVELTICK_All, nullptr);
            Rig.Objectives->Tick(.1f);
        }
        TestEqual(TEXT("Each actual opening invokes the reflected receiver once"), Observer->Openings, 1);
        Rig.Objectives->Tick(ACatrunStage3Objectives::FinalGateHold);
        TestEqual(TEXT("The original unlatch hold remains intact"), Rig.LeftOffset(), 0.f);
        Rig.Objectives->Tick(.65f);
        TestEqual(TEXT("Gate time advances normally after the callback returns"), Rig.LeftOffset(), ACatrunStage3Objectives::FinalGateOffsetAt(1.f), .01f);
        Observer->DuringOpening = {};
        Observer->DuringRevealPhase = {};
    }
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FStage3FinalGateOpeningLifetimeTest, "Catrun.Stage3.FinalGateOpeningCallbackMayEndOwnerOrLeaf", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FStage3FinalGateOpeningLifetimeTest::RunTest(const FString&)
{
    for (bool bUseReveal : {false, true}) for (int32 EndMode = 0; EndMode < 3; ++EndMode)
    {
        Stage3FinalGateTest::FRevealRig Rig;
        Rig.Objectives->FinalReveal->bEnabled = bUseReveal;
        auto* Observer = Stage3FinalGateTest::ObserveOpening(Rig.Objectives);
        Observer->DuringOpening = [&]()
        {
            // Any native gate write after the callback would overwrite these sentinel poses,
            // even in the reveal path whose first opening advance has DeltaSeconds == 0.
            Rig.Left->SetActorLocation(Rig.Start - FVector(11.f, 0.f, 0.f));
            Rig.Right->SetActorLocation(Rig.Start + FVector(13.f, 0.f, 0.f));
            if (EndMode == 2) TestTrue(TEXT("Opening callback destroys a leaf"), Rig.Left->Destroy());
            else
            {
                TestTrue(TEXT("Opening callback destroys its owner"), Rig.Objectives->Destroy());
                if (EndMode == 1) Rig.Objectives->ConditionalBeginDestroy();
            }
        };
        if (bUseReveal)
        {
            Rig.Objectives->BeginFinalGate();
            Rig.Objectives->FinalReveal->TickComponent(ACatrunStage3Objectives::FinalRevealTravel + .01f, LEVELTICK_All, nullptr);
            Rig.Objectives->Tick(.5f);
        }
        else
        {
            // Exercise the caller that normally advances the gate again in the same gameplay Tick.
            // This is a seated-puzzle fixture; no bypass of the objective's admission checks.
            Rig.Objectives->Devices.SetNum(3);
            for (auto& Device : Rig.Objectives->Devices) Device.bReleased = true;
            auto* Puzzle = Rig.World->SpawnActor<ACatrunStatuePuzzle>();
            Puzzle->InitializePuzzle();
            auto& Link = Puzzle->Links.AddDefaulted_GetRef();
            Link.PuzzleId = Rig.Objectives->LockedPuzzleId;
            Link.bPressed = true;
            Rig.Objectives->Puzzle = Puzzle;
            Rig.Cat->GetCharacterMovement()->SetMovementMode(MOVE_Walking);
            TestTrue(TEXT("Gameplay opening fixture has all releases and the seated puzzle"),
                Rig.Objectives->AllReleased() && Puzzle->IsPuzzleSeated(Rig.Objectives->LockedPuzzleId));
            Rig.Objectives->Tick(.5f);
        }
        TestEqual(TEXT("Destructive opening callback ran exactly once"), Observer->Openings, 1);
        TestEqual(TEXT("No post-callback gate write changes the surviving right leaf"), Rig.Right->GetActorLocation().X - Rig.Start.X, 13., .01);
        if (EndMode != 2) TestEqual(TEXT("Ended owner never advances the left leaf"), Rig.LeftOffset(), 11.f, .01f);
        if (EndMode == 1) TestTrue(TEXT("BeginDestroy was reached inside the opening callback"), Rig.Objectives->HasAnyFlags(RF_BeginDestroyed));
        Rig.Objectives->BeginFinalGate();
        Rig.Objectives->Tick(1.f);
        TestEqual(TEXT("Later stale calls do not announce another opening"), Observer->Openings, 1);
        TestEqual(TEXT("Later stale calls leave the surviving leaf untouched"), Rig.Right->GetActorLocation().X - Rig.Start.X, 13., .01);
        Observer->DuringOpening = {};
    }
    return true;
}
#endif
