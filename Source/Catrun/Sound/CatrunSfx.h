#pragma once

#include "CoreMinimal.h"
#include "Engine/DeveloperSettings.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "CatrunSfx.generated.h"

class UAudioComponent;
class USceneComponent;
class USoundBase;

/** Every game event that plays a sound effect (효과음 제작요청서 01-20). */
UENUM(BlueprintType)
enum class ECatrunSfx : uint8
{
	CatFootstep,
	CatBell,
	BasketEnter,
	BasketExit,
	ArmorFootstepHeavy,
	ArmorFootstepLight,
	ArmorMove,
	ArmorTurn,
	ArmorGrab,
	MarkApply,
	MarkRemove,
	DoorOpen,
	StatuePushLoop,
	StatueLock,
	PortcullisLowerLoop,
	PortcullisStop,
	ChainPull,
	LockRelease,
	FinalGateLoop,
	FinalGateStop,
	PortalDepart,
	PortalArrive,
	UISelect,
	UIConfirm,
	UICancel,
	UIInvalid,
	PortalHumLoop,
	PortalEnter,
	PortalClose,
	DoorSlam,
	ArmorCrouch,
	ArmorLift,
};

USTRUCT(BlueprintType)
struct FCatrunSfxEntry
{
	GENERATED_BODY()

	/** One is picked at random (never the same twice in a row when there are several). */
	UPROPERTY(Config, EditAnywhere, Category="Sfx")
	TArray<TSoftObjectPtr<USoundBase>> Sounds;

	/** Per-event trim on top of the asset's own volume and its sound class. */
	UPROPERTY(Config, EditAnywhere, Category="Sfx", meta=(ClampMin="0"))
	float Volume = 1.f;

	/** Random pitch spread, +- this fraction (0.04 = +-4 %). Keeps repeated one-shots from sounding machine-like. */
	UPROPERTY(Config, EditAnywhere, Category="Sfx", meta=(ClampMin="0", ClampMax="0.3"))
	float PitchJitter = 0.f;

	/** Animation sync: seconds between the trigger and the sound. Positive = wait, negative = start this far
	 *  into the sound. Measured against the animation that plays with the event (see UCatrunSfxSettings). */
	UPROPERTY(Config, EditAnywhere, Category="Sfx")
	float Delay = 0.f;

	/** Silent when the player is out of earshot: farther than EarshotDistance along open paths (walls and
	 *  closed doors cut the path, like gameplay sound), fading out over the last part of that distance. */
	UPROPERTY(Config, EditAnywhere, Category="Sfx")
	bool bCullOutOfEarshot = false;
};

/** A sound placed on an animation's own timeline (seconds of the clip at rate 1). */
USTRUCT(BlueprintType)
struct FCatrunAnimSoundCue
{
	GENERATED_BODY()
	UPROPERTY(Config, EditAnywhere, Category="Sfx", meta=(ClampMin="0")) float Time = 0.f;
	UPROPERTY(Config, EditAnywhere, Category="Sfx") ECatrunSfx Sound = ECatrunSfx::ArmorMove;
	UPROPERTY(Config, EditAnywhere, Category="Sfx", meta=(ClampMin="0")) float Volume = 1.f;
};

/** Sound score for a portal cinematic, keyed to the LevelSequence's own playback time (not wall time), so it
 *  stays in sync when the sequence starts late. The hum loop plays 2D; its volume follows HumEnvelope
 *  (X = sequence seconds, Y = volume, linear between points, 0 outside them). Cue times already include the
 *  lead-in of each sound (its pop / plop lands on the picture event). */
USTRUCT(BlueprintType)
struct FCatrunPortalScore
{
	GENERATED_BODY()
	/** Asset name of the LevelSequence this score follows (any folder). */
	UPROPERTY(Config, EditAnywhere, Category="Sfx") FName SequenceName;
	UPROPERTY(Config, EditAnywhere, Category="Sfx") TArray<FVector2D> HumEnvelope;
	UPROPERTY(Config, EditAnywhere, Category="Sfx") TArray<FCatrunAnimSoundCue> Cues;
	/** Used as the clock end when the sequence player can't be found (falls back to time since the trigger). */
	UPROPERTY(Config, EditAnywhere, Category="Sfx", meta=(ClampMin="0")) float Length = 0.f;
};

