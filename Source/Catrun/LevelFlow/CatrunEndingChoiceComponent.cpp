#include "CatrunEndingChoiceComponent.h"

#include "Chaos/ChaosEngineInterface.h"
#include "Chaos/GeometryQueries.h"
#include "Components/BoxComponent.h"
#include "Components/ShapeComponent.h"
#include "Engine/World.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "PhysicsEngine/BodyInstance.h"

namespace
{
    bool IsLiveActor(const AActor* Actor, const UWorld* World)
    {
        return IsValid(Actor) && !Actor->IsActorBeingDestroyed() && Actor->GetWorld() == World;
    }

    bool IsOverlapShape(const UShapeComponent* Shape, const UWorld* World)
    {
        if (!IsValid(Shape) || !Shape->IsRegistered() || !IsLiveActor(Shape->GetOwner(), World)
            || !Shape->GetOwner()->GetActorEnableCollision() || !Shape->IsQueryCollisionEnabled()
            || !Shape->GetGenerateOverlapEvents() || !Shape->IsPhysicsStateCreated()
            || !Shape->GetBodyInstance() || !Shape->GetBodyInstance()->IsValidBodyInstance()) return false;
        const FCollisionShape Geometry = Shape->GetCollisionShape();
        const FVector Extent = Geometry.GetExtent();
        return (Geometry.IsBox() || Geometry.IsSphere() || Geometry.IsCapsule())
            && !Shape->GetComponentTransform().ContainsNaN() && !Extent.ContainsNaN() && Extent.GetMin() > UE_SMALL_NUMBER;
    }

    bool AcceptsPlayer(const UBoxComponent* Box, const UShapeComponent* Body, const UWorld* World)
    {
        if (!IsOverlapShape(Box, World) || Box->GetOwner() == Body->GetOwner()) return false;
        const FVector Extent = Box->GetScaledBoxExtent();
        if (Extent.ContainsNaN() || Extent.GetMin() <= UE_SMALL_NUMBER) return false;
        // UE combines the two responses by taking the less blocking one. Ignore never qualifies.
        const auto BoxResponse = Box->GetCollisionResponseToChannel(Body->GetCollisionObjectType());
        const auto BodyResponse = Body->GetCollisionResponseToChannel(Box->GetCollisionObjectType());
        return FMath::Min(uint8(BoxResponse), uint8(BodyResponse)) == uint8(ECR_Overlap);
    }

    bool AlreadyInside(UBoxComponent* Box, UShapeComponent* Body)
    {
        // FScopedMovementUpdate can defer BOTH the overlap cache and the physics actor pose.
        // A cached overlap can also remain true after either shape moves outside the other.
        // OverlapComponent would read the target's old physics pose. Query two explicit current
        // component poses instead. Scaled dimensions are baked into the shapes exactly once;
        // the rigid poses contain location/rotation only. No scene query or overlap refresh.
        const FPhysicsShapeAdapter_Chaos PlayerGeometry(Body->GetComponentQuat(), Body->GetCollisionShape());
        const Chaos::FVec3 Extent(Box->GetScaledBoxExtent());
        const Chaos::TBox<Chaos::FReal, 3> BoxGeometry(-Extent, Extent);
        return Chaos::OverlapQuery(PlayerGeometry.GetGeometry(), PlayerGeometry.GetGeomPose(Body->GetComponentLocation()),
            BoxGeometry, FTransform(Box->GetComponentQuat(), Box->GetComponentLocation()));
    }
}

UCatrunEndingChoiceComponent::UCatrunEndingChoiceComponent()
{
    PrimaryComponentTick.bCanEverTick = false;
    PrimaryComponentTick.bStartWithTickEnabled = false;
    bAutoActivate = false;
}

