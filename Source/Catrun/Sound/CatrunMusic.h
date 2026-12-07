#pragma once

#include "CoreMinimal.h"
#include "Engine/DeveloperSettings.h"
#include "Subsystems/GameInstanceSubsystem.h"
#include "Subsystems/WorldSubsystem.h"
#include "CatrunMusic.generated.h"

class UAudioComponent;
class USoundBase;

/** The looping track of one map. */
USTRUCT()
struct FCatrunMapMusic
{
	GENERATED_BODY()

	/** Map name without the path (MainMenu, Tutorial, Stage1, ...). */
	UPROPERTY(Config, EditAnywhere, Category="Music")
	FName Map;

	UPROPERTY(Config, EditAnywhere, Category="Music")
	TSoftObjectPtr<USoundBase> Track;

	/** Trim on top of the asset volume and SC_Catrun_Music. */
	UPROPERTY(Config, EditAnywhere, Category="Music", meta=(ClampMin="0"))
	float Volume = 1.f;

	/** Switch to the chase track while the cat carries the candle mark (armors run after it). */
	UPROPERTY(Config, EditAnywhere, Category="Music")
	bool bChase = true;
};

/**
 * Background music (Project Settings > Game > Catrun Music). Code picks the track by map and loops it;
 * maps and Blueprints are untouched. Music never reaches armor hearing (nothing here calls EmitSound).
 * The sound class (SC_Catrun_Music, child of SC_Catrun_Master) lives on the music assets.
 */
UCLASS(Config=Game, DefaultConfig, meta=(DisplayName="Catrun Music"))
class CATRUN_API UCatrunMusicSettings : public UDeveloperSettings
{
	GENERATED_BODY()
public:
	UCatrunMusicSettings();
	virtual FName GetCategoryName() const override { return TEXT("Game"); }

	UPROPERTY(Config, EditAnywhere, Category="Music")
	bool bEnabled = true;

	UPROPERTY(Config, EditAnywhere, Category="Music")
	TArray<FCatrunMapMusic> Maps;

	/** Plays under the main menu opening cinematic: low, with a long fade in. */
	UPROPERTY(Config, EditAnywhere, Category="Opening")
	TSoftObjectPtr<USoundBase> OpeningTrack;

	UPROPERTY(Config, EditAnywhere, Category="Opening", meta=(ClampMin="0"))
	float OpeningVolume = .35f;

	UPROPERTY(Config, EditAnywhere, Category="Opening", meta=(ClampMin="0", Units="Seconds"))
	float OpeningFadeInSeconds = 8.f;

	/** Final hall (Stage3): while the cat is in the gate hall (the ending director's SanctuaryVolume), this replaces
	 *  the stage and chase music until the ending cinematic, which brings its own sound (user, 2026-12-07). */
	UPROPERTY(Config, EditAnywhere, Category="Final Hall")
	FName HallMap = TEXT("Stage3");

	UPROPERTY(Config, EditAnywhere, Category="Final Hall")
	TSoftObjectPtr<USoundBase> HallTrack;

	UPROPERTY(Config, EditAnywhere, Category="Final Hall", meta=(ClampMin="0"))
	float HallVolume = 1.f;

	/** How far inside the hall box the cat must be to start it (and outside, plus 150 cm, to end it), so the doorway does not flip it. */
	UPROPERTY(Config, EditAnywhere, Category="Final Hall", meta=(ClampMin="0", Units="Centimeters"))
	float HallEnterDepth = 80.f;

	/** The stage/chase music fades out over this, while the hall track fades in over HallFadeInSeconds. */
	UPROPERTY(Config, EditAnywhere, Category="Final Hall", meta=(ClampMin="0", Units="Seconds"))
	float HallCrossfadeOutSeconds = 3.f;

	UPROPERTY(Config, EditAnywhere, Category="Final Hall", meta=(ClampMin="0", Units="Seconds"))
	float HallFadeInSeconds = 4.f;

	/** Fade out of the hall track when the ending cinematic (or a level change) takes over. */
	UPROPERTY(Config, EditAnywhere, Category="Final Hall", meta=(ClampMin="0", Units="Seconds"))
	float HallFadeOutSeconds = 3.f;

	UPROPERTY(Config, EditAnywhere, Category="Chase")
	TSoftObjectPtr<USoundBase> ChaseTrack;

	UPROPERTY(Config, EditAnywhere, Category="Chase", meta=(ClampMin="0"))
	float ChaseVolume = 1.f;

	/** The chase music stays this long after the mark is gone, so a short break does not flip it back and forth. */
	UPROPERTY(Config, EditAnywhere, Category="Chase", meta=(ClampMin="0", Units="Seconds"))
	float ChaseReleaseDelay = 2.f;

	/** Wait this long after the map starts (the main menu opening decides in this time whether it plays). */
	UPROPERTY(Config, EditAnywhere, Category="Timing", meta=(ClampMin="0", Units="Seconds"))
	float StartDelay = .5f;

	/** Every map starts its track with this fade in (also after a restart). */
	UPROPERTY(Config, EditAnywhere, Category="Timing", meta=(ClampMin="0", Units="Seconds"))
	float FadeInSeconds = 3.f;

	/** Stage music <-> chase music. */
	UPROPERTY(Config, EditAnywhere, Category="Timing", meta=(ClampMin="0", Units="Seconds"))
	float CrossfadeSeconds = 1.5f;

	/** Fade out when the map changes (the old track keeps fading through the loading), at the start of the
	 *  portal / elevator exit and for the ending cinematic. */
	UPROPERTY(Config, EditAnywhere, Category="Timing", meta=(ClampMin="0", Units="Seconds"))
	float FadeOutSeconds = 2.f;
};

/** Keeps the previous map's music alive while it fades out across the level change. */
UCLASS()
class CATRUN_API UCatrunMusicCarrySubsystem : public UGameInstanceSubsystem
{
	GENERATED_BODY()
public:
	void Carry(UAudioComponent* Audio);
	virtual void Deinitialize() override;
private:
	UPROPERTY() TArray<TObjectPtr<UAudioComponent>> Fading;
};

UCLASS()
class CATRUN_API UCatrunMusicSubsystem : public UWorldSubsystem
{
	GENERATED_BODY()
public:
	enum class EMode : uint8 { Silent, Stage, Chase, Opening, Hall };

	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual void Deinitialize() override;

	EMode GetMode() const { return Mode; }
	const USoundBase* GetStageTrack() const;

private:
	void Update();
	EMode WantedMode();
	bool IsOpeningPlaying() const;
	bool IsEndingPlaying() const;
	/** True while the cat is in the final hall (see UCatrunMusicSettings::HallTrack). */
	bool IsInFinalHall();
	UAudioComponent* MakeComponent(USoundBase* Sound, float Volume);

	UPROPERTY() TObjectPtr<UAudioComponent> StageAudio;
	UPROPERTY() TObjectPtr<UAudioComponent> ChaseAudio;
	UPROPERTY() TObjectPtr<UAudioComponent> OpeningAudio;
	UPROPERTY() TObjectPtr<UAudioComponent> HallAudio;
	TWeakObjectPtr<AActor> EndingDirector;
	bool bInHall = false;
	FTimerHandle UpdateTimer;
	EMode Mode = EMode::Silent;
	bool bStageStarted = false;
	bool bChaseAllowed = false;
	double LastMarkedTime = -1.0e9;
};
