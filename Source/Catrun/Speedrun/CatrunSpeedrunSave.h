#pragma once
#include "CoreMinimal.h"
#include "GameFramework/SaveGame.h"
#include "CatrunSpeedrunSave.generated.h"

/** One completed Stage1 -> Stage3 run. Segment times are stage play time only. */
USTRUCT(BlueprintType)
struct CATRUN_API FCatrunSpeedrunFullRecord
{
	GENERATED_BODY()
	UPROPERTY(SaveGame, BlueprintReadOnly) int32 TotalMs = 0;
	UPROPERTY(SaveGame, BlueprintReadOnly) TArray<int32> SegmentMs;
	UPROPERTY(SaveGame, BlueprintReadOnly) FDateTime DateUtc;
};

/** One stage time, from a single-stage challenge or a segment of a full run. */
USTRUCT(BlueprintType)
struct CATRUN_API FCatrunSpeedrunStageRecord
{
	GENERATED_BODY()
	UPROPERTY(SaveGame, BlueprintReadOnly) int32 Ms = 0;
	UPROPERTY(SaveGame, BlueprintReadOnly) FDateTime DateUtc;
	UPROPERTY(SaveGame, BlueprintReadOnly) bool bFromFullRun = false;
};

USTRUCT(BlueprintType)
struct CATRUN_API FCatrunSpeedrunStageBoard
{
	GENERATED_BODY()
	UPROPERTY(SaveGame, BlueprintReadOnly) TArray<FCatrunSpeedrunStageRecord> Records;
};

/** Separate slot ("CatrunSpeedrun"). The story progress slot is never read or written by speedrun play. */
UCLASS()
class CATRUN_API UCatrunSpeedrunSave : public USaveGame
{
	GENERATED_BODY()
public:
	static constexpr int32 MaxRecords = 20;
	static constexpr int32 StageCount = 3;
	UPROPERTY(SaveGame) int32 SchemaVersion = 1;
	UPROPERTY(SaveGame) bool bUnlockNoticeShown = false;
	/** Fastest first, at most MaxRecords. */
	UPROPERTY(SaveGame) TArray<FCatrunSpeedrunFullRecord> FullRuns;
	/** Index 0..2 = Stage1..Stage3. Fastest first, at most MaxRecords each. */
	UPROPERTY(SaveGame) TArray<FCatrunSpeedrunStageBoard> Stages;

	void Normalize();
	/** Returns the record's rank (0-based) or INDEX_NONE when it did not make the board. */
	int32 InsertFull(const FCatrunSpeedrunFullRecord& Record);
	int32 InsertStage(int32 StageIndex, const FCatrunSpeedrunStageRecord& Record);
	int32 GetBestFullMs() const { return FullRuns.Num() ? FullRuns[0].TotalMs : -1; }
	int32 GetBestStageMs(int32 StageIndex) const;
};
