#include "Speedrun/CatrunSpeedrunSubsystem.h"
#include "LevelFlow/CatrunLevelFlow.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "Framework/Application/IInputProcessor.h"
#include "Framework/Application/SlateApplication.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "Kismet/GameplayStatics.h"

DEFINE_LOG_CATEGORY_STATIC(LogCatrunSpeedrun, Log, All);

namespace
{
	const FString SpeedrunSlot(TEXT("CatrunSpeedrun"));
	constexpr int32 SpeedrunUser = 0;

	/** Marks the first real player input after a load. Escape (menu), Tab (map) and mouse clicks do not move the cat. */
	class FCatrunSpeedrunInputProbe final : public IInputProcessor
	{
	public:
		explicit FCatrunSpeedrunInputProbe(UCatrunSpeedrunSubsystem* InOwner) : Owner(InOwner) {}
		virtual void Tick(const float, FSlateApplication&, TSharedRef<ICursor>) override {}
		virtual bool HandleKeyDownEvent(FSlateApplication&, const FKeyEvent& Event) override
		{
			const FKey Key = Event.GetKey();
			if (Key != EKeys::Escape && Key != EKeys::Tab && Key != EKeys::Gamepad_Special_Right && Key != EKeys::Gamepad_Special_Left
				&& !Key.IsMouseButton())
				if (auto* Subsystem = Owner.Get()) Subsystem->bInputSeen = true;
			return false;
		}
		virtual bool HandleAnalogInputEvent(FSlateApplication&, const FAnalogInputEvent& Event) override
		{
			if (FMath::Abs(Event.GetAnalogValue()) > .35f)
				if (auto* Subsystem = Owner.Get()) Subsystem->bInputSeen = true;
			return false;
		}
		virtual const TCHAR* GetDebugName() const override { return TEXT("CatrunSpeedrunInputProbe"); }
	private:
		TWeakObjectPtr<UCatrunSpeedrunSubsystem> Owner;
	};

	int32 ToMs(double Seconds) { return FMath::Max(0, FMath::RoundToInt32(Seconds * 1000.)); }
}

#if !UE_BUILD_SHIPPING
static FAutoConsoleCommandWithWorld CmdSpeedrunUnlock(TEXT("catrun.Speedrun.DebugUnlock"),
	TEXT("Development only: treat speedrun mode as unlocked for this session."),
	FConsoleCommandWithWorldDelegate::CreateLambda([](UWorld* World)
	{
		if (auto* Subsystem = UCatrunSpeedrunSubsystem::Get(World)) Subsystem->bDebugUnlocked = true;
	}));
static FAutoConsoleCommandWithWorld CmdSpeedrunGoal(TEXT("catrun.Speedrun.DebugGoal"),
	TEXT("Development only: finish the current speedrun stage as if its goal was reached."),
	FConsoleCommandWithWorldDelegate::CreateLambda([](UWorld* World) { UCatrunSpeedrunSubsystem::NotifyStageGoal(World); }));
#endif

UCatrunSpeedrunSubsystem* UCatrunSpeedrunSubsystem::Get(const UObject* Context)
{
	const UWorld* World = GEngine ? GEngine->GetWorldFromContextObject(Context, EGetWorldErrorMode::ReturnNull) : nullptr;
	const UGameInstance* Instance = World ? World->GetGameInstance() : nullptr;
	return Instance ? Instance->GetSubsystem<UCatrunSpeedrunSubsystem>() : nullptr;
}

bool UCatrunSpeedrunSubsystem::IsSpeedrunWorld(const UObject* Context)
{
	const auto* Subsystem = Get(Context);
	if (!Subsystem || !Subsystem->IsActive()) return false;
	const UWorld* World = GEngine ? GEngine->GetWorldFromContextObject(Context, EGetWorldErrorMode::ReturnNull) : nullptr;
	const int32 Stage = StageIndexForWorld(World);
	return Stage != INDEX_NONE && Stage >= Subsystem->GetFirstStage() && Stage <= Subsystem->GetLastStage();
}

void UCatrunSpeedrunSubsystem::NotifyStageGoal(const UObject* Context)
{
	auto* Subsystem = Get(Context);
	UWorld* World = GEngine ? GEngine->GetWorldFromContextObject(Context, EGetWorldErrorMode::ReturnNull) : nullptr;
	if (!Subsystem || !World || !Subsystem->IsActive() || Subsystem->bFinished) return;
	const int32 Stage = StageIndexForWorld(World);
	if (Stage != Subsystem->RunStage || Subsystem->SegmentDone[Stage]) return;
	Subsystem->FinishStage(*World);
}

void UCatrunSpeedrunSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	if (FSlateApplication::IsInitialized())
	{
		InputProbe = MakeShared<FCatrunSpeedrunInputProbe>(this);
		FSlateApplication::Get().RegisterInputPreProcessor(InputProbe);
	}
}

void UCatrunSpeedrunSubsystem::Deinitialize()
{
	if (InputProbe && FSlateApplication::IsInitialized()) FSlateApplication::Get().UnregisterInputPreProcessor(InputProbe);
	InputProbe.Reset();
	Super::Deinitialize();
}

bool UCatrunSpeedrunSubsystem::IsUnlocked()
{
	if (bDebugUnlocked) return true;
	auto* Session = GetGameInstance() ? GetGameInstance()->GetSubsystem<UCatrunFlowSession>() : nullptr;
	return Session && Session->HasSeenAnyEnding();
}

FName UCatrunSpeedrunSubsystem::StageIdFor(int32 Index)
{
	switch (Index)
	{
	case 0: return TEXT("Stage1");
	case 1: return TEXT("Stage2");
	case 2: return TEXT("Stage3");
	default: return NAME_None;
	}
}

int32 UCatrunSpeedrunSubsystem::StageIndexFor(FName StageId)
{
	for (int32 Stage = 0; Stage < 3; ++Stage) if (StageIdFor(Stage) == StageId) return Stage;
	return INDEX_NONE;
}

int32 UCatrunSpeedrunSubsystem::StageIndexForWorld(const UWorld* World)
{
	if (!World) return INDEX_NONE;
	const auto* Settings = GetDefault<UCatrunLevelFlowSettings>();
	const int32 Index = Settings->FindStageIndex(World->GetOutermost()->GetName());
	if (!Settings->Stages.IsValidIndex(Index)) return INDEX_NONE;
	const FName StageId = Settings->Stages[Index].StageId;
	for (int32 Stage = 0; Stage < 3; ++Stage) if (StageIdFor(Stage) == StageId) return Stage;
	return INDEX_NONE;
}

double UCatrunSpeedrunSubsystem::GetTotalSeconds() const
{
	double Total = 0.;
	for (int32 Index = GetFirstStage(); Index <= GetLastStage(); ++Index) Total += Segments[Index];
	return Total;
}

FString UCatrunSpeedrunSubsystem::FormatTime(double Seconds, bool bCentiseconds)
{
	const int32 Ms = ToMs(Seconds);
	const int32 Hours = Ms / 3600000, Minutes = Ms / 60000 % 60, Secs = Ms / 1000 % 60, Centis = Ms / 10 % 100;
	FString Result = Hours > 0 ? FString::Printf(TEXT("%d:%02d:%02d"), Hours, Minutes, Secs) : FString::Printf(TEXT("%d:%02d"), Minutes, Secs);
	if (bCentiseconds) Result += FString::Printf(TEXT(".%02d"), Centis);
	return Result;
}

FString UCatrunSpeedrunSubsystem::FormatDelta(double Seconds)
{
	const int32 Ms = FMath::RoundToInt32(Seconds * 1000.);
	const TCHAR* Sign = Ms > 0 ? TEXT("+") : Ms < 0 ? TEXT("-") : TEXT("±");
	const int32 Abs = FMath::Abs(Ms);
	if (Abs < 60000) return FString::Printf(TEXT("%s%d.%02d"), Sign, Abs / 1000, Abs / 10 % 100);
	return FString(Sign) + FormatTime(Abs / 1000.);
}

UCatrunSpeedrunSave* UCatrunSpeedrunSubsystem::GetRecords()
{
	if (!Records)
	{
		if (UGameplayStatics::DoesSaveGameExist(SpeedrunSlot, SpeedrunUser))
			Records = Cast<UCatrunSpeedrunSave>(UGameplayStatics::LoadGameFromSlot(SpeedrunSlot, SpeedrunUser));
		if (!Records) Records = NewObject<UCatrunSpeedrunSave>(this);
		Records->Normalize();
	}
	return Records;
}

void UCatrunSpeedrunSubsystem::SaveRecords()
{
	if (!Records) return;
	if (!UGameplayStatics::SaveGameToSlot(Records, SpeedrunSlot, SpeedrunUser))
		UE_LOG(LogCatrunSpeedrun, Error, TEXT("Speedrun records could not be saved."));
}

bool UCatrunSpeedrunSubsystem::ShouldShowUnlockNotice()
{
	return IsUnlocked() && !GetRecords()->bUnlockNoticeShown;
}

void UCatrunSpeedrunSubsystem::MarkUnlockNoticeShown()
{
	GetRecords()->bUnlockNoticeShown = true;
	if (!bDebugUnlocked) SaveRecords();
}

