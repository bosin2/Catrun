#pragma once
#include "CoreMinimal.h"
#include "Subsystems/GameInstanceSubsystem.h"
#include "Speedrun/CatrunSpeedrunSave.h"
#include "CatrunSpeedrunSubsystem.generated.h"

class IInputProcessor;
class UWorld;

UENUM(BlueprintType)
enum class ECatrunSpeedrunMode : uint8 { None, FullRun, SingleStage };

/** Result of a finished attempt. Deltas compare with the records as they were before this attempt. */
struct CATRUN_API FCatrunSpeedrunResult
{
	bool bValid = false;
	ECatrunSpeedrunMode Mode = ECatrunSpeedrunMode::None;
	int32 StageIndex = 0; // single-stage challenge only
	int32 TotalMs = 0;
	int32 SegmentMs[3] = {0, 0, 0};
	int32 PreviousBestTotalMs = -1;           // full PB (full run) or stage best (single stage)
	int32 PreviousBestStageMs[3] = {-1, -1, -1};
	bool bNewBest = false;
	bool bNewStageBest[3] = {false, false, false};
	int32 Rank = INDEX_NONE;
};

/**
 * Speedrun mode. Lives for the whole game session and owns the attempt state, its clock and the record slot.
 * Story progress is never written: speedrun travel is untracked, so the story checkpoints stay as they were.
 * The clock only runs while UCatrunLevelFlowSubsystem::IsGameplayTimeAdvancing() is true (no loading, cutscene,
 * catch, fade or menu) and, after each map load, only from the player's first input.
 */
UCLASS()
class CATRUN_API UCatrunSpeedrunSubsystem : public UGameInstanceSubsystem
{
	GENERATED_BODY()
public:
	static UCatrunSpeedrunSubsystem* Get(const UObject* WorldContextObject);
	/** True while an attempt (running or finished, before returning to the menu) owns this world's stage. */
	static bool IsSpeedrunWorld(const UObject* WorldContextObject);
	/** Story time limits are disabled for the whole attempt. */
	static bool SuppressesStoryClock(const UObject* WorldContextObject) { return IsSpeedrunWorld(WorldContextObject); }
	/** Hooks: a stage's goal presentation (portal, elevator, ending) is starting. Ignored outside speedrun. */
	static void NotifyStageGoal(const UObject* WorldContextObject);

	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;

	bool IsUnlocked();
	bool IsActive() const { return Mode != ECatrunSpeedrunMode::None; }
	bool IsFinished() const { return bFinished; }
	ECatrunSpeedrunMode GetMode() const { return Mode; }

	bool StartFullRun(const UObject* WorldContextObject);
	bool StartStage(const UObject* WorldContextObject, int32 StageIndex);
	/** ESC restart / result "다시하기": the whole attempt from zero. */
	bool RestartAttempt(const UObject* WorldContextObject);
	/** Result "메뉴로 돌아가기": back to the menu, where the speedrun panel opens. */
	bool ReturnToSpeedrunMenu(const UObject* WorldContextObject);

	// Driven by UCatrunSpeedrunWorldSubsystem.
	void OnWorldArrived(UWorld& World);
	void WorldTick(UWorld& World, float DeltaSeconds, bool bAdvancing);
	void NoteCatch() { bCaughtPending = true; }
	bool ConsumeCaughtNotice();
	bool ConsumeOpenPanelOnMenu();

	// HUD data.
	int32 GetRunStage() const { return RunStage; }
	int32 GetFirstStage() const { return Mode == ECatrunSpeedrunMode::SingleStage ? RunStage : 0; }
	int32 GetLastStage() const { return Mode == ECatrunSpeedrunMode::SingleStage ? RunStage : 2; }
	double GetSegmentSeconds(int32 Index) const { return Index >= 0 && Index < 3 ? Segments[Index] : 0.; }
	bool IsSegmentDone(int32 Index) const { return Index >= 0 && Index < 3 && SegmentDone[Index]; }
	double GetTotalSeconds() const;
	bool IsClockRunning() const { return bRunning; }
	/** Snapshot of the records when the attempt started (comparison base). */
	int32 GetCompareStageMs(int32 Index) const { return Index >= 0 && Index < 3 ? CompareStageMs[Index] : -1; }
	int32 GetCompareFullSegmentMs(int32 Index) const { return Index >= 0 && Index < 3 ? CompareFullSegmentMs[Index] : -1; }
	int32 GetCompareFullTotalMs() const { return CompareFullTotalMs; }

	const FCatrunSpeedrunResult& GetLastResult() const { return LastResult; }
	bool HasPendingMenuResult() const { return bResultPendingForMenu; }
	void ClearPendingMenuResult() { bResultPendingForMenu = false; }

	UCatrunSpeedrunSave* GetRecords();
	bool ShouldShowUnlockNotice();
	void MarkUnlockNoticeShown();

	static FName StageIdFor(int32 Index);
	static int32 StageIndexFor(FName StageId);
	static int32 StageIndexForWorld(const UWorld* World);
	static FString FormatTime(double Seconds, bool bCentiseconds = true);
	static FString FormatDelta(double Seconds);

	/** Development aid (not shipped): treat speedrun as unlocked without an ending in the save. */
	bool bDebugUnlocked = false;
	/** Input seen by the probe since gameplay last stopped advancing. */
	bool bInputSeen = false;

private:
	bool BeginAttempt(const UObject* Context, ECatrunSpeedrunMode NewMode, int32 Stage);
	bool TravelToStage(const UObject* Context, int32 Stage);
	void ResetClock();
	void FinishStage(UWorld& World);
	void FinishAttempt(UWorld& World);
	void SaveRecords();
	void Abandon();

	ECatrunSpeedrunMode Mode = ECatrunSpeedrunMode::None;
	int32 RunStage = 0;
	double Segments[3] = {0., 0., 0.};
	bool SegmentDone[3] = {false, false, false};
	bool bAwaitingInput = false;
	bool bRunning = false;
	bool bFinished = false;
	bool bCaughtPending = false;
	bool bOpenPanelOnMenu = false;
	bool bResultPendingForMenu = false;
	bool bTravelPending = false;
	int32 CompareStageMs[3] = {-1, -1, -1};
	int32 CompareFullSegmentMs[3] = {-1, -1, -1};
	int32 CompareFullTotalMs = -1;
	FCatrunSpeedrunResult LastResult;
	UPROPERTY(Transient) TObjectPtr<UCatrunSpeedrunSave> Records;
	TSharedPtr<IInputProcessor> InputProbe;
};
