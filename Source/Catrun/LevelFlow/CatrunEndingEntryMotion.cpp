#include "CatrunEndingEntryMotion.h"
#include "Components/SkeletalMeshComponent.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"

namespace
{
bool RejectMotion(FText& Failure, const TCHAR* Reason)
{
    Failure = FText::FromString(Reason);
    return false;
}
bool PositiveUniformScale(const FTransform& T)
{
    const FVector S = T.GetScale3D();
    return !T.ContainsNaN() && S.X > UE_SMALL_NUMBER && FMath::IsNearlyEqual(S.X, S.Y, 1.e-4)
        && FMath::IsNearlyEqual(S.X, S.Z, 1.e-4);
}
}

bool FCatrunEndingEntryMotion::MakeActorDelta(const FTransform& Mesh, const FTransform& Step,
    const FTransform& Held, FTransform& Out)
{
    if (!PositiveUniformScale(Mesh) || !PositiveUniformScale(Step) || !PositiveUniformScale(Held)) return false;
    // UE transform multiplication applies the left operand first. Including
    // mesh translation here preserves the pivot when the mesh is offset from
    // the capsule; a second yaw or root-motion extraction would double the turn.
    Out = Mesh.Inverse() * Held.Inverse() * Step * Mesh;
    Out.NormalizeRotation();
    const FRotator R = Out.Rotator();
    return !Out.ContainsNaN() && Out.GetScale3D().Equals(FVector::OneVector, 1.e-4)
        && FMath::Abs(Out.GetTranslation().Z) < .05 && FMath::Abs(R.Pitch) < .05
        && FMath::Abs(R.Roll) < .05 && Out.GetTranslation().Size() < 100.;
}

bool FCatrunEndingEntryMotion::Begin(ACharacter* Cat, double Distance, const FTransform& Step,
    const FTransform& Held, FText& Failure)
{
    Reset();
    if (!IsValid(Cat) || !Cat->GetMesh() || !Cat->GetCharacterMovement()
        || Cat->GetAttachParentActor() || !PositiveUniformScale(Cat->GetActorTransform())
        || !FMath::IsFinite(Distance) || Distance <= 0 || Distance > 200
        || FMath::Abs(Cat->GetActorRotation().Pitch) > .05 || FMath::Abs(Cat->GetActorRotation().Roll) > .05
        || !MakeActorDelta(Cat->GetMesh()->GetRelativeTransform(), Step, Held, ActorDelta))
        return RejectMotion(Failure, TEXT("Invalid actual-entry capsule or StepTurn root basis."));
    FFindFloorResult Floor;
    Cat->GetCharacterMovement()->FindFloor(Cat->GetActorLocation(), Floor, false);
    if (!Floor.IsWalkableFloor() || Floor.GetDistanceToFloor() > 5.)
        return RejectMotion(Failure, TEXT("E1 entry must have a supported walkable floor."));
    Player = Cat; Entry = LastOwned = Cat->GetActorTransform(); WalkCm = Distance;
    Failure = FText::GetEmpty();
    return true;
}

bool FCatrunEndingEntryMotion::MoveSupported(const FTransform& Target, FText& Failure)
{
    auto* Cat = Player.Get();
    if (!Cat || Cat->IsActorBeingDestroyed() || !Cat->GetActorTransform().Equals(LastOwned, .01))
        return RejectMotion(Failure, TEXT("E1 capsule was moved by another owner."));
    auto* Move = Cat->GetCharacterMovement();
    if (!Move || Move->MovementMode != MOVE_None || Move->IsComponentTickEnabled())
        return RejectMotion(Failure, TEXT("E1 no longer owns disabled gameplay movement."));
    const FTransform From = LastOwned;
    const int32 Steps = FMath::Max(1, FMath::CeilToInt(FVector::Distance(From.GetLocation(), Target.GetLocation()) / 10.));
    for (int32 I = 1; I <= Steps; ++I)
    {
        if (!Player.IsValid() || Cat->IsActorBeingDestroyed()) return RejectMotion(Failure, TEXT("E1 player ended during sweep."));
        const double Alpha = double(I) / Steps;
        FVector Position = FMath::Lerp(From.GetLocation(), Target.GetLocation(), Alpha);
        FFindFloorResult Floor;
        Move->FindFloor(Position, Floor, false);
        if (!Floor.IsWalkableFloor() || Floor.GetDistanceToFloor() > 5. || Floor.HitResult.bStartPenetrating)
            return RejectMotion(Failure, TEXT("E1 swept path leaves its supported floor."));
        FHitResult Hit;
        const FQuat Rotation = FQuat::Slerp(From.GetRotation(), Target.GetRotation(), Alpha);
        Cat->SetActorLocationAndRotation(Position, Rotation, true, &Hit, ETeleportType::None);
        if (!Player.IsValid() || Cat->IsActorBeingDestroyed()) return RejectMotion(Failure, TEXT("E1 player ended during movement."));
        LastOwned = Cat->GetActorTransform();
        if (Hit.bBlockingHit || Hit.bStartPenetrating || !LastOwned.GetLocation().Equals(Position, .05)
            || !LastOwned.GetRotation().Equals(Rotation, 1.e-4))
            return RejectMotion(Failure, TEXT("E1 capsule movement was blocked; retained last safe pose."));
    }
    return true;
}

bool FCatrunEndingEntryMotion::Advance(double Frame, FText& Failure)
{
    if (!Player.IsValid() || !FMath::IsFinite(Frame) || Frame < PreviousFrame || Frame < 0)
        return RejectMotion(Failure, TEXT("E1 motion requires a live forward-only sequence clock."));
    if (!Player->GetActorTransform().Equals(LastOwned, .01))
        return RejectMotion(Failure, TEXT("E1 capsule ownership changed during the held pose."));
    const double Desired = WalkCm * FMath::Clamp((Frame - 60.) / 60., 0., 1.);
    if (Desired > WalkApplied)
    {
        FTransform Target = Entry;
        Target.AddToTranslation(Entry.GetRotation().GetForwardVector() * Desired);
        if (!MoveSupported(Target, Failure)) return false;
        WalkApplied = Desired;
    }
    if (Frame >= 208 && !bConsumed)
    {
        if (!MoveSupported(ActorDelta * LastOwned, Failure)) return false;
        bConsumed = true;
    }
    PreviousFrame = Frame;
    Failure = FText::GetEmpty();
    return true;
}

void FCatrunEndingEntryMotion::Reset()
{
    Player.Reset(); Entry = LastOwned = ActorDelta = FTransform::Identity;
    WalkCm = WalkApplied = PreviousFrame = 0; bConsumed = false;
}