void UCatrunSpeedrunSubsystem::ResetClock()
{
	for (int32 Index = 0; Index < 3; ++Index) { Segments[Index] = 0.; SegmentDone[Index] = false; }
	bAwaitingInput = bRunning = bFinished = false;
}

bool UCatrunSpeedrunSubsystem::StartFullRun(const UObject* Context) { return BeginAttempt(Context, ECatrunSpeedrunMode::FullRun, 0); }

bool UCatrunSpeedrunSubsystem::StartStage(const UObject* Context, int32 StageIndex)
{
	return StageIndex >= 0 && StageIndex < 3 && BeginAttempt(Context, ECatrunSpeedrunMode::SingleStage, StageIndex);
}

bool UCatrunSpeedrunSubsystem::RestartAttempt(const UObject* Context)
{
	if (!IsActive()) return false;
	return BeginAttempt(Context, Mode, Mode == ECatrunSpeedrunMode::FullRun ? 0 : RunStage);
}

bool UCatrunSpeedrunSubsystem::BeginAttempt(const UObject* Context, ECatrunSpeedrunMode NewMode, int32 Stage)
{
	// LevelFlow rejects a second travel while one is in flight.
	if (!IsUnlocked()) return false;
	const ECatrunSpeedrunMode PreviousMode = Mode;
	const int32 PreviousStage = RunStage;
	Mode = NewMode;
	RunStage = Stage;
	if (!TravelToStage(Context, Stage))
	{
		Mode = PreviousMode;
		RunStage = PreviousStage;
		return false;
	}
	ResetClock();
	bCaughtPending = bResultPendingForMenu = bOpenPanelOnMenu = false;
	LastResult = FCatrunSpeedrunResult();
	auto* Save = GetRecords();
	for (int32 Index = 0; Index < 3; ++Index)
	{
		CompareStageMs[Index] = Save->GetBestStageMs(Index);
		CompareFullSegmentMs[Index] = Save->FullRuns.Num() ? Save->FullRuns[0].SegmentMs[Index] : -1;
	}
	CompareFullTotalMs = Save->GetBestFullMs();
	UE_LOG(LogCatrunSpeedrun, Log, TEXT("Speedrun attempt: %s from %s"),
		Mode == ECatrunSpeedrunMode::FullRun ? TEXT("full run") : TEXT("single stage"), *StageIdFor(Stage).ToString());
	return true;
}

bool UCatrunSpeedrunSubsystem::TravelToStage(const UObject* Context, int32 Stage)
{
	auto* Flow = UCatrunLevelFlowSubsystem::Get(Context);
	if (!Flow) return false;
	UGameplayStatics::SetGamePaused(Context, false);
	bTravelPending = Flow->TravelToSpeedrunStage(StageIdFor(Stage));
	const bool bAccepted = bTravelPending;
	return bAccepted;
}

bool UCatrunSpeedrunSubsystem::ReturnToSpeedrunMenu(const UObject* Context)
{
	auto* Flow = UCatrunLevelFlowSubsystem::Get(Context);
	if (!Flow) return false;
	UGameplayStatics::SetGamePaused(Context, false);
	return Flow->ReturnToMenuForSpeedrun();
}

void UCatrunSpeedrunSubsystem::Abandon()
{
	Mode = ECatrunSpeedrunMode::None;
	ResetClock();
	bCaughtPending = false;
}

void UCatrunSpeedrunSubsystem::OnWorldArrived(UWorld& World)
{
	bTravelPending = false;
	bInputSeen = false;
	const auto* Flow = World.GetSubsystem<UCatrunLevelFlowSubsystem>();
	if (Flow && Flow->IsMainMenuWorld())
	{
		if (IsActive())
		{
			bOpenPanelOnMenu = true;
			UE_LOG(LogCatrunSpeedrun, Log, TEXT("Speedrun attempt left for the menu (%s)."), bFinished ? TEXT("finished") : TEXT("abandoned"));
		}
		Abandon();
		return;
	}
	if (!IsActive()) return;
	const int32 Stage = StageIndexForWorld(&World);
	bool bKeep = Stage != INDEX_NONE && !bFinished;
	if (bKeep && Stage != RunStage)
	{
		// A full run moves on only after the previous stage's goal; anything else leaves the attempt.
		bKeep = Mode == ECatrunSpeedrunMode::FullRun && Stage == RunStage + 1 && SegmentDone[RunStage];
		if (bKeep) RunStage = Stage;
	}
	if (!bKeep)
	{
		UE_LOG(LogCatrunSpeedrun, Log, TEXT("Speedrun attempt ended by an unexpected map: %s"), *World.GetOutermost()->GetName());
		Abandon();
		return;
	}
	bAwaitingInput = true;
	bRunning = false;
}

