#include "LevelFlow/CatrunCinematicSkipSubsystem.h"

#include "Camera/PlayerCameraManager.h"
#include "Engine/World.h"
#include "Framework/Application/IInputProcessor.h"
#include "Framework/Application/SlateApplication.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "LevelFlow/CatrunCinematicFlowComponent.h"
#include "LevelSequence.h"
#include "LevelSequencePlayer.h"
#include "Misc/ConfigCacheIni.h"
#include "UI/CatrunOpeningPlayerWidget.h"
#include "UObject/UObjectIterator.h"

DEFINE_LOG_CATEGORY_STATIC(LogCatrunCinematicSkip, Log, All);

namespace
{
	const TCHAR* SeenSection = TEXT("/Script/Catrun.CatrunCinematicSkip");
	const TCHAR* SeenKey = TEXT("SeenSequences");
	constexpr double FastForwardSeconds = .12;   // the rest of a skipped sequence plays in about this long
	constexpr double EndToleranceSeconds = .25;  // a stop this close to the end counts as watched to the end

	class FCinematicSkipInputProcessor : public IInputProcessor
	{
	public:
		explicit FCinematicSkipInputProcessor(UCatrunCinematicSkipSubsystem* InOwner) : Owner(InOwner) {}
		virtual void Tick(const float, FSlateApplication&, TSharedRef<ICursor>) override {}
		virtual bool HandleKeyDownEvent(FSlateApplication&, const FKeyEvent& Event) override
		{
			if (Event.GetKey() != EKeys::SpaceBar || Event.IsRepeat()) return false;
			UCatrunCinematicSkipSubsystem* Self = Owner.Get();
			return Self && Self->TrySkip();
		}
		virtual const TCHAR* GetDebugName() const override { return TEXT("CatrunCinematicSkip"); }
	private:
		TWeakObjectPtr<UCatrunCinematicSkipSubsystem> Owner;
	};

	FString SequencePathOf(const ULevelSequencePlayer& Player)
	{
		const UMovieSceneSequence* Sequence = Player.GetSequence();
		return Sequence ? Sequence->GetPathName() : FString();
	}
}

bool UCatrunCinematicSkipSubsystem::ShouldCreateSubsystem(UObject* Outer) const
{
	const UWorld* World = Cast<UWorld>(Outer);
	return World && (World->WorldType == EWorldType::Game || World->WorldType == EWorldType::PIE);
}

void UCatrunCinematicSkipSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	if (FSlateApplication::IsInitialized())
	{
		InputProcessor = MakeShared<FCinematicSkipInputProcessor>(this);
		FSlateApplication::Get().RegisterInputPreProcessor(InputProcessor);
	}
}

void UCatrunCinematicSkipSubsystem::Deinitialize()
{
	if (InputProcessor && FSlateApplication::IsInitialized()) FSlateApplication::Get().UnregisterInputPreProcessor(InputProcessor);
	InputProcessor.Reset();
	Tracked.Reset();
	Super::Deinitialize();
}

TStatId UCatrunCinematicSkipSubsystem::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UCatrunCinematicSkipSubsystem, STATGROUP_Tickables);
}

bool UCatrunCinematicSkipSubsystem::IsSelfManagedSequence(const FString& Path)
{
	// Ending sequences belong to UCatrunCinematicFlowComponent (its own seen-ending skip); portal / opening sets are ours.
	return Path.Contains(TEXT("/ClaudeEnding")) || Path.Contains(TEXT("/Cinematics/BlackCatEnding/"))
		|| Path.Contains(TEXT("/Cinematics/ElevatorTransition/"));
}

bool UCatrunCinematicSkipSubsystem::IsSequenceSeen(const FString& Path)
{
	TArray<FString> Seen;
	if (GConfig) GConfig->GetArray(SeenSection, SeenKey, Seen, GGameUserSettingsIni);
	return Seen.Contains(Path);
}

void UCatrunCinematicSkipSubsystem::MarkSequenceSeen(const FString& Path)
{
	if (!GConfig || Path.IsEmpty()) return;
	TArray<FString> Seen;
	GConfig->GetArray(SeenSection, SeenKey, Seen, GGameUserSettingsIni);
	if (Seen.Contains(Path)) return;
	Seen.Add(Path);
	GConfig->SetArray(SeenSection, SeenKey, Seen, GGameUserSettingsIni);
	GConfig->Flush(false, GGameUserSettingsIni);
	UE_LOG(LogCatrunCinematicSkip, Log, TEXT("Watched to the end, skippable from now on: %s"), *Path);
}