bool UCatrunEndingChoiceComponent::BeginChoice(APawn* LocalPlayerPawn, UBoxComponent* LeaveBox,
    UBoxComponent* StayBox, FText& Failure)
{
    Failure = FText::GetEmpty();
    auto Reject = [&Failure](const TCHAR* Reason) { Failure = FText::FromString(Reason); return false; };
    if (bChoiceActive || bDispatching || bEnding || !IsRegistered() || !HasBegunPlay()
        || !GetWorld() || GetWorld()->bIsTearingDown || !IsLiveActor(GetOwner(), GetWorld()))
        return Reject(TEXT("Ending choice requires a live, idle component after E1 completion."));

    auto* PC = IsLiveActor(LocalPlayerPawn, GetWorld()) ? Cast<APlayerController>(LocalPlayerPawn->GetController()) : nullptr;
    auto* Body = IsValid(LocalPlayerPawn) ? Cast<UShapeComponent>(LocalPlayerPawn->GetRootComponent()) : nullptr;
    if (!IsLiveActor(PC, GetWorld()) || !PC->IsLocalController() || !PC->GetLocalPlayer()
        || PC->GetPawn() != LocalPlayerPawn || !IsOverlapShape(Body, GetWorld()))
        return Reject(TEXT("Ending choice requires an explicitly possessed local player with a live overlap-enabled shape root."));
    if (LeaveBox == StayBox || !AcceptsPlayer(LeaveBox, Body, GetWorld()) || !AcceptsPlayer(StayBox, Body, GetWorld()))
        return Reject(TEXT("Ending choice requires two distinct registered boxes accepting player overlaps in this world."));
    if (AlreadyInside(LeaveBox, Body) || AlreadyInside(StayBox, Body))
        return Reject(TEXT("Player already overlaps a choice. Place the player outside both boxes before explicitly retrying."));

    PlayerPawn = LocalPlayerPawn;
    PlayerController = PC;
    PlayerBody = Body;
    LeaveVolume = LeaveBox;
    StayVolume = StayBox;
    SelectedEnding = ECatrunEnding::None;
    bChoiceActive = true;
    LeaveBox->OnComponentBeginOverlap.AddUniqueDynamic(this, &ThisClass::HandleChoiceOverlap);
    StayBox->OnComponentBeginOverlap.AddUniqueDynamic(this, &ThisClass::HandleChoiceOverlap);
    PC->OnPossessedPawnChanged.AddUniqueDynamic(this, &ThisClass::HandlePossessionChanged);
    TrackActor(LocalPlayerPawn);
    TrackActor(PC);
    TrackActor(LeaveBox->GetOwner());
    TrackActor(StayBox->GetOwner());
    TrackPrimitive(Body);
    TrackPrimitive(LeaveBox);
    TrackPrimitive(StayBox);
    return true;
}

bool UCatrunEndingChoiceComponent::HasValidSubjects() const
{
    const auto* World = GetWorld();
    const auto* Pawn = PlayerPawn.Get();
    const auto* PC = PlayerController.Get();
    const auto* Body = PlayerBody.Get();
    return !bEnding && IsRegistered() && World && !World->bIsTearingDown
        && IsLiveActor(GetOwner(), World) && IsLiveActor(Pawn, World) && IsLiveActor(PC, World)
        && PC->IsLocalController() && PC->GetLocalPlayer() && PC->GetPawn() == Pawn && Pawn->GetController() == PC
        && IsOverlapShape(Body, World) && Pawn->GetRootComponent() == Body
        && LeaveVolume != StayVolume && AcceptsPlayer(LeaveVolume.Get(), Body, World)
        && AcceptsPlayer(StayVolume.Get(), Body, World);
}

bool UCatrunEndingChoiceComponent::IsChoiceActive() const
{
    return bChoiceActive && HasValidSubjects();
}

void UCatrunEndingChoiceComponent::TrackActor(AActor* Actor)
{
    TrackedActors.AddUnique(Actor);
    Actor->OnEndPlay.AddUniqueDynamic(this, &ThisClass::HandleSubjectEndPlay);
}