bool UCatrunSpeedrunSubsystem::ConsumeCaughtNotice()
{
	const bool bResult = bCaughtPending;
	bCaughtPending = false;
	return bResult;
}

bool UCatrunSpeedrunSubsystem::ConsumeOpenPanelOnMenu()
{
	const bool bResult = bOpenPanelOnMenu;
	bOpenPanelOnMenu = false;
	return bResult;
}

void UCatrunSpeedrunSubsystem::WorldTick(UWorld& World, float DeltaSeconds, bool bAdvancing)
{
	if (!IsActive() || bFinished || StageIndexForWorld(&World) != RunStage || SegmentDone[RunStage]) return;
	if (!bAdvancing)
	{
		bInputSeen = false;
		return;
	}
	if (bAwaitingInput)
	{
		const auto* PC = UGameplayStatics::GetPlayerController(&World, 0);
		const APawn* Pawn = PC ? PC->GetPawn() : nullptr;
		const bool bHeldMove = Pawn && !Pawn->GetLastMovementInputVector().IsNearlyZero();
		if (bInputSeen || bHeldMove)
		{
			bAwaitingInput = false;
			bRunning = true;
		}
		bInputSeen = false;
		return;
	}
	if (bRunning && FMath::IsFinite(DeltaSeconds) && DeltaSeconds > 0.f) Segments[RunStage] += DeltaSeconds;
}

void UCatrunSpeedrunSubsystem::FinishStage(UWorld& World)
{
	SegmentDone[RunStage] = true;
	bRunning = bAwaitingInput = false;
	UE_LOG(LogCatrunSpeedrun, Log, TEXT("Speedrun %s done: %s"), *StageIdFor(RunStage).ToString(), *FormatTime(Segments[RunStage]));
	if (Mode == ECatrunSpeedrunMode::SingleStage || RunStage == 2) FinishAttempt(World);
}

void UCatrunSpeedrunSubsystem::FinishAttempt(UWorld& World)
{
	bFinished = true;
	auto* Save = GetRecords();
	const FDateTime Now = FDateTime::UtcNow();
	FCatrunSpeedrunResult Result;
	Result.bValid = true;
	Result.Mode = Mode;
	Result.StageIndex = RunStage;
	if (Mode == ECatrunSpeedrunMode::FullRun)
	{
		FCatrunSpeedrunFullRecord Run;
		Run.DateUtc = Now;
		for (int32 Index = 0; Index < 3; ++Index)
		{
			Result.SegmentMs[Index] = ToMs(Segments[Index]);
			Result.PreviousBestStageMs[Index] = Save->GetBestStageMs(Index);
			Result.bNewStageBest[Index] = Result.PreviousBestStageMs[Index] < 0 || Result.SegmentMs[Index] < Result.PreviousBestStageMs[Index];
			Run.SegmentMs.Add(Result.SegmentMs[Index]);
			Result.TotalMs += Result.SegmentMs[Index];
			FCatrunSpeedrunStageRecord Stage;
			Stage.Ms = Result.SegmentMs[Index];
			Stage.DateUtc = Now;
			Stage.bFromFullRun = true;
			Save->InsertStage(Index, Stage);
		}
		Run.TotalMs = Result.TotalMs;
		Result.PreviousBestTotalMs = Save->GetBestFullMs();
		Result.bNewBest = Result.PreviousBestTotalMs < 0 || Result.TotalMs < Result.PreviousBestTotalMs;
		Result.Rank = Save->InsertFull(Run);
		bResultPendingForMenu = true;
	}
	else
	{
		Result.SegmentMs[RunStage] = Result.TotalMs = ToMs(Segments[RunStage]);
		Result.PreviousBestTotalMs = Result.PreviousBestStageMs[RunStage] = Save->GetBestStageMs(RunStage);
		Result.bNewBest = Result.bNewStageBest[RunStage] = Result.PreviousBestTotalMs < 0 || Result.TotalMs < Result.PreviousBestTotalMs;
		FCatrunSpeedrunStageRecord Stage;
		Stage.Ms = Result.TotalMs;
		Stage.DateUtc = Now;
		Result.Rank = Save->InsertStage(RunStage, Stage);
	}
	LastResult = Result;
	SaveRecords();
	UE_LOG(LogCatrunSpeedrun, Log, TEXT("Speedrun finished: %s (rank %d, new best %d)"), *FormatTime(Result.TotalMs / 1000.), Result.Rank, Result.bNewBest);
}
