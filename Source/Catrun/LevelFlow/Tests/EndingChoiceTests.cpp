#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
#include "CatrunEndingChoiceTestTypes.h"
#include "CatrunCheckpointTestBackend.h"
#include "Interaction/CatrunBasketInteractionComponent.h"
#include "Components/BoxComponent.h"
#include "Components/CapsuleComponent.h"
#include "Components/SphereComponent.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/LocalPlayer.h"
#include "Engine/ScopedMovementUpdate.h"
#include "Engine/World.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/WorldSettings.h"
#include "PhysicsEngine/BodyInstance.h"

namespace
{
    struct FEndingChoiceFixture
    {
        UWorld* World;
        AActor* Director;
        ACharacter* Player;
        APlayerController* PC;
        UBoxComponent* Leave;
        UBoxComponent* Stay;
        UCatrunEndingChoiceComponent* Choice;
        UCatrunEndingChoiceTestObserver* Observer;
        const FVector Outside = FVector(0, 0, 50);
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
            Box->RegisterComponent();
            Actor->SetActorLocation(Location);
            return Box;
        }

        FEndingChoiceFixture()
        {
            const auto Init = UWorld::InitializationValues().AllowAudioPlayback(false).CreatePhysicsScene(true)
                .CreateNavigation(false).CreateAISystem(false);
            World = UWorld::CreateWorld(EWorldType::Game, false, NAME_None, nullptr, true, ERHIFeatureLevel::Num, &Init);
            GEngine->CreateNewWorldContext(EWorldType::Game).SetCurrentWorld(World);
            World->InitializeActorsForPlay(FURL());
            Player = World->SpawnActor<ACharacter>();
            Player->GetCapsuleComponent()->SetCapsuleSize(20, 24);
            Player->GetCapsuleComponent()->SetGenerateOverlapEvents(true);
            Player->SetActorLocation(Outside);
            Player->GetCharacterMovement()->DisableMovement();
            PC = World->SpawnActor<APlayerController>();
            PC->SetPlayer(NewObject<ULocalPlayer>(GEngine));
            PC->Possess(Player);
            Leave = MakeBox(FVector(300, 0, 50));
            Stay = MakeBox(FVector(-300, 0, 50));
            Director = World->SpawnActor<AActor>();
            Choice = NewObject<UCatrunEndingChoiceComponent>(Director);
            Choice->RegisterComponent();
            Observer = NewObject<UCatrunEndingChoiceTestObserver>(Director);
            Choice->OnChoiceSelected.AddDynamic(Observer, &UCatrunEndingChoiceTestObserver::Chosen);
            World->GetWorldSettings()->NotifyBeginPlay();
        }

        bool Begin() { return Choice->BeginChoice(Player, Leave, Stay, Failure); }

        void MovePlayer(FVector Location)
        {
            Player->SetActorLocation(Location);
            Player->GetCapsuleComponent()->UpdateOverlaps();
        }

