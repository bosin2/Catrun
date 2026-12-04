#pragma once

#include "CoreMinimal.h"
#include "GameFramework/SaveGame.h"
#include "CatrunProgressSave.generated.h"

/** Stage-start progress, chapter unlocks, Stage1 clock and persistent cinematic history. */
UCLASS()
class CATRUN_API UCatrunProgressSave : public USaveGame
{
	GENERATED_BODY()
public:
	// UE delta serialization omitted the default version in existing schema 3 slots.
	static constexpr int32 StageClockSchemaVersion = 4;
	static constexpr int32 CinematicSchemaVersion = 5;
	static constexpr int32 CurrentSchemaVersion = CinematicSchemaVersion;
	static constexpr int32 MaxRemainingMs = 86400000;
	static constexpr int32 AllPuzzleBits = 7;
	static constexpr int32 AllEndingBits = 3;
	UPROPERTY(SaveGame) int32 SchemaVersion = 3;
	UPROPERTY(SaveGame) FName StageId;
	UPROPERTY(SaveGame) FName HighestUnlockedStageId;
	UPROPERTY(SaveGame) FDateTime SavedAtUtc;
	UPROPERTY(SaveGame) bool bTutorialOnboardingCompleted = false;
	UPROPERTY(SaveGame) bool bOpeningSeen = false;
	/** Bit 0: ending A (leave), bit 1: ending B (stay). Other endings are not authored. */
	UPROPERTY(SaveGame) int32 EndingsSeen = 0;
	UPROPERTY(SaveGame) int32 Stage1RemainingMs = -1;
	// Legacy v4 tags stay readable. New checkpoints leave them at these defaults.
	UPROPERTY(SaveGame) int32 Stage2RemainingMs = -1;
	UPROPERTY(SaveGame) int32 Stage2SolvedMask = 0;
	bool IsSupported() const;
	/** Watching a cinematic at the menu must not manufacture a playable checkpoint. */
	bool IsCinematicProfileOnly() const;
	bool HasCompletedOnboarding() const { return SchemaVersion >= 2 && bTutorialOnboardingCompleted; }
	static const UCatrunProgressSave* Decode(const TArray<uint8>& Data);
};
