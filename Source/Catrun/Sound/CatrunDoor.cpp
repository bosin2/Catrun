#include "CatrunDoor.h"
#include "Catrun.h"
#include "Sound/CatrunSfx.h"
#include "Interaction/CatrunPuzzleSuspension.h"
#include "Pathfinding/ArmorPathfinder.h"

#include "SoundGridManager.h"
#include "Components/AudioComponent.h"
#include "Components/BoxComponent.h"
#include "Kismet/GameplayStatics.h"
#include "Sound/SoundBase.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"

ACatrunDoor::ACatrunDoor()
{
	// The tick only runs while the leaf is turning.
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.bStartWithTickEnabled = false;

	USceneComponent* Root = CreateDefaultSubobject<USceneComponent>(TEXT("Hinge"));
	SetRootComponent(Root);

	DoorMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("DoorMesh"));
	DoorMesh->SetupAttachment(Root);
	DoorMesh->SetCollisionProfileName(TEXT("BlockAll"));

	GateBox = CreateDefaultSubobject<UBoxComponent>(TEXT("GateBox"));
	GateBox->SetupAttachment(Root);
	GateBox->SetBoxExtent(FVector(75.f, 15.f, 100.f));
	GateBox->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	GateBox->SetHiddenInGame(true);
}

FVector ACatrunDoor::GetDoorwayCenter() const
{
	return GateBox->GetComponentLocation();
}

FVector ACatrunDoor::GetDoorNormal() const
{
	// The gate box is wide along its X axis and thin along its Y axis, so Y is the leaf's normal.
	return GateBox->GetRightVector().GetSafeNormal2D();
}

bool ACatrunDoor::GetArmorPassageLane(float CapsuleRadius, float GridCellSize, CatrunArmorPath::FDoorLane& OutLane) const
{
	if (!FMath::IsFinite(ArmorPassageHalfWidth) || ArmorPassageHalfWidth <= 0.f) return false;
	const FVector2D Normal(GetDoorNormal());
	if (Normal.IsNearlyZero()) return false;

	const FVector Extent = GateBox->GetScaledBoxExtent();
	OutLane.Center = FVector2D(GetDoorwayCenter());
	OutLane.Normal = Normal;
	OutLane.PassageHalfWidth = FMath::Min<double>(ArmorPassageHalfWidth, Extent.X);
	OutLane.FrameHalfWidth = Extent.X + CapsuleRadius;
	// Start aligning a cell before the expanded gate. Frames can project past
	// the leaf, and CharacterMovement turns shortly before a path corner.
	OutLane.ApproachHalfDepth = Extent.Y + CapsuleRadius + GridCellSize;
	return true;
}

void ACatrunDoor::BeginPlay()
{
	Super::BeginPlay();

	// Preserve the authored seating pose, including a mesh pivot outside its bounds.
	ClosedScale = DoorMesh->GetRelativeScale3D();
	ClosedLocation = DoorMesh->GetRelativeLocation();
	ClosedRotation = DoorMesh->GetRelativeRotation().Quaternion();
	if (const UStaticMesh* Mesh = DoorMesh->GetStaticMesh())
	{
		// Reflect around the bounds' center, not their width: min X need not be zero.
		// Width alone shifted the tutorial's -1.7 cm pivot overhang by 3.4 cm.
		OppositeHingeOffset = ClosedRotation.RotateVector(FVector(2.f * Mesh->GetBounds().Origin.X * ClosedScale.X, 0.f, 0.f));
	}

	bIsOpen = bStartOpen;
	SnapToState();
	OnDoorStateChanged(bIsOpen);
	if (ASoundGridManager* Manager = ASoundGridManager::Get(this))
	{
		Manager->NotifyDoorStateChanged(this);
	}
}

void ACatrunDoor::SetHingeOnRight(bool bOnRight)
{
	// Mirror the leaf around the middle of the doorway: same closed look, hinge on the other edge.
	DoorMesh->SetRelativeLocation(ClosedLocation + (bOnRight ? OppositeHingeOffset : FVector::ZeroVector));
	DoorMesh->SetRelativeScale3D(FVector(bOnRight ? -ClosedScale.X : ClosedScale.X, ClosedScale.Y, ClosedScale.Z));
}

void ACatrunDoor::ApplyLeafAngle(float Angle)
{
	CreakMotion += FMath::Abs(Angle - CurrentLeafAngle);
	CurrentLeafAngle = Angle;
	DoorMesh->SetRelativeRotation(ClosedRotation * FQuat(FVector::UpVector, FMath::DegreesToRadians(Angle)));
}

