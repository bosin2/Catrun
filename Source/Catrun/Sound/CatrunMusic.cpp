#include "Sound/CatrunMusic.h"

#include "Components/AudioComponent.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "Components/BoxComponent.h"
#include "LevelFlow/CatrunEndingDirector.h"
#include "Kismet/GameplayStatics.h"
#include "LevelFlow/CatrunCinematicFlowComponent.h"
#include "LevelFlow/CatrunLevelFlow.h"
#include "Misc/PackageName.h"
#include "Monster/CatrunMarkSubsystem.h"
#include "Sound/SoundBase.h"
#include "TimerManager.h"
#include "UI/CatrunOpeningPlayerWidget.h"
#include "UObject/Package.h"
#include "UObject/UObjectIterator.h"

DEFINE_LOG_CATEGORY_STATIC(LogCatrunMusic, Log, All);

namespace
{
	TSoftObjectPtr<USoundBase> MusicAsset(const TCHAR* Name)
	{
		return TSoftObjectPtr<USoundBase>(FSoftObjectPath(FString::Printf(TEXT("/Game/Audio/Music/%s.%s"), Name, Name)));
	}

	FCatrunMapMusic MapMusic(const TCHAR* Map, const TCHAR* Track, bool bChase)
	{
		FCatrunMapMusic M;
		M.Map = Map;
		M.Track = MusicAsset(Track);
		M.bChase = bChase;
		return M;
	}

	FName ShortMapName(const UWorld& World)
	{
		return FName(FPackageName::GetShortName(UWorld::RemovePIEPrefix(World.GetOutermost()->GetName())));
	}

	constexpr float PollInterval = .25f;
}

UCatrunMusicSettings::UCatrunMusicSettings()
{
	Maps = {
		MapMusic(TEXT("MainMenu"), TEXT("SW_BGM_MainMenu_Loop"), false),
		MapMusic(TEXT("Tutorial"), TEXT("SW_BGM_Tutorial_Loop"), true),
		MapMusic(TEXT("Stage1"), TEXT("SW_BGM_Stage1_Loop"), true),
		MapMusic(TEXT("Stage2"), TEXT("SW_BGM_Stage2_Loop"), true),
		MapMusic(TEXT("Stage3"), TEXT("SW_BGM_Stage3_Loop"), true),
	};
	// 2026-12-13 user: the opening movie plays with its own rain only, no music under it.
	OpeningTrack = nullptr;
	ChaseTrack = MusicAsset(TEXT("SW_BGM_Chase_Loop"));
	HallTrack = MusicAsset(TEXT("SW_BGM_EndingHall_Loop"));
}

void UCatrunMusicCarrySubsystem::Carry(UAudioComponent* Audio)
{
	Fading.RemoveAll([](const TObjectPtr<UAudioComponent>& A) { return !A || !A->IsPlaying(); });
	if (Audio) Fading.Add(Audio);
}

void UCatrunMusicCarrySubsystem::Deinitialize()
{
	for (UAudioComponent* A : Fading)
		if (A) A->Stop();
	Fading.Reset();
	Super::Deinitialize();
}

bool UCatrunMusicSubsystem::ShouldCreateSubsystem(UObject* Outer) const
{
	const UWorld* World = Cast<UWorld>(Outer);
	return World && (World->WorldType == EWorldType::Game || World->WorldType == EWorldType::PIE);
}

void UCatrunMusicSubsystem::OnWorldBeginPlay(UWorld& InWorld)
{
	Super::OnWorldBeginPlay(InWorld);
	const UCatrunMusicSettings* S = GetDefault<UCatrunMusicSettings>();
	if (!S->bEnabled) return;

	const FName Map = ShortMapName(InWorld);
	const FCatrunMapMusic* Entry = S->Maps.FindByPredicate([Map](const FCatrunMapMusic& M) { return M.Map == Map; });
	USoundBase* Track = Entry ? Entry->Track.LoadSynchronous() : nullptr;
	if (!Track)
	{
		UE_LOG(LogCatrunMusic, Log, TEXT("%s: no music."), *Map.ToString());
		return;
	}
	StageAudio = MakeComponent(Track, Entry->Volume);
	bChaseAllowed = Entry->bChase;
	if (bChaseAllowed)
		if (USoundBase* Chase = S->ChaseTrack.LoadSynchronous()) ChaseAudio = MakeComponent(Chase, S->ChaseVolume);

	if (Map == S->HallMap)
		if (USoundBase* Hall = S->HallTrack.LoadSynchronous()) HallAudio = MakeComponent(Hall, S->HallVolume);

	InWorld.GetTimerManager().SetTimer(UpdateTimer, FTimerDelegate::CreateUObject(this, &UCatrunMusicSubsystem::Update), PollInterval, true, S->StartDelay);
	UE_LOG(LogCatrunMusic, Log, TEXT("%s: music %s, chase %s"), *Map.ToString(), *Track->GetName(), ChaseAudio ? *ChaseAudio->Sound->GetName() : TEXT("off"));
}