        ~FEndingChoiceFixture()
        {
            World->EndPlay(EEndPlayReason::Quit);
            GEngine->DestroyWorldContext(World);
            World->DestroyWorld(false);
        }
    };
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunEndingChoiceAdmissionTest, "Catrun.LevelFlow.EndingChoice.ExplicitActivationAndValidation", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunEndingChoiceAdmissionTest::RunTest(const FString&)
{
    FEndingChoiceFixture F;
    TestFalse(TEXT("Choice never ticks"), F.Choice->PrimaryComponentTick.bCanEverTick);
    TestFalse(TEXT("No automatic choice activation"), F.Choice->IsChoiceActive());
    F.MovePlayer(F.Leave->GetComponentLocation());
    TestTrue(TEXT("Inactive test reaches a real registered overlap"), F.Leave->IsOverlappingComponent(F.Player->GetCapsuleComponent()));
    TestEqual(TEXT("Overlap before E1 activation does nothing"), F.Observer->Choices, 0);
    F.MovePlayer(F.Outside);
    TestFalse(TEXT("Null player is rejected"), F.Choice->BeginChoice(nullptr, F.Leave, F.Stay, F.Failure));
    TestFalse(TEXT("Same box cannot represent both choices"), F.Choice->BeginChoice(F.Player, F.Leave, F.Leave, F.Failure));
    auto* Unregistered = NewObject<UBoxComponent>(F.Director);
    TestFalse(TEXT("Unregistered volume is rejected"), F.Choice->BeginChoice(F.Player, Unregistered, F.Stay, F.Failure));
    auto* NotPlayer = F.World->SpawnActor<ACharacter>();
    TestFalse(TEXT("Unpossessed pawn is rejected"), F.Choice->BeginChoice(NotPlayer, F.Leave, F.Stay, F.Failure));
    F.Leave->SetGenerateOverlapEvents(false);
    TestFalse(TEXT("Volume with overlap generation off is rejected"), F.Begin());
    F.Leave->SetGenerateOverlapEvents(true);
    F.Leave->SetCollisionResponseToChannel(ECC_Pawn, ECR_Ignore);
    TestFalse(TEXT("Ignored player channel is rejected"), F.Begin());
    F.Leave->SetCollisionResponseToChannel(ECC_Pawn, ECR_Overlap);
    F.Player->GetCapsuleComponent()->SetGenerateOverlapEvents(false);
    TestFalse(TEXT("Player with overlap generation off is rejected"), F.Begin());
    F.Player->GetCapsuleComponent()->SetGenerateOverlapEvents(true);
    if (!TestTrue(TEXT("Valid configuration arms the choice"), F.Begin())) return false;
    TestFalse(TEXT("Repeated activation cannot replace an active choice"), F.Begin());
    TestTrue(TEXT("Rejected duplicate leaves original choice armed"), F.Choice->IsChoiceActive());
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunEndingChoiceFirstEntryTest, "Catrun.LevelFlow.EndingChoice.FirstPlayerEntryWinsOnce", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunEndingChoiceFirstEntryTest::RunTest(const FString&)
{
    for (ECatrunEnding Expected : {ECatrunEnding::Leave, ECatrunEnding::Stay})
    {
        FEndingChoiceFixture F;
        if (!TestTrue(TEXT("Valid E1 completion arms E2"), F.Begin())) return false;
        auto* NonPlayer = F.MakeBox(F.Outside + FVector(0, 400, 0));
        NonPlayer->SetCollisionObjectType(ECC_Pawn);
        NonPlayer->SetCollisionResponseToChannel(ECC_WorldDynamic, ECR_Overlap);
        NonPlayer->GetOwner()->SetActorLocation(F.Leave->GetComponentLocation());
        NonPlayer->UpdateOverlaps();
        TestTrue(TEXT("Non-player really overlaps A"), F.Leave->IsOverlappingComponent(NonPlayer));
        TestEqual(TEXT("Non-player entry is ignored"), F.Observer->Choices, 0);
        UBoxComponent* First = Expected == ECatrunEnding::Leave ? F.Leave : F.Stay;
        UBoxComponent* Second = First == F.Leave ? F.Stay : F.Leave;
        F.MovePlayer(First->GetComponentLocation());
        TestTrue(TEXT("Actual player body overlaps the selected box"), First->IsOverlappingComponent(F.Player->GetCapsuleComponent()));
        TestEqual(TEXT("First real entry emits one result"), F.Observer->Choices, 1);
        TestEqual(TEXT("Correct A/B result"), F.Observer->LastEnding, Expected);
        TestEqual(TEXT("Result is queryable after disarming"), F.Choice->GetSelectedEnding(), Expected);
        TestFalse(TEXT("Both choices are disarmed"), F.Choice->IsChoiceActive());
        TestFalse(TEXT("A overlap listener removed"), F.Leave->OnComponentBeginOverlap.IsBound());
        TestFalse(TEXT("B overlap listener removed"), F.Stay->OnComponentBeginOverlap.IsBound());
        F.MovePlayer(Second->GetComponentLocation());
        F.MovePlayer(F.Outside);
        F.MovePlayer(First->GetComponentLocation());
        TestEqual(TEXT("Other choice and re-entry cannot duplicate selection"), F.Observer->Choices, 1);
    }
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunEndingChoiceInitialOverlapTest, "Catrun.LevelFlow.EndingChoice.RejectsInitialOverlap", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunEndingChoiceInitialOverlapTest::RunTest(const FString&)
{
    FEndingChoiceFixture F;
    for (UBoxComponent* Box : {F.Leave, F.Stay})
    {
        F.MovePlayer(Box->GetComponentLocation());
        TestFalse(TEXT("Initial overlap cannot infer an ending"), F.Begin());
        TestFalse(TEXT("Rejected choice stays unarmed"), F.Choice->IsChoiceActive());
        TestEqual(TEXT("Rejected choice emits no event"), F.Observer->Choices, 0);
        TestFalse(TEXT("Rejected choice retains no A listener"), F.Leave->OnComponentBeginOverlap.IsBound());
        TestFalse(TEXT("Rejected choice retains no B listener"), F.Stay->OnComponentBeginOverlap.IsBound());
    }
    F.MovePlayer(F.Outside);
    // Move the box without refreshing its overlap cache. The direct pair query must still reject.
    {
        FScopedMovementUpdate Deferred(F.Leave, EScopedUpdate::DeferredUpdates);
        F.Leave->SetWorldLocation(F.Outside, false, nullptr, ETeleportType::TeleportPhysics);
        TestFalse(TEXT("The scoped move has not refreshed overlap cache"), F.Leave->IsOverlappingComponent(F.Player->GetCapsuleComponent()));
        TestFalse(TEXT("The scoped move has not propagated the new box pose to physics"),
            F.Leave->GetBodyInstance()->GetUnrealWorldTransform().GetLocation().Equals(F.Leave->GetComponentLocation()));
        TestFalse(TEXT("Direct pair query rejects stale-cache initial overlap"), F.Begin());
        TestEqual(TEXT("Initial-pair query emits no choice inside the scope"), F.Observer->Choices, 0);
        TestFalse(TEXT("Rejected deferred choice has no A listener"), F.Leave->OnComponentBeginOverlap.IsBound());
        TestFalse(TEXT("Rejected deferred choice has no B listener"), F.Stay->OnComponentBeginOverlap.IsBound());
    }
    TestEqual(TEXT("Deferred overlap delivery after rejection emits no choice"), F.Observer->Choices, 0);
    F.Leave->SetWorldLocation(FVector(300, 0, 50));
    {
        FScopedMovementUpdate DeferredPlayer(F.Player->GetCapsuleComponent(), EScopedUpdate::DeferredUpdates);
        F.Player->SetActorLocation(F.Leave->GetComponentLocation());
        TestFalse(TEXT("Deferred player root still has an empty overlap cache"), F.Leave->IsOverlappingComponent(F.Player->GetCapsuleComponent()));
        TestFalse(TEXT("Deferred player root physics is still at the old pose"),
            F.Player->GetCapsuleComponent()->GetBodyInstance()->GetUnrealWorldTransform().GetLocation().Equals(F.Player->GetActorLocation()));
        TestFalse(TEXT("Current player root pose also rejects initial overlap"), F.Begin());
    }
    F.MovePlayer(F.Outside);
    {
        FScopedMovementUpdate DeferredPlayer(F.Player->GetCapsuleComponent(), EScopedUpdate::DeferredUpdates);
        FScopedMovementUpdate DeferredBox(F.Leave, EScopedUpdate::DeferredUpdates);
        const FVector SharedNewLocation(900, 150, 50);
        F.Leave->SetWorldLocation(SharedNewLocation);
        F.Player->SetActorLocation(SharedNewLocation);
        TestFalse(TEXT("Both deferred shapes still have an empty overlap cache"), F.Leave->IsOverlappingComponent(F.Player->GetCapsuleComponent()));
        TestFalse(TEXT("Two current poses are used when both physics poses are stale"), F.Begin());
    }
    TestEqual(TEXT("All deferred rejections leave E2 inactive"), F.Observer->Choices, 0);
    F.Leave->SetWorldLocation(FVector(300, 0, 50));
    F.MovePlayer(F.Outside);
    if (!TestTrue(TEXT("Explicit retry outside both boxes works"), F.Begin())) return false;
    F.MovePlayer(F.Stay->GetComponentLocation());
    TestEqual(TEXT("Fresh entry after explicit retry chooses B"), F.Observer->LastEnding, ECatrunEnding::Stay);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunEndingChoiceDeferredExitTest, "Catrun.LevelFlow.EndingChoice.DeferredExitUsesCurrentGeometry", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunEndingChoiceDeferredExitTest::RunTest(const FString&)
{
    for (bool bMovePlayer : {true, false})
    {
        FEndingChoiceFixture F;
        F.MovePlayer(F.Leave->GetComponentLocation());
        auto* Body = F.Player->GetCapsuleComponent();
        if (!TestTrue(TEXT("Fixture starts with a real cached A overlap"), F.Leave->IsOverlappingComponent(Body))) return false;
        USceneComponent* Moving = bMovePlayer ? static_cast<USceneComponent*>(Body) : static_cast<USceneComponent*>(F.Leave);
        {
            FScopedMovementUpdate Deferred(Moving, EScopedUpdate::DeferredUpdates);
            if (bMovePlayer) F.Player->SetActorLocation(F.Outside);
            else F.Leave->SetWorldLocation(FVector(900, 0, 50));
            if (!TestTrue(TEXT("Deferred exit retains the previous positive overlap cache"), F.Leave->IsOverlappingComponent(Body))) return false;
            TestTrue(TEXT("Current component poses are separated from A"),
                FVector::Dist(Body->GetComponentLocation(), F.Leave->GetComponentLocation()) > 200.f);
            if (!TestTrue(bMovePlayer ? TEXT("Player moved outside can begin before overlap refresh")
                : TEXT("Box moved away can begin before overlap refresh"), F.Begin())) return false;
            TestTrue(TEXT("Choice is armed while the exit is deferred"), F.Choice->IsChoiceActive());
            TestEqual(TEXT("Old overlap cannot infer a selection at activation"), F.Observer->Choices, 0);
        }
        TestFalse(TEXT("Scope completion clears the old A overlap"), F.Leave->IsOverlappingComponent(Body));
        TestTrue(TEXT("Deferred exit leaves the choice armed"), F.Choice->IsChoiceActive());
        TestEqual(TEXT("Delivering the deferred exit emits no selection"), F.Observer->Choices, 0);
        F.MovePlayer(F.Stay->GetComponentLocation());
        TestTrue(TEXT("Player actually enters B after activation"), F.Stay->IsOverlappingComponent(Body));
        TestEqual(TEXT("First subsequent entry emits exactly one selection"), F.Observer->Choices, 1);
        TestEqual(TEXT("B wins instead of the stale A overlap"), F.Observer->LastEnding, ECatrunEnding::Stay);
        TestFalse(TEXT("Selection disarms both choices"), F.Choice->IsChoiceActive());
        F.MovePlayer(F.Outside);
        F.MovePlayer(F.Leave->GetComponentLocation());
        TestEqual(TEXT("Later A entry cannot emit a second selection"), F.Observer->Choices, 1);
    }
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunEndingChoiceCurrentGeometryTest, "Catrun.LevelFlow.EndingChoice.RotatedScaledInitialGeometry", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunEndingChoiceCurrentGeometryTest::RunTest(const FString&)
{
    for (int32 ShapeKind = 0; ShapeKind < 3; ++ShapeKind)
    {
        FEndingChoiceFixture F;
        auto* Pawn = F.World->SpawnActor<APawn>();
        UShapeComponent* Root = nullptr;
        if (ShapeKind == 0)
        {
            auto* Capsule = NewObject<UCapsuleComponent>(Pawn);
            Capsule->SetCapsuleSize(20, 50);
            Root = Capsule;
        }
        else if (ShapeKind == 1)
        {
            auto* Sphere = NewObject<USphereComponent>(Pawn);
            Sphere->SetSphereRadius(20);
            Root = Sphere;
        }
        else
        {
            auto* Box = NewObject<UBoxComponent>(Pawn);
            Box->SetBoxExtent(FVector(18, 12, 25));
            Root = Box;
        }
        Pawn->SetRootComponent(Root);
        Root->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
        Root->SetCollisionObjectType(ECC_Pawn);
        Root->SetCollisionResponseToAllChannels(ECR_Overlap);
        Root->SetGenerateOverlapEvents(true);
        Root->SetWorldScale3D(FVector(1.25));
        Root->RegisterComponent();
        Pawn->SetActorLocation(FVector(0, 600, 50));
        F.PC->Possess(Pawn);
        F.Leave->SetWorldRotation(FRotator(0, 35, 0));
        F.Leave->SetWorldScale3D(FVector(2, .5, 1.25));
        const FQuat Rotation = F.Leave->GetComponentQuat();
        // Capsule/sphere: each corner-axis gap is smaller than radius 25, but the true
        // corner distance sqrt(20^2+20^2) is larger. Expanded bounds must not reject it.
        const FVector SeparatedLocal = ShapeKind < 2 ? FVector(140, 50, 0) : FVector(180, 90, 0);
        Root->SetWorldRotation(ShapeKind == 2 ? FRotator(0, -22, 0) : FRotator::ZeroRotator);
        {
            FScopedMovementUpdate Deferred(Root, EScopedUpdate::DeferredUpdates);
            Pawn->SetActorLocation(F.Leave->GetComponentLocation() + Rotation.RotateVector(SeparatedLocal));
            TestFalse(TEXT("Deferred separated root has no cached overlap"), F.Leave->IsOverlappingComponent(Root));
            TestTrue(TEXT("Exact rotated geometry accepts a genuinely separated deferred root"),
                F.Choice->BeginChoice(Pawn, F.Leave, F.Stay, F.Failure));
            F.Choice->AbortChoice();
        }
        TestFalse(TEXT("Engine collision agrees that the rotated corner is separated"), F.Leave->IsOverlappingComponent(Root));
        {
            FScopedMovementUpdate Deferred(Root, EScopedUpdate::DeferredUpdates);
            Pawn->SetActorLocation(F.Leave->GetComponentLocation());
            TestFalse(TEXT("Deferred overlapping root still has no cached overlap"), F.Leave->IsOverlappingComponent(Root));
            TestFalse(TEXT("Current scaled root geometry rejects initial overlap for every supported shape"),
                F.Choice->BeginChoice(Pawn, F.Leave, F.Stay, F.Failure));
        }
        TestTrue(TEXT("Engine collision agrees with current-pose initial overlap"), F.Leave->IsOverlappingComponent(Root));
        TestEqual(TEXT("Geometric admission checks never emit a choice"), F.Observer->Choices, 0);
    }
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunEndingChoiceBodyTest, "Catrun.LevelFlow.EndingChoice.OnlyPlayerBodyQualifies", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunEndingChoiceBodyTest::RunTest(const FString&)
{
    FEndingChoiceFixture F;
    auto* Auxiliary = NewObject<USphereComponent>(F.Player);
    Auxiliary->SetupAttachment(F.Player->GetCapsuleComponent());
    Auxiliary->SetSphereRadius(10);
    Auxiliary->SetCollisionProfileName(TEXT("OverlapAllDynamic"));
    Auxiliary->SetCollisionObjectType(ECC_Pawn);
    Auxiliary->SetGenerateOverlapEvents(true);
    Auxiliary->RegisterComponent();
    if (!TestTrue(TEXT("Player shape root is valid"), F.Begin())) return false;
    Auxiliary->SetWorldLocation(F.Leave->GetComponentLocation());
    Auxiliary->UpdateOverlaps();
    TestTrue(TEXT("Player auxiliary primitive actually overlaps A"), F.Leave->IsOverlappingComponent(Auxiliary));
    TestEqual(TEXT("Auxiliary range/mesh overlap cannot choose early"), F.Observer->Choices, 0);
    F.MovePlayer(F.Leave->GetComponentLocation());
    TestEqual(TEXT("Player root entry qualifies"), F.Observer->Choices, 1);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunEndingChoiceReentryTest, "Catrun.LevelFlow.EndingChoice.ReentrantCallbackAndExternalState", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunEndingChoiceReentryTest::RunTest(const FString&)
{
    FEndingChoiceFixture F;
    auto* Actions = NewObject<UCatrunBasketInteractionComponent>(F.Player);
    Actions->Busy = true;
    Actions->IsHidden = true;
    F.PC->SetIgnoreMoveInput(true);
    F.PC->SetIgnoreLookInput(true);
    const auto Collision = F.Leave->GetCollisionEnabled();
    const auto Response = F.Leave->GetCollisionResponseToChannel(ECC_Pawn);
    F.Leave->OnComponentBeginOverlap.AddDynamic(F.Observer, &UCatrunEndingChoiceTestObserver::OtherOverlap);
    F.Observer->DuringChoice = [&]()
    {
        TestFalse(TEXT("Callback observes disarmed choice"), F.Choice->IsChoiceActive());
        TestEqual(TEXT("Callback observes committed result"), F.Choice->GetSelectedEnding(), ECatrunEnding::Leave);
        TestFalse(TEXT("Other volume is unbound before callback"), F.Stay->OnComponentBeginOverlap.IsBound());
        F.Choice->AbortChoice();
        F.MovePlayer(F.Outside);
        TestFalse(TEXT("Callback cannot start a nested choice"), F.Begin());
        F.MovePlayer(F.Stay->GetComponentLocation());
    };
    if (!TestTrue(TEXT("Begin does not seize existing interaction state"), F.Begin())) return false;
    F.MovePlayer(F.Leave->GetComponentLocation());
    TestEqual(TEXT("Reentrant abort/move/rearm emits exactly once"), F.Observer->Choices, 1);
    TestTrue(TEXT("Other overlap listener is preserved"), F.Leave->OnComponentBeginOverlap.IsAlreadyBound(F.Observer, &UCatrunEndingChoiceTestObserver::OtherOverlap));
    TestEqual(TEXT("Other listener received the real overlap"), F.Observer->OtherListenerOverlaps, 1);
    TestEqual(TEXT("External collision enabled setting preserved"), F.Leave->GetCollisionEnabled(), Collision);
    TestEqual(TEXT("External collision response preserved"), F.Leave->GetCollisionResponseToChannel(ECC_Pawn), Response);
    TestTrue(TEXT("Volume and player actor collision remain enabled"), F.Leave->GetOwner()->GetActorEnableCollision() && F.Player->GetActorEnableCollision());
    TestTrue(TEXT("External input ownership preserved"), F.PC->IsMoveInputIgnored() && F.PC->IsLookInputIgnored());
    TestTrue(TEXT("Interaction Busy/hidden state preserved"), Actions->Busy && Actions->IsHidden);
    F.Observer->DuringChoice = nullptr;
    F.MovePlayer(F.Outside);
    TestTrue(TEXT("Later explicit E1 completion can start a fresh choice"), F.Begin());
    TestEqual(TEXT("Fresh choice resets previous result"), F.Choice->GetSelectedEnding(), ECatrunEnding::None);
    F.MovePlayer(F.Stay->GetComponentLocation());
    TestEqual(TEXT("Fresh choice has its own single event"), F.Observer->Choices, 2);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunEndingChoiceCleanupTest, "Catrun.LevelFlow.EndingChoice.AbortAndLifecycleCleanup", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunEndingChoiceCleanupTest::RunTest(const FString&)
{
    for (int32 Scenario = 0; Scenario < 7; ++Scenario)
    {
        FEndingChoiceFixture F;
        if (!TestTrue(TEXT("Choice arms before lifecycle event"), F.Begin())) return false;
        switch (Scenario)
        {
        case 0: F.Choice->AbortChoice(); F.Choice->AbortChoice(); break;
        case 1: F.PC->UnPossess(); break;
        case 2: F.Player->Destroy(); break;
        case 3: F.PC->Destroy(); break;
        case 4: F.Director->Destroy(); break;
        case 5: F.Choice->UnregisterComponent(); break;
        case 6: F.Leave->DestroyComponent(); break;
        }
        TestFalse(TEXT("Lifecycle invalidation fails closed"), F.Choice->IsChoiceActive());
        TestFalse(TEXT("A listener removed"), F.Leave->OnComponentBeginOverlap.IsBound());
        TestFalse(TEXT("B listener removed"), F.Stay->OnComponentBeginOverlap.IsBound());
        TestFalse(TEXT("Controller possession listener removed"), F.PC->OnPossessedPawnChanged.IsBound());
        TestEqual(TEXT("Abort does not emit a choice"), F.Observer->Choices, 0);
        if (Scenario == 0 || Scenario == 1 || Scenario == 5)
        {
            F.MovePlayer(F.Stay->GetComponentLocation());
            TestEqual(TEXT("Late overlap after abort does not emit"), F.Observer->Choices, 0);
        }
    }
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunEndingChoiceCollisionLossTest, "Catrun.LevelFlow.EndingChoice.CollisionLossFailsClosed", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunEndingChoiceCollisionLossTest::RunTest(const FString&)
{
    for (int32 Scenario = 0; Scenario < 3; ++Scenario)
    {
        FEndingChoiceFixture F;
        if (!TestTrue(TEXT("Choice arms with valid collisions"), F.Begin())) return false;
        if (Scenario == 0) F.Leave->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        if (Scenario == 1) F.Stay->SetCollisionResponseToChannel(ECC_Pawn, ECR_Ignore);
        if (Scenario == 2) F.Player->GetCapsuleComponent()->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        TestFalse(TEXT("Losing either choice or body collision aborts admission"), F.Choice->IsChoiceActive());
        TestFalse(TEXT("Remaining choice no longer listens"), F.Stay->OnComponentBeginOverlap.IsBound());
        F.MovePlayer(F.Stay->GetComponentLocation());
        TestEqual(TEXT("Invalid configuration cannot choose the remaining ending"), F.Observer->Choices, 0);
    }
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunEndingChoiceCallbackDestructionTest, "Catrun.LevelFlow.EndingChoice.CallbackMayDestroyOwner", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunEndingChoiceCallbackDestructionTest::RunTest(const FString&)
{
    FEndingChoiceFixture F;
    F.Observer->DuringChoice = [&]() { F.Director->Destroy(); };
    if (!TestTrue(TEXT("Choice arms before owner destruction callback"), F.Begin())) return false;
    F.MovePlayer(F.Leave->GetComponentLocation());
    TestEqual(TEXT("Destroying director from callback emits once"), F.Observer->Choices, 1);
    TestFalse(TEXT("External A listener released before owner destruction"), F.Leave->OnComponentBeginOverlap.IsBound());
    TestFalse(TEXT("External B listener released before owner destruction"), F.Stay->OnComponentBeginOverlap.IsBound());
    F.MovePlayer(F.Stay->GetComponentLocation());
    TestEqual(TEXT("Late B entry cannot reach destroyed director"), F.Observer->Choices, 1);
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunEndingChoiceNotSeenTest, "Catrun.LevelFlow.EndingChoice.SelectionDoesNotMarkSeen", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunEndingChoiceNotSeenTest::RunTest(const FString&)
{
    FEndingChoiceFixture F;
    FCheckpointBackend Backend;
    Backend.bExists = false;
    auto* Instance = NewObject<UGameInstance>();
    F.World->SetGameInstance(Instance);
    Instance->Init();
    auto* Session = Instance->GetSubsystem<UCatrunFlowSession>();
    Session->SetSaveBackendForTest(&Backend);
    TestFalse(TEXT("A starts unseen"), Session->CanSkipEnding(ECatrunEnding::Leave));
    TestTrue(TEXT("Choice arms with a real flow session"), F.Begin());
    F.MovePlayer(F.Leave->GetComponentLocation());
    TestEqual(TEXT("A was selected through a real overlap"), F.Observer->LastEnding, ECatrunEnding::Leave);
    TestFalse(TEXT("Selection is not completed ending playback"), Session->CanSkipEnding(ECatrunEnding::Leave));
    TestFalse(TEXT("Other ending remains unseen"), Session->CanSkipEnding(ECatrunEnding::Stay));
    TestFalse(TEXT("Selection leaves opening state untouched"), Session->CanSkipOpening());
    TestEqual(TEXT("Selection makes no persistence request"), Backend.Writes, 0);
    TestFalse(TEXT("Selection does not queue persistence"), Session->IsSavePending());
    Instance->Shutdown();
    F.World->SetGameInstance(nullptr);
    return true;
}
#endif
