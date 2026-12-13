#pragma once
#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "CatrunCinematicSkipSubsystem.generated.h"

class IInputProcessor;
class ULevelSequencePlayer;

/**
 * 2026-12-13 user: "a cinematic or the opening movie that was watched once can be skipped with the space bar".
 * One space-bar entry point for every presentation:
 *  - opening movie: the existing seen rule (UCatrunOpeningPlayerWidget::SkipOpening);
 *  - ending outcome: the existing seen-ending rule (UCatrunCinematicFlowComponent::SkipPreviouslySeenEnding);
 *  - level sequences (stage arrivals, transitions): skippable once the same sequence asset has played to its end
 *    before. Seen sequences persist in GameUserSettings.ini. A skip runs the rest of the sequence very fast behind a
 *    black fade, so its events and OnFinished still fire exactly as on a normal finish.
 * Ending and elevator sequences are left to their own flows (they own their players frame by frame).
 */
UCLASS()
class CATRUN_API UCatrunCinematicSkipSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;

	/** Space bar. True when something was skipped (the key is then consumed). */
	UFUNCTION(BlueprintCallable, Category="Catrun|Cinematic") bool TrySkip();

	UFUNCTION(BlueprintPure, Category="Catrun|Cinematic") static bool IsSequenceSeen(const FString& SequencePath);
	/** Sequences being watched right now (for checks). */
	UFUNCTION(BlueprintPure, Category="Catrun|Cinematic") TArray<FString> GetPlayingSequences() const;
	static void MarkSequenceSeen(const FString& SequencePath);
	static bool IsSelfManagedSequence(const FString& SequencePath);

private:
	struct FTracked
	{
		FString Path;
		double LastSeconds = 0.;
		double DurationSeconds = 0.;
		bool bSkipping = false;
	};
	TMap<TWeakObjectPtr<ULevelSequencePlayer>, FTracked> Tracked;
	TSharedPtr<IInputProcessor> InputProcessor;
	bool bFadeInPending = false;
	void FadeCamera(bool bToBlack) const;
};
