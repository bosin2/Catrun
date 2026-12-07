#include "CatrunCinematicFootsteps.h"

#include "CatrunSfx.h"
#include "Components/SkeletalMeshComponent.h"
#include "EngineUtils.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "Kismet/GameplayStatics.h"
#include "LevelSequenceActor.h"
#include "LevelSequencePlayer.h"
#include "MovieScene.h"
#include "MovieSceneSequence.h"
#include "Sections/MovieSceneSkeletalAnimationSection.h"
#include "Tracks/MovieSceneSkeletalAnimationTrack.h"

namespace
{
	const FName PawBones[4] = {TEXT("paw_f_l"), TEXT("paw_f_r"), TEXT("paw_h_l"), TEXT("paw_h_r")};
	const FName CinematicCatTag(TEXT("CatrunCinematicCat"));
	constexpr float FloorRelaxPerSecond = 6.f;  // cm/s the floor estimate may rise (after a hop or a step up)
	constexpr float LiftFraction = .09f;         // of the leg length: the paw counts as lifted above this
	constexpr float ContactFraction = .025f;    // and as down again below this
	constexpr float WarmupSeconds = .25f;       // no steps right after a cat appears or a cut

	/** Play rate of the skeletal animation section under the playhead for this binding (1 when unknown). */
	float SectionRate(ULevelSequencePlayer& Player, UMovieSceneSequence& Sequence, const FGuid& Binding)
	{
		const UMovieScene* Movie = Sequence.GetMovieScene();
		const FMovieSceneBinding* Found = Movie ? Movie->FindBinding(Binding) : nullptr;
		if (!Found) return 1.f;
		const FFrameNumber Now = Player.GetCurrentTime().ConvertTo(Movie->GetTickResolution()).FrameNumber;
		for (const UMovieSceneTrack* Track : Found->GetTracks())
		{
			const auto* Anim = Cast<UMovieSceneSkeletalAnimationTrack>(Track);
			if (!Anim) continue;
			for (const UMovieSceneSection* Section : Anim->GetAllSections())
			{
				const auto* Skel = Cast<UMovieSceneSkeletalAnimationSection>(Section);
				if (!Skel || !Skel->IsActive() || !Skel->GetRange().Contains(Now)) continue;
				const FMovieSceneTimeWarpVariant& Rate = Skel->Params.PlayRate;
				return Rate.GetType() == EMovieSceneTimeWarpType::FixedPlayRate ? Rate.AsFixedPlayRateFloat() : 1.f;
			}
		}
		return 1.f;
	}
}

bool UCatrunCinematicFootsteps::ShouldCreateSubsystem(UObject* Outer) const
{
	const UWorld* World = Cast<UWorld>(Outer);
	return World && (World->WorldType == EWorldType::Game || World->WorldType == EWorldType::PIE);
}

TStatId UCatrunCinematicFootsteps::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UCatrunCinematicFootsteps, STATGROUP_Tickables);
}

float UCatrunCinematicFootsteps::PitchForRate(float Rate)
{
	// Rate 1 -> 1, 0.5 -> 0.71, 0.2 -> 0.45: slowed but still a paw, not a rumble.
	return Rate >= .95f ? 1.f : FMath::Clamp(FMath::Sqrt(FMath::Max(Rate, 0.f)), .45f, 1.f);
}