void UCatrunCinematicSkipSubsystem::Tick(float)
{
	UWorld* World = GetWorld();
	for (TObjectIterator<ULevelSequencePlayer> It; It; ++It)
	{
		ULevelSequencePlayer* Player = *It;
		if (!IsValid(Player) || Player->GetWorld() != World || !Player->IsPlaying() || Tracked.Contains(Player)) continue;
		const FString Path = SequencePathOf(*Player);
		if (Path.IsEmpty() || IsSelfManagedSequence(Path)) continue;
		Tracked.Add(Player, { Path, 0., Player->GetDuration().AsSeconds(), false });
	}
	bool bAnySkipping = false;
	for (auto It = Tracked.CreateIterator(); It; ++It)
	{
		ULevelSequencePlayer* Player = It.Key().Get();
		FTracked& State = It.Value();
		if (Player && Player->IsPlaying())
		{
			State.LastSeconds = (Player->GetCurrentTime().AsSeconds() - Player->GetStartTime().AsSeconds());
			bAnySkipping |= State.bSkipping;
			continue;
		}
		// Stopped (or paused at its end): a natural run to the end makes it skippable next time.
		if (Player && !State.bSkipping)
		{
			const double At = Player->GetCurrentTime().AsSeconds() - Player->GetStartTime().AsSeconds();
			if (FMath::Max(At, State.LastSeconds) >= State.DurationSeconds - EndToleranceSeconds) MarkSequenceSeen(State.Path);
		}
		if (Player && State.bSkipping) Player->SetPlayRate(1.f);
		It.RemoveCurrent();
	}
	if (bFadeInPending && !bAnySkipping)
	{
		bFadeInPending = false;
		FadeCamera(false);
	}
}

bool UCatrunCinematicSkipSubsystem::TrySkip()
{
	UWorld* World = GetWorld();
	if (!World || World->bIsTearingDown) return false;
	for (TObjectIterator<UCatrunOpeningPlayerWidget> It; It; ++It)
		if (It->GetWorld() == World && It->CanSkipOpening() && It->SkipOpening()) return true;
	for (TObjectIterator<UCatrunCinematicFlowComponent> It; It; ++It)
	{
		UCatrunCinematicFlowComponent* Flow = *It;
		if (Flow->GetWorld() != World || Flow->GetPhase() != ECatrunCinematicPhase::Outcome || !Flow->CanSkipSelectedEnding()) continue;
		const int32 Id = Flow->GetPlaybackId();
		if (Flow->SkipPreviouslySeenEnding(Id)) { Flow->ReturnToMenuAfterEnding(Id); return true; }
	}
	bool bSkipped = false;
	for (auto& Pair : Tracked)
	{
		ULevelSequencePlayer* Player = Pair.Key.Get();
		FTracked& State = Pair.Value;
		if (!Player || !Player->IsPlaying() || State.bSkipping || !IsSequenceSeen(State.Path)) continue;
		const double Remaining = FMath::Max(0., State.DurationSeconds - State.LastSeconds);
		State.bSkipping = true;
		Player->SetPlayRate(static_cast<float>(FMath::Max(1., Remaining / FastForwardSeconds)));
		UE_LOG(LogCatrunCinematicSkip, Log, TEXT("Skipping %s (%.1f s left)"), *State.Path, Remaining);
		bSkipped = true;
	}
	if (bSkipped)
	{
		FadeCamera(true);
		bFadeInPending = true;
	}
	return bSkipped;
}

void UCatrunCinematicSkipSubsystem::FadeCamera(bool bToBlack) const
{
	APlayerController* PC = UGameplayStatics::GetPlayerController(GetWorld(), 0);
	APlayerCameraManager* Camera = PC ? PC->PlayerCameraManager.Get() : nullptr;
	if (!Camera) return;
	if (bToBlack) Camera->SetManualCameraFade(1.f, FLinearColor::Black, false);
	else Camera->StartCameraFade(1.f, 0.f, .35f, FLinearColor::Black, false, false);
}

TArray<FString> UCatrunCinematicSkipSubsystem::GetPlayingSequences() const
{
	TArray<FString> Out;
	for (const auto& Pair : Tracked)
		if (const ULevelSequencePlayer* Player = Pair.Key.Get(); Player && Player->IsPlaying())
			Out.Add(FString::Printf(TEXT("%s|%.2f/%.2f|%s"), *Pair.Value.Path, Pair.Value.LastSeconds, Pair.Value.DurationSeconds,
				Pair.Value.bSkipping ? TEXT("skipping") : TEXT("playing")));
	return Out;
}