void UCatrunMusicSubsystem::Deinitialize()
{
	// The level is changing (or the game ends): let what is playing fade out through the loading instead of
	// cutting it. The components are not tied to this world, the carry subsystem keeps them alive.
	UWorld* World = GetWorld();
	if (World) World->GetTimerManager().ClearTimer(UpdateTimer);
	UGameInstance* GI = World ? World->GetGameInstance() : nullptr;
	UCatrunMusicCarrySubsystem* Carry = GI ? GI->GetSubsystem<UCatrunMusicCarrySubsystem>() : nullptr;
	const float Out = GetDefault<UCatrunMusicSettings>()->FadeOutSeconds;
	for (UAudioComponent* A : { StageAudio.Get(), ChaseAudio.Get(), OpeningAudio.Get(), HallAudio.Get() })
	{
		if (!A) continue;
		if (Carry && A->IsPlaying() && Out > 0.f)
		{
			A->FadeOut(A == HallAudio ? GetDefault<UCatrunMusicSettings>()->HallFadeOutSeconds : Out, 0.f);
			Carry->Carry(A);
		}
		else A->Stop();
	}
	StageAudio = nullptr;
	ChaseAudio = nullptr;
	OpeningAudio = nullptr;
	HallAudio = nullptr;
	Super::Deinitialize();
}

const USoundBase* UCatrunMusicSubsystem::GetStageTrack() const
{
	return StageAudio ? StageAudio->Sound.Get() : nullptr;
}

UAudioComponent* UCatrunMusicSubsystem::MakeComponent(USoundBase* Sound, float Volume)
{
	// 2D, not destroyed when done, and not tied to this world so it can fade out through the level change.
	UAudioComponent* A = UGameplayStatics::CreateSound2D(this, Sound, 1.f, 1.f, 0.f, nullptr, true, false);
	if (!A) return nullptr;
	A->bIsUISound = true; // keeps playing under the pause menu
	A->SetVolumeMultiplier(Volume);
	return A;
}

bool UCatrunMusicSubsystem::IsOpeningPlaying() const
{
	const UWorld* World = GetWorld();
	for (TObjectIterator<UCatrunOpeningPlayerWidget> It; It; ++It)
	{
		if (It->GetWorld() != World) continue;
		const ECatrunOpeningPhase P = It->GetPhase();
		if (P == ECatrunOpeningPhase::OpeningMedia || P == ECatrunOpeningPhase::Playing || P == ECatrunOpeningPhase::Revealing) return true;
	}
	return false;
}

bool UCatrunMusicSubsystem::IsEndingPlaying() const
{
	const UWorld* World = GetWorld();
	for (TObjectIterator<UCatrunCinematicFlowComponent> It; It; ++It)
	{
		if (It->GetWorld() != World) continue;
		const ECatrunCinematicPhase P = It->GetPhase();
		if (P != ECatrunCinematicPhase::Idle && P != ECatrunCinematicPhase::Complete) return true;
	}
	return false;
}

bool UCatrunMusicSubsystem::IsInFinalHall()
{
	UWorld* World = GetWorld();
	if (!HallAudio || !World) return false;
	if (!EndingDirector.IsValid())
		for (TActorIterator<ACatrunEndingDirector> It(World); It; ++It) { EndingDirector = *It; break; }
	const APawn* Cat = UGameplayStatics::GetPlayerPawn(World, 0);
	const ACatrunEndingDirector* Director = Cast<ACatrunEndingDirector>(EndingDirector.Get());
	const UBoxComponent* Hall = Director ? Director->SanctuaryVolume.Get() : nullptr;
	if (!Cat || !Hall) return bInHall;
	// The hall is the ending director's sanctuary box (Stage3: the gate hall, y -2900..-4570). Enter a little
	// inside it, leave a little outside it, so walking along the doorway does not flip the music.
	const float Depth = GetDefault<UCatrunMusicSettings>()->HallEnterDepth;
	const FVector Local = Hall->GetComponentTransform().InverseTransformPosition(Cat->GetActorLocation());
	const FVector Ext = Hall->GetUnscaledBoxExtent();
	const float Margin = bInHall ? Depth + 150.f : -Depth;
	const bool bInside = FMath::Abs(Local.X) <= Ext.X + Margin && FMath::Abs(Local.Y) <= Ext.Y + Margin;
	if (bInside != bInHall)
		UE_LOG(LogCatrunMusic, Log, TEXT("Cat %s the final hall."), bInside ? TEXT("entered") : TEXT("left"));
	bInHall = bInside;
	return bInHall;
}