/**
 * Which sound plays for which event. Project Settings > Game > Catrun SFX.
 * The sound class, submix, reverb send and attenuation live on the sound assets themselves
 * (/Game/Audio/Mix), so the mix can be tuned in the editor without touching code.
 */
UCLASS(Config=Game, DefaultConfig, meta=(DisplayName="Catrun SFX"))
class CATRUN_API UCatrunSfxSettings : public UDeveloperSettings
{
	GENERATED_BODY()
public:
	UCatrunSfxSettings();

	/** Master switch for every event sound played by code. */
	UPROPERTY(Config, EditAnywhere, Category="Sfx")
	bool bEnabled = true;

	/** When on, the cat footstep uses CatFootstep below instead of the sound settings' footstep set. */
	UPROPERTY(Config, EditAnywhere, Category="Sfx")
	bool bOverrideCatFootstep = true;

	UPROPERTY(Config, EditAnywhere, Category="Sfx")
	TMap<ECatrunSfx, FCatrunSfxEntry> Entries;

	/** Cinematic paw steps (UCatrunCinematicFootsteps): only the front paws make a sound — a cat's hind paw lands
	 *  in the front paw's print, so four sounds per stride read as too busy (user, 2026-12-07). */
	UPROPERTY(Config, EditAnywhere, Category="Cat Steps")
	bool bCinematicFrontPawsOnly = true;
	/** Shortest gap between two cinematic steps of one cat at normal speed (stretched in slow motion). */
	UPROPERTY(Config, EditAnywhere, Category="Cat Steps", meta=(ClampMin="0", Units="Seconds"))
	float CinematicStepMinGap = .32f;
	UPROPERTY(Config, EditAnywhere, Category="Cat Steps", meta=(ClampMin="0"))
	float CinematicStepVolume = .7f;
	/** Gameplay: a step SOUND is skipped when the last one was less than this ago (armor hearing still gets every
	 *  step). 0 = every step (walk 0.5 s, run 0.3 s, from DA_SoundSettings). 0.55 halves both: walk ~1 s, run 0.6 s
	 *  (user: steps too frequent, 2026-12-07). */
	UPROPERTY(Config, EditAnywhere, Category="Cat Steps", meta=(ClampMin="0", Units="Seconds"))
	float GameplayStepSoundMinGap = .55f;

	/** Armor foot contacts, read from the run / walk clips (bone heights, 2026-12-06): a step sound plays when
	 *  the clip time passes one of these, repeating every Cycle seconds. */
	UPROPERTY(Config, EditAnywhere, Category="Armor")
	TArray<float> ArmorRunStepTimes;
	UPROPERTY(Config, EditAnywhere, Category="Armor", meta=(ClampMin="0.1"))
	float ArmorRunCycle = .8f;
	UPROPERTY(Config, EditAnywhere, Category="Armor")
	TArray<float> ArmorWalkStepTimes;
	UPROPERTY(Config, EditAnywhere, Category="Armor", meta=(ClampMin="0.1"))
	float ArmorWalkCycle = 1.2f;

	/** Plate clanks on the sound-react clip (also the arrival look-around) and the 90-degree turn clips,
	 *  at the clip's own times; play rate is applied by the armor. */
	UPROPERTY(Config, EditAnywhere, Category="Armor")
	TArray<FCatrunAnimSoundCue> ArmorReactCues;
	UPROPERTY(Config, EditAnywhere, Category="Armor")
	TArray<FCatrunAnimSoundCue> ArmorTurnCues;
	/** Pick-up clip (AN_LivingArmor_Pickup, 7 s): the body bends 0.6-1.9 s, the hands close ~2.4 s (ArmorGrab below),
	 *  it stands up with the cat 2.8-4.7 s. Times are clip seconds (PickupPlayRate is applied). */
	UPROPERTY(Config, EditAnywhere, Category="Armor")
	TArray<FCatrunAnimSoundCue> ArmorPickupCues;