void ACatrunDoor::SnapToState()
{
	ApplyLeafAngle(bIsOpen ? OpenYaw : 0.f);
	DoorMesh->SetCollisionEnabled(bIsOpen ? ECollisionEnabled::NoCollision : ECollisionEnabled::QueryAndPhysics);
}

void ACatrunDoor::OpenFrom(const FVector& OpenerLocation)
{
	if (bIsOpen)
	{
		return;
	}
	// The opener stands on one side of the doorway looking at it. The hinge goes to the
	// opener's LEFT hand side; the actor origin is the placed leaf's left edge (class comment).
	const FVector ToOpener = OpenerLocation - GetDoorwayCenter();
	const FVector Normal = GetDoorNormal(); // points out of the leaf, along the actor's +Y
	const float Side = FVector::DotProduct(ToOpener, Normal);

	// Seen from the +Y side the original hinge (x = 0, the actor's left edge) is already on the
	// LEFT of someone facing the door. From the -Y side it is on their right, so the hinge
	// moves to the other edge.
	SetHingeOnRight(Side < 0.f);
	// The closed doorway's own cells are a closed gate on the sound grid, so a sound placed at its centre is never
	// reached and the earshot check always culled it. Place it just off the leaf on whichever side the cat hears.
	const FVector Front = GetDoorwayCenter() + Normal * 70.f;
	const FVector Back = GetDoorwayCenter() - Normal * 70.f;
	const float FrontEarshot = UCatrunSfxLibrary::EarshotScale(this, Front);
	const float BackEarshot = UCatrunSfxLibrary::EarshotScale(this, Back);
	CreakLocation = FrontEarshot >= BackEarshot ? Front : Back;
	CreakEarshot = FMath::Max(FrontEarshot, BackEarshot);
	// The armor takes hold here; the creak itself waits until its hand actually swings the leaf (UpdateCreak).
	bCreakArmed = CreakEarshot > 0.f;
	CreakMotion = 0.f;
	CreakLevel = 0.f;
	SetOpen(true);
}

FBox ACatrunDoor::GetLeafBounds() const
{
	return DoorMesh->Bounds.GetBox();
}

void ACatrunDoor::BeginHandOpen(const FVector& OpenerLocation)
{
	if (bIsOpen)
	{
		return;
	}
	OpenFrom(OpenerLocation); // places the hinge, unblocks the doorway, starts the timed opening
	bHandDriven = true; // ...but the hand moves the leaf, not the timer (the tick only keeps the creak in step)
	bHandReferenceSet = false;
	HandProgress = 0.f;
}

void ACatrunDoor::DriveWithPoint(const FVector& PointWorld)
{
	if (UCatrunPuzzleSuspension::IsSuspended(this)) return;
	if (!bHandDriven)
	{
		return;
	}
	// Direction (degrees, same sense as yaw) from the hinge to the hand.
	const FVector Hinge = DoorMesh->GetComponentLocation();
	const float Angle = FMath::RadiansToDegrees(FMath::Atan2(PointWorld.Y - Hinge.Y, PointWorld.X - Hinge.X));
	if (!bHandReferenceSet)
	{
		HandReferenceAngle = Angle; // the leaf is still closed at this moment
		bHandReferenceSet = true;
		return;
	}
	// How far the hand has swung around the hinge since it took hold = how far the leaf turned.
	const float Swung = FMath::FindDeltaAngleDegrees(HandReferenceAngle, Angle);
	HandProgress = FMath::Max(HandProgress, FMath::Clamp(Swung / OpenYaw, 0.f, 1.f));
	ApplyLeafAngle(OpenYaw * HandProgress);
}

void ACatrunDoor::EndHandOpen()
{
	bHandDriven = false;
	SetActorTickEnabled(true); // the tick turns the leaf the rest of the way
}

void ACatrunDoor::SetOpen(bool bNewOpen)
{
	if (bIsOpen == bNewOpen)
	{
		return;
	}
	bIsOpen = bNewOpen;

	// An open leaf must not block anyone while it swings; a closing leaf blocks again at once.
	DoorMesh->SetCollisionEnabled(bIsOpen ? ECollisionEnabled::NoCollision : ECollisionEnabled::QueryAndPhysics);
	SetActorTickEnabled(true);

	OnDoorStateChanged(bIsOpen);
	if (ASoundGridManager* Manager = ASoundGridManager::Get(this))
	{
		Manager->NotifyDoorStateChanged(this);
	}
}