void UCatrunEndingChoiceComponent::TrackPrimitive(UPrimitiveComponent* Primitive)
{
    Primitive->OnComponentCollisionSettingsChangedEvent.AddUniqueDynamic(this, &ThisClass::HandleCollisionChanged);
    Primitive->OnComponentPhysicsStateChanged.AddUniqueDynamic(this, &ThisClass::HandlePhysicsChanged);
}

void UCatrunEndingChoiceComponent::StopTracking()
{
    bChoiceActive = false;
    for (UBoxComponent* Box : {LeaveVolume.Get(), StayVolume.Get()})
        if (Box) Box->OnComponentBeginOverlap.RemoveDynamic(this, &ThisClass::HandleChoiceOverlap);
    for (UPrimitiveComponent* Primitive : {static_cast<UPrimitiveComponent*>(PlayerBody.Get()),
        static_cast<UPrimitiveComponent*>(LeaveVolume.Get()), static_cast<UPrimitiveComponent*>(StayVolume.Get())})
    {
        if (!Primitive) continue;
        Primitive->OnComponentCollisionSettingsChangedEvent.RemoveDynamic(this, &ThisClass::HandleCollisionChanged);
        Primitive->OnComponentPhysicsStateChanged.RemoveDynamic(this, &ThisClass::HandlePhysicsChanged);
    }
    if (auto* PC = PlayerController.Get()) PC->OnPossessedPawnChanged.RemoveDynamic(this, &ThisClass::HandlePossessionChanged);
    for (const auto& Actor : TrackedActors)
        if (Actor.IsValid()) Actor->OnEndPlay.RemoveDynamic(this, &ThisClass::HandleSubjectEndPlay);
    TrackedActors.Reset();
    PlayerPawn.Reset();
    PlayerController.Reset();
    PlayerBody.Reset();
    LeaveVolume.Reset();
    StayVolume.Reset();
}

void UCatrunEndingChoiceComponent::AbortChoice()
{
    StopTracking();
}

void UCatrunEndingChoiceComponent::HandleChoiceOverlap(UPrimitiveComponent* OverlappedComponent, AActor* OtherActor,
    UPrimitiveComponent* OtherComponent, int32 OtherBodyIndex, bool bFromSweep, const FHitResult& SweepResult)
{
    if (!bChoiceActive || bDispatching) return;
    if (!HasValidSubjects()) { StopTracking(); return; }
    if (OtherActor != PlayerPawn.Get() || OtherComponent != PlayerBody.Get()
        || (OverlappedComponent != LeaveVolume.Get() && OverlappedComponent != StayVolume.Get())
        || !OverlappedComponent->IsOverlappingComponent(OtherComponent)) return;

    SelectedEnding = OverlappedComponent == LeaveVolume.Get() ? ECatrunEnding::Leave : ECatrunEnding::Stay;
    // Commit and disarm both BEFORE calling user code, including code that aborts, moves, or destroys us.
    StopTracking();
    TGuardValue<bool> Dispatching(bDispatching, true);
    OnChoiceSelected.Broadcast(SelectedEnding);
}

void UCatrunEndingChoiceComponent::HandlePossessionChanged(APawn* OldPawn, APawn* NewPawn)
{
    if (bChoiceActive && !HasValidSubjects()) StopTracking();
}

void UCatrunEndingChoiceComponent::HandleSubjectEndPlay(AActor* Actor, EEndPlayReason::Type Reason)
{
    StopTracking();
}

void UCatrunEndingChoiceComponent::HandleCollisionChanged(UPrimitiveComponent* Primitive)
{
    if (bChoiceActive && !HasValidSubjects()) StopTracking();
}

void UCatrunEndingChoiceComponent::HandlePhysicsChanged(UPrimitiveComponent* Primitive, EComponentPhysicsStateChange Change)
{
    if (bChoiceActive && Change == EComponentPhysicsStateChange::Destroyed) StopTracking();
}

void UCatrunEndingChoiceComponent::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
    bEnding = true;
    StopTracking();
    Super::EndPlay(EndPlayReason);
}

void UCatrunEndingChoiceComponent::OnUnregister()
{
    StopTracking();
    Super::OnUnregister();
}
