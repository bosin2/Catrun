#include "CatrunWallTransparencyController.h"
#include "CatrunEndingDirector.h"
#include "CatrunCinematicFlowComponent.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/PrimitiveComponent.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "Materials/MaterialInterface.h"

ACatrunWallTransparencyController::ACatrunWallTransparencyController()
{
    PrimaryActorTick.bCanEverTick = true;
    PrimaryActorTick.bStartWithTickEnabled = false;
    PrimaryActorTick.TickGroup = TG_PostUpdateWork;
    PrimaryActorTick.TickInterval = 1.f / 15.f;
}

bool ACatrunWallTransparencyController::IntersectsCatRays(const FVector& Cat, const FVector& Camera,
    const FRotator& Rotation, bool bOrtho, const FVector& Center, const FVector& Extent, float Radius)
{
    const FVector Forward = Rotation.Vector();
    const FVector Right = FRotationMatrix(Rotation).GetUnitAxis(EAxis::Y);
    const FVector Up = FRotationMatrix(Rotation).GetUnitAxis(EAxis::Z);
    const FVector2D Samples[] = {{0,0},{1,0},{-1,0},{0,1},{0,-1},
        {.70710678,.70710678},{-.70710678,.70710678},{.70710678,-.70710678},{-.70710678,-.70710678}};
    for (const FVector2D& Sample : Samples)
    {
        const FVector Origin = Cat + FMath::Max(Radius, 0.f) * (Right * Sample.X + Up * Sample.Y);
        const FVector ToCamera = Camera - Origin;
        const double Distance = ToCamera.Size();
        const FVector Direction = bOrtho ? -Forward : ToCamera / FMath::Max(Distance, .0001);
        double Enter = 2., Exit = bOrtho ? 1.e20 : Distance;
        bool bHit = true;
        for (int32 Axis = 0; Axis < 3; ++Axis)
        {
            const double E = FMath::Max(Extent[Axis], .1);
            const double Lower = Center[Axis] - E, Upper = Center[Axis] + E;
            if (FMath::Abs(Direction[Axis]) < .000001)
            {
                if (Origin[Axis] < Lower || Origin[Axis] > Upper) bHit = false;
            }
            else
            {
                const double A = (Lower - Origin[Axis]) / Direction[Axis];
                const double B = (Upper - Origin[Axis]) / Direction[Axis];
                Enter = FMath::Max(Enter, FMath::Min(A, B));
                Exit = FMath::Min(Exit, FMath::Max(A, B));
            }
        }
        if (bHit && Exit > 2. && Enter <= Exit) return true;
    }
    return false;
}

void ACatrunWallTransparencyController::BeginPlay()
{
    Super::BeginPlay();
    const FString Map = UWorld::RemovePIEPrefix(GetWorld()->GetOutermost()->GetName());
    if (!bEnabled || (Map != TEXT("/Game/Maps/Stage3") && Map != TEXT("/Game/Maps/Tests/Stage3_EndingTest_20261204"))) return;
    for (TActorIterator<AActor> It(GetWorld()); It; ++It)
    {
        if (auto* Director = Cast<ACatrunEndingDirector>(*It)) Directors.Add(Director);
        TInlineComponentArray<UPrimitiveComponent*> Components(*It);
        for (auto* Component : Components)
        for (int32 Slot = 0; Slot < Component->GetNumMaterials(); ++Slot)
        for (int32 PairIndex = 0; PairIndex < MaterialPairs.Num(); ++PairIndex)
        {
            const auto& Pair = MaterialPairs[PairIndex];
            auto* Current = Component->GetMaterial(Slot);
            if (!Pair.Opaque || !Pair.Translucent || (Current != Pair.Opaque && Current != Pair.Translucent)) continue;
            FBinding Binding;
            Binding.Component = Component; Binding.Original = Current; Binding.Slot = Slot; Binding.Pair = PairIndex;
            Binding.bFaded = Current == Pair.Translucent;
            Pair.Translucent->GetScalarParameterValue(FMaterialParameterInfo(TEXT("CameraClearRadius")), Binding.Radius);
            Bindings.Add(Binding);
            SwitchBinding(Bindings.Last(), false);
            break;
        }
    }
    ManagedSlotCount = Bindings.Num();
    SetActorTickEnabled(ManagedSlotCount > 0);
}

void ACatrunWallTransparencyController::SwitchBinding(FBinding& Binding, bool bFade)
{
    auto* Component = Binding.Component.Get();
    if (!Component || !Binding.bOwned || !MaterialPairs.IsValidIndex(Binding.Pair)) return;
    const auto& Pair = MaterialPairs[Binding.Pair];
    auto* Current = Component->GetMaterial(Binding.Slot);
    // A later material owner wins; never overwrite its binding on update or teardown.
    if (Current != Pair.Opaque && Current != Pair.Translucent) { Binding.bOwned = false; return; }
    UMaterialInterface* Target = bFade ? Pair.Translucent.Get() : Pair.Opaque.Get();
    if (Current != Target) Component->SetMaterial(Binding.Slot, Target);
    Binding.bFaded = bFade;
}

