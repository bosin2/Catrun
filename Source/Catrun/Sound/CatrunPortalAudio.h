#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "CatrunPortalAudio.generated.h"

class UAudioComponent;
class ULevelSequencePlayer;
struct FCatrunPortalScore;

UENUM()
enum class ECatrunPortalScore : uint8
{
	Departure,
	Arrival,
};

/**
 * Plays the portal cinematics' sound (hum that swells as the cat nears the portal, the jump-in pop, the arrival pop
 * and the portal closing) on the sequence's own clock. Started by the exit/arrival directors right before they play
 * the sequence; stops by itself when the sequence ends or is aborted. The LevelSequences themselves are untouched.
 */
UCLASS()
class CATRUN_API UCatrunPortalAudio : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	static void Begin(const UObject* WorldContext, ECatrunPortalScore Which);

	/** Volume of an envelope at Time (linear between points, 0 outside). */
	static float EvaluateEnvelope(const TArray<FVector2D>& Envelope, float Time);

	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void Deinitialize() override;
	virtual void Tick(float DeltaTime) override;
	virtual ETickableTickType GetTickableTickType() const override;
	virtual bool IsTickable() const override { return bActive; }
	virtual TStatId GetStatId() const override;

private:
	void Start(ECatrunPortalScore Which);
	void Stop();
	const FCatrunPortalScore* GetScore() const;
	ULevelSequencePlayer* FindPlayer() const;

	TWeakObjectPtr<UAudioComponent> Hum;
	TWeakObjectPtr<ULevelSequencePlayer> Player;
	ECatrunPortalScore Score = ECatrunPortalScore::Departure;
	float HumBaseVolume = 1.f;
	float Elapsed = 0.f;
	float LastTime = -1.f;
	bool bActive = false;
	bool bSawPlaying = false;
};