UCatrunMusicSubsystem::EMode UCatrunMusicSubsystem::WantedMode()
{
	UWorld* World = GetWorld();
	if (!World) return EMode::Silent;
	if (const UCatrunLevelFlowSubsystem* Flow = UCatrunLevelFlowSubsystem::Get(World))
		if (Flow->IsTransitioning()) return EMode::Silent;
	if (IsOpeningPlaying()) return EMode::Opening;
	if (IsEndingPlaying()) return EMode::Silent;
	if (IsInFinalHall()) return EMode::Hall;
	if (ChaseAudio)
	{
		const double Now = World->GetRealTimeSeconds();
		const UCatrunMarkSubsystem* Mark = World->GetSubsystem<UCatrunMarkSubsystem>();
		if (Mark && Mark->IsMarked()) LastMarkedTime = Now;
		if (Now - LastMarkedTime <= GetDefault<UCatrunMusicSettings>()->ChaseReleaseDelay) return EMode::Chase;
	}
	return EMode::Stage;
}

void UCatrunMusicSubsystem::Update()
{
	if (!StageAudio) return;
	const EMode New = WantedMode();
	if (New == Mode && bStageStarted) return;
	const UCatrunMusicSettings* S = GetDefault<UCatrunMusicSettings>();

	// Up: start with a fade in if it is stopped or on its way out (a fade-out ends in Stop, which a later
	// AdjustVolume does not cancel), else glide the level. Under the chase the stage track is only ducked,
	// not faded to zero (zero counts as a fade-out and stops it), so it resumes where it was.
	auto Raise = [](UAudioComponent* A, float StartSeconds, float GlideSeconds)
	{
		if (!A) return;
		const EAudioComponentPlayState State = A->GetPlayState();
		if (State == EAudioComponentPlayState::Stopped || State == EAudioComponentPlayState::FadingOut) A->FadeIn(StartSeconds, 1.f);
		else A->AdjustVolume(GlideSeconds, 1.f);
	};
	auto Lower = [](UAudioComponent* A, float Seconds)
	{
		if (A && A->IsPlaying()) A->FadeOut(Seconds, 0.f);
	};
	constexpr float Ducked = .001f;

	if (New == EMode::Opening && !OpeningAudio)
		if (USoundBase* Track = S->OpeningTrack.LoadSynchronous()) OpeningAudio = MakeComponent(Track, S->OpeningVolume);

	switch (New)
	{
	case EMode::Stage:
		Raise(StageAudio, S->FadeInSeconds, S->CrossfadeSeconds);
		bStageStarted = true;
		Lower(ChaseAudio, S->CrossfadeSeconds);
		Lower(OpeningAudio, S->CrossfadeSeconds);
		Lower(HallAudio, S->HallFadeOutSeconds);
		break;
	case EMode::Hall:
		// Stage/chase out slowly while the hall track rises: an overlap, not a gap.
		Raise(HallAudio, S->HallFadeInSeconds, S->HallFadeInSeconds);
		bStageStarted = true;
		Lower(StageAudio, S->HallCrossfadeOutSeconds);
		Lower(ChaseAudio, S->HallCrossfadeOutSeconds);
		Lower(OpeningAudio, S->HallCrossfadeOutSeconds);
		break;
	case EMode::Chase:
		Raise(ChaseAudio, S->CrossfadeSeconds, S->CrossfadeSeconds);
		if (StageAudio->IsPlaying()) StageAudio->AdjustVolume(S->CrossfadeSeconds, Ducked);
		bStageStarted = true;
		break;
	case EMode::Opening:
		Raise(OpeningAudio, S->OpeningFadeInSeconds, S->OpeningFadeInSeconds);
		Lower(StageAudio, S->CrossfadeSeconds);
		Lower(ChaseAudio, S->CrossfadeSeconds);
		break;
	case EMode::Silent:
		for (UAudioComponent* A : { StageAudio.Get(), ChaseAudio.Get(), OpeningAudio.Get() }) Lower(A, S->FadeOutSeconds);
		Lower(HallAudio, S->HallFadeOutSeconds);
		break;
	}
	if (New != Mode)
	{
		static const TCHAR* Names[] = { TEXT("Silent"), TEXT("Stage"), TEXT("Chase"), TEXT("Opening"), TEXT("Hall") };
		UE_LOG(LogCatrunMusic, Log, TEXT("Music mode %s -> %s"), Names[uint8(Mode)], Names[uint8(New)]);
	}
	Mode = New;
}