void ACatrunDoor::Tick(float DeltaSeconds)
{
	if (UCatrunPuzzleSuspension::IsSuspended(this)) return;
	Super::Tick(DeltaSeconds);

	// Turn the leaf toward the target angle at a constant speed (unless the armor's hand is moving it).
	const float TargetYaw = bIsOpen ? OpenYaw : 0.f;
	if (!bHandDriven)
	{
		const float Speed = FMath::Abs(OpenYaw) / FMath::Max(OpenDuration, .01f);
		ApplyLeafAngle(FMath::FInterpConstantTo(CurrentLeafAngle, TargetYaw, DeltaSeconds, Speed));
	}
	UpdateCreak(DeltaSeconds);

	if (!bHandDriven && FMath::IsNearlyEqual(CurrentLeafAngle, TargetYaw) && !bCreakArmed && !Creak.IsValid())
	{
		SetActorTickEnabled(false);
	}
}

void ACatrunDoor::UpdateCreak(float DeltaSeconds)
{
	const float Motion = CreakMotion;
	CreakMotion = 0.f;
	if (DeltaSeconds <= KINDA_SMALL_NUMBER) return;
	// 1 = the speed of the timed opening (90 degrees in OpenDuration), which the clip was cut for.
	const float Nominal = FMath::Abs(OpenYaw) / FMath::Max(OpenDuration, .01f);
	const float Relative = FMath::Clamp(Motion / DeltaSeconds / FMath::Max(Nominal, 1.f), 0.f, 1.5f);
	// Rise quickly when the hand pulls, settle a little slower so per-frame jitter of the hand does not flutter.
	CreakLevel = FMath::FInterpTo(CreakLevel, Relative, DeltaSeconds, Relative > CreakLevel ? 14.f : 6.f);

	// The hand's first nudge moves the leaf a little before the real pull; the creak waits for the pull itself
	// (leaf a few degrees open AND swinging at a good part of the opening speed), or it sounded early.
	if (bCreakArmed && Relative > .4f && FMath::Abs(CurrentLeafAngle) >= CreakStartAngle)
	{
		bCreakArmed = false;
		if (UCatrunSfxLibrary::CanPlay(this))
			if (USoundBase* Sound = UCatrunSfxLibrary::PickSound(ECatrunSfx::DoorOpen, CreakBaseVolume, CreakBasePitch))
				Creak = UGameplayStatics::SpawnSoundAtLocation(this, Sound, CreakLocation, FRotator::ZeroRotator,
					.001f, CreakBasePitch, 0.f, nullptr, nullptr, true);
		CreakStill = 0.f;
		CreakPeak = 0.f;
		UE_LOG(LogCatrunSound, Log, TEXT("%s creak starts: event volume %.2f x earshot %.2f (leaf %.0f deg)."),
			*GetName(), CreakBaseVolume, CreakEarshot, CurrentLeafAngle);
	}
	UAudioComponent* Audio = Creak.Get();
	if (!Audio) return;
	if (!Audio->IsPlaying()) { Creak.Reset(); return; }

	CreakStill = Relative > .05f ? 0.f : CreakStill + DeltaSeconds;
	const bool bDone = !bHandDriven && FMath::IsNearlyEqual(CurrentLeafAngle, bIsOpen ? OpenYaw : 0.f);
	if (bDone || CreakStill > .35f)
	{
		// The leaf stopped: let the creak die away instead of running on to the end of the clip.
		Audio->FadeOut(.3f, 0.f);
		Creak.Reset();
		UE_LOG(LogCatrunSound, Log, TEXT("%s creak ends: loudest multiplier %.2f (asset volume %.2f on top)."),
			*GetName(), CreakPeak, Audio->Sound ? Audio->Sound->GetVolumeMultiplier() : 0.f);
		return;
	}
	// Louder and a little higher while the leaf swings fast; a slow pull groans lower (and lasts longer).
	const float Level = FMath::Clamp(CreakLevel, 0.f, 1.25f);
	const float Multiplier = FMath::Max(.001f, CreakBaseVolume * CreakEarshot * FMath::Clamp(.25f + .75f * Level, 0.f, 1.1f));
	CreakPeak = FMath::Max(CreakPeak, Multiplier);
	Audio->SetVolumeMultiplier(Multiplier);
	Audio->SetPitchMultiplier(CreakBasePitch * FMath::Lerp(.86f, 1.04f, FMath::Clamp(Level, 0.f, 1.f)));
}