void ACatrunWallTransparencyController::Tick(float DeltaSeconds)
{
    Super::Tick(DeltaSeconds);
    auto* PC = UGameplayStatics::GetPlayerController(this, 0);
    APawn* Pawn = PC ? PC->GetPawn().Get() : nullptr;
    auto* Camera = PC ? PC->PlayerCameraManager.Get() : nullptr;
    bool bCinematic = false;
    for (const auto& Weak : Directors)
        if (auto* Director = Weak.Get(); Director && Director->Flow)
        {
            const auto Phase = Director->Flow->GetPhase();
            bCinematic |= Phase != ECatrunCinematicPhase::Idle && Phase != ECatrunCinematicPhase::Choice;
        }
    FadedSlotCount = 0;
    for (auto& Binding : Bindings)
    {
        auto* Component = Binding.Component.Get();
        if (!Component || !Binding.bOwned) continue;
        bool bFade = false;
        if (bEnabled && !bCinematic && Pawn && Camera)
        {
            FVector Center = Component->Bounds.Origin, Extent = Component->Bounds.BoxExtent;
            const auto& Data = Component->GetCustomPrimitiveData().Data;
            if (Data.Num() >= 23)
            {
                const FVector GroupExtent(Data[20], Data[21], Data[22]);
                if (GroupExtent.SizeSquared() > .1)
                {
                    Center = FVector(Data[16], Data[17], Data[18]); Extent = GroupExtent;
                }
            }
            const auto& View = Camera->GetCameraCacheView();
            bFade = IntersectsCatRays(Pawn->GetActorLocation(), View.Location, View.Rotation,
                View.ProjectionMode == ECameraProjectionMode::Orthographic, Center, Extent, Binding.Radius);
        }
        SwitchBinding(Binding, bFade);
        if (Binding.bOwned && Binding.bFaded) ++FadedSlotCount;
    }
}

void ACatrunWallTransparencyController::RestoreBindings()
{
    for (auto& Binding : Bindings)
    {
        auto* Component = Binding.Component.Get();
        if (!Component || !Binding.bOwned || !MaterialPairs.IsValidIndex(Binding.Pair)) continue;
        const auto& Pair = MaterialPairs[Binding.Pair];
        auto* Current = Component->GetMaterial(Binding.Slot);
        if (Current == Pair.Opaque || Current == Pair.Translucent)
            Component->SetMaterial(Binding.Slot, Binding.Original.Get());
    }
    Bindings.Reset(); ManagedSlotCount = FadedSlotCount = 0;
}

void ACatrunWallTransparencyController::EndPlay(const EEndPlayReason::Type Reason)
{
    RestoreBindings();
    Super::EndPlay(Reason);
}

#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
#include "Components/StaticMeshComponent.h"
#include "Materials/Material.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCatrunWallTransparencySwitchTest,
    "Catrun.Rendering.WallTransparency.SwitchAndRestore", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FCatrunWallTransparencySwitchTest::RunTest(const FString&)
{
    using Controller = ACatrunWallTransparencyController;
    TestTrue(TEXT("Foreground wall intersects"), Controller::IntersectsCatRays(FVector::ZeroVector, FVector(-100,0,0), FRotator::ZeroRotator, false, FVector(-50,0,0), FVector(5), 24));
    TestFalse(TEXT("Wall behind cat remains solid"), Controller::IntersectsCatRays(FVector::ZeroVector, FVector(-100,0,0), FRotator::ZeroRotator, false, FVector(50,0,0), FVector(5), 24));
    TestFalse(TEXT("Perspective wall beyond camera stays solid"), Controller::IntersectsCatRays(FVector::ZeroVector, FVector(-100,0,0), FRotator::ZeroRotator, false, FVector(-150,0,0), FVector(5), 24));
    TestTrue(TEXT("Ortho foreground half-ray extends past pivot"), Controller::IntersectsCatRays(FVector::ZeroVector, FVector(-100,0,0), FRotator::ZeroRotator, true, FVector(-150,0,0), FVector(5), 24));
    TestTrue(TEXT("Nine-ray silhouette includes side sample"), Controller::IntersectsCatRays(FVector::ZeroVector, FVector(-100,0,0), FRotator::ZeroRotator, true, FVector(-50,24,0), FVector(2), 24));
    TestFalse(TEXT("Outside silhouette stays solid"), Controller::IntersectsCatRays(FVector::ZeroVector, FVector(-100,0,0), FRotator::ZeroRotator, true, FVector(-50,40,0), FVector(2), 24));
    auto* World = UWorld::CreateWorld(EWorldType::Game, false);
    auto* Owner = World->SpawnActor<Controller>();
    auto* Component = NewObject<UStaticMeshComponent>(Owner);
    auto* Solid = NewObject<UMaterial>(); auto* Fade = NewObject<UMaterial>(); auto* Other = NewObject<UMaterial>();
    FCatrunWallMaterialPair Pair; Pair.Opaque = Solid; Pair.Translucent = Fade; Owner->MaterialPairs.Add(Pair);
    Component->SetMaterial(0, Solid);
    Controller::FBinding Binding; Binding.Component = Component; Binding.Original = Solid;
    Owner->Bindings.Add(Binding);
    Owner->SwitchBinding(Owner->Bindings[0], true);
    TestTrue(TEXT("Hit binds actual translucent pair"), Component->GetMaterial(0) == Fade);
    Owner->SwitchBinding(Owner->Bindings[0], false);
    TestTrue(TEXT("Clear/cinematic binds opaque pair"), Component->GetMaterial(0) == Solid);
    Owner->SwitchBinding(Owner->Bindings[0], true); Owner->RestoreBindings();
    TestTrue(TEXT("Teardown restores original material"), Component->GetMaterial(0) == Solid);
    Owner->Bindings.Add(Binding); Component->SetMaterial(0, Other);
    Owner->SwitchBinding(Owner->Bindings[0], true); Owner->RestoreBindings();
    TestTrue(TEXT("Later owner's material survives update and teardown"), Component->GetMaterial(0) == Other);
    World->DestroyWorld(false);
    return true;
}
#endif