void UCatrunCinematicFootsteps::Tick(float DeltaTime)
{
	UWorld* World = GetWorld();
	if (!World) return;
	for (auto& Pair : Cats) Pair.Value.bSeen = false;

	// The player cat while a cinematic holds it (the exit lease sets movement mode None).
	if (const ACharacter* Pawn = Cast<ACharacter>(UGameplayStatics::GetPlayerPawn(World, 0)))
	{
		const UCharacterMovementComponent* Move = Pawn->GetCharacterMovement();
		if (Move && Move->MovementMode == MOVE_None && !Pawn->IsHidden()) Watch(Pawn->GetMesh(), 1.f, DeltaTime);
	}
	// Cats bound in a playing sequence (portal cinematics).
	for (TActorIterator<ALevelSequenceActor> It(World); It; ++It)
	{
		ULevelSequencePlayer* Player = It->GetSequencePlayer();
		UMovieSceneSequence* Sequence = Player ? Player->GetSequence() : nullptr;
		if (!Sequence || !Player->IsPlaying()) continue;
		for (const FMovieSceneObjectBindingID& Id : Sequence->FindBindingsByTag(CinematicCatTag))
		{
			const float Rate = SectionRate(*Player, *Sequence, Id.GetGuid());
			for (UObject* Bound : Player->GetBoundObjects(Id))
			{
				USkeletalMeshComponent* Mesh = Cast<USkeletalMeshComponent>(Bound);
				if (const AActor* Actor = Cast<AActor>(Bound); !Mesh && Actor) Mesh = Actor->FindComponentByClass<USkeletalMeshComponent>();
				if (Mesh && Mesh->GetOwner() && !Mesh->GetOwner()->IsHidden()) Watch(Mesh, Rate, DeltaTime);
			}
		}
	}
	for (auto It = Cats.CreateIterator(); It; ++It)
		if (!It.Value().bSeen || !It.Key().IsValid()) It.RemoveCurrent();
}

void UCatrunCinematicFootsteps::Watch(USkeletalMeshComponent* Mesh, float Rate, float DeltaTime)
{
	if (!Mesh || !Mesh->IsVisible() || Mesh->GetBoneIndex(PawBones[0]) == INDEX_NONE) return;
	FCat& Cat = Cats.FindOrAdd(Mesh);
	if (Cat.bSeen) return; // bound twice (pawn and sequence): one voice
	Cat.bSeen = true;

	// Paw heights in the mesh's own space: the cabin or sequence moving the whole cat does not count as a step.
	float Z[4], Lowest = TNumericLimits<float>::Max();
	for (int32 i = 0; i < 4; ++i)
	{
		Z[i] = Mesh->GetBoneLocation(PawBones[i], EBoneSpaces::ComponentSpace).Z;
		Lowest = FMath::Min(Lowest, Z[i]);
	}
	if (Cat.Age == 0.f)
	{
		Cat.FloorZ = Lowest;
		const float Pelvis = Mesh->GetBoneLocation(TEXT("pelvis"), EBoneSpaces::ComponentSpace).Z;
		Cat.LegLength = FMath::Max(Pelvis - Lowest, 10.f);
	}
	Cat.Age += DeltaTime;
	Cat.FloorZ = FMath::Min(Cat.FloorZ + FloorRelaxPerSecond * DeltaTime, Lowest);

	const UCatrunSfxSettings* Settings = GetDefault<UCatrunSfxSettings>();
	const float Lift = LiftFraction * Cat.LegLength, Contact = ContactFraction * Cat.LegLength;
	const float SlowRate = FMath::Max(Rate, .05f);
	Cat.SinceStep += DeltaTime;
	for (int32 i = 0; i < (Settings->bCinematicFrontPawsOnly ? 2 : 4); ++i)
	{
		FPaw& Paw = Cat.Paws[i];
		Paw.Cooldown -= DeltaTime;
		const float Height = Z[i] - Cat.FloorZ;
		if (Height > Lift) { Paw.bLifted = true; continue; }
		if (!Paw.bLifted || Height > Contact) continue;
		Paw.bLifted = false;
		if (Cat.Age < WarmupSeconds || Paw.Cooldown > 0.f || Rate <= .01f) continue;
		if (Cat.SinceStep < Settings->CinematicStepMinGap / SlowRate) continue;
		Paw.Cooldown = .12f / SlowRate;
		Cat.SinceStep = 0.f;
		UCatrunSfxLibrary::PlaySfx(this, ECatrunSfx::CatFootstep, Mesh->GetBoneLocation(PawBones[i]),
			Settings->CinematicStepVolume, PitchForRate(Rate));
	}
}