	/** Pick-up clip time the grab sound should peak at (hands close on the cat, 2.25-2.5 s). The sound starts
	 *  ArmorGrabPeak earlier; a BP grab notify that comes first plays it at once. */
	UPROPERTY(Config, EditAnywhere, Category="Armor", meta=(ClampMin="0"))
	float ArmorGrabAnimTime = 2.4f;
	UPROPERTY(Config, EditAnywhere, Category="Armor", meta=(ClampMin="0"))
	float ArmorGrabPeak = .31f;

	/** Release-ring clip time the chain pull starts. The rattle begins as the mouth takes the ring (0.8 s) and its
	 *  heaviest clank (0.68 s into SFX_Chain_Pull) lands as the pin finishes sliding out (1.43 s of 1.47 s). */
	UPROPERTY(Config, EditAnywhere, Category="Sfx", meta=(ClampMin="0"))
	float ChainPullAnimTime = .75f;

	/** Earshot for entries with bCullOutOfEarshot (armor steps, clanks, doors): open-path distance from the cat
	 *  in cm. Sounds fade out from EarshotFadeStart x this distance and are not played beyond it. */
	UPROPERTY(Config, EditAnywhere, Category="Sfx", meta=(ClampMin="100"))
	float EarshotDistance = 1400.f;
	UPROPERTY(Config, EditAnywhere, Category="Sfx", meta=(ClampMin="0", ClampMax="1"))
	float EarshotFadeStart = .55f;

	/** Stage1 portal departure (LS_Stage1_PortalExit) and Stage2 portal arrival (LS_Stage2_PortalArrival). */
	UPROPERTY(Config, EditAnywhere, Category="Portal")
	FCatrunPortalScore PortalDepartureScore;
	UPROPERTY(Config, EditAnywhere, Category="Portal")
	FCatrunPortalScore PortalArrivalScore;

	/** Loops (statue, portcullis, final gate) fade in and out over this time. */
	UPROPERTY(Config, EditAnywhere, Category="Sfx", meta=(ClampMin="0"))
	float LoopFadeSeconds = 0.12f;

	virtual FName GetCategoryName() const override { return TEXT("Game"); }
};

UCLASS()
class CATRUN_API UCatrunSfxLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()
public:
	/** Picks the sound for Id (null if none or disabled). */
	static USoundBase* PickSound(ECatrunSfx Id, float& OutVolume, float& OutPitch);
	static USoundBase* PickSound(ECatrunSfx Id, float& OutVolume, float& OutPitch, float& OutDelay);

	/** One-shot at a world location (uses the asset's attenuation). The entry's Delay is divided by AnimRate. */
	UFUNCTION(BlueprintCallable, Category="Catrun|Sfx", meta=(WorldContext="WorldContext"))
	static void PlaySfx(const UObject* WorldContext, ECatrunSfx Id, FVector Location, float VolumeScale = 1.f, float PitchScale = 1.f, float AnimRate = 1.f);

	/** One-shot without position (UI, portal cinematics). */
	UFUNCTION(BlueprintCallable, Category="Catrun|Sfx", meta=(WorldContext="WorldContext"))
	static void PlaySfx2D(const UObject* WorldContext, ECatrunSfx Id, float VolumeScale = 1.f);

	/** Starts a loop attached to a component; returns the audio component to stop later. */
	static UAudioComponent* StartLoop(ECatrunSfx Id, USceneComponent* AttachTo);
	/** Starts a loop at a fixed location. */
	static UAudioComponent* StartLoopAt(const UObject* WorldContext, ECatrunSfx Id, FVector Location);
	/** Fades out and releases a loop started above (safe on null/stale). */
	static void StopLoop(TWeakObjectPtr<UAudioComponent>& Loop);

	static bool CanPlay(const UObject* WorldContext);

	/** 1 near the player, fading to 0 at the earshot distance (open-path, see UCatrunSfxSettings::EarshotDistance). */
	static float EarshotScale(const UObject* WorldContext, const FVector& Location);
};
