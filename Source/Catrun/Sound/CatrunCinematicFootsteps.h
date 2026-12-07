#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "CatrunCinematicFootsteps.generated.h"

class USkeletalMeshComponent;

/**
 * Cat paw steps during cinematics (user, 2026-12-07). Gameplay steps come from UCatrunCatStateComponent's timer,
 * which is silent while a cinematic holds the cat (movement mode None). Here the four paw bones are watched instead:
 * a paw that lifts and comes back down to the floor plays ECatrunSfx::CatFootstep at the paw.
 *
 * Watched: the player cat while a cinematic holds it (elevator, ending), and the cats bound with the tag
 * CatrunCinematicCat in a playing level sequence (portal departure/arrival). Sequences, maps and Blueprints are untouched.
 * Slow motion in the portal sequences is made with the animation section play rate; that rate slows the step
 * sound too (lower pitch = slower playback). Never reaches armor hearing (no EmitSound).
 */
UCLASS()
class CATRUN_API UCatrunCinematicFootsteps : public UTickableWorldSubsystem
{
	GENERATED_BODY()

public:
	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;

	/** Pitch for a step at this animation play rate (1 = normal; 0.2 = the slow-motion paw touch). */
	static float PitchForRate(float Rate);

private:
	struct FPaw
	{
		bool bLifted = false;
		float Cooldown = 0.f;
	};
	struct FCat
	{
		FPaw Paws[4];
		float FloorZ = 0.f;
		float LegLength = 0.f;
		float Age = 0.f;
		float SinceStep = 100.f;
		bool bSeen = false;
	};

	void Watch(USkeletalMeshComponent* Mesh, float Rate, float DeltaTime);

	TMap<TWeakObjectPtr<USkeletalMeshComponent>, FCat> Cats;
};
