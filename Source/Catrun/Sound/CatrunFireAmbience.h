#pragma once

#include "CoreMinimal.h"
#include "Engine/DeveloperSettings.h"
#include "Subsystems/WorldSubsystem.h"
#include "CatrunFireAmbience.generated.h"

class UAudioComponent;
class USoundAttenuation;
class USoundBase;
class UStaticMesh;

/** One kind of fire (fireplace, wall torch, candle monster) and how it sounds. */
USTRUCT()
struct FCatrunFireKind
{
	GENERATED_BODY()

	UPROPERTY(Config, EditAnywhere, Category="Fire")
	FName Name;

	/** Actors of this class (or a child) get the sound. Leave empty to match by mesh instead. */
	UPROPERTY(Config, EditAnywhere, Category="Fire")
	TSoftClassPtr<AActor> ActorClass;
	/** Static mesh components using this mesh get the sound (the fireplace is a plain mesh in the map). */
	UPROPERTY(Config, EditAnywhere, Category="Fire")
	TSoftObjectPtr<UStaticMesh> Mesh;
	/** Put the sound on the actor's first point light (the flame) instead of its root. */
	UPROPERTY(Config, EditAnywhere, Category="Fire")
	bool bAnchorAtLight = false;
	/** For mesh matches: height of the sound above the bottom of the mesh bounds (the hearth fire). */
	UPROPERTY(Config, EditAnywhere, Category="Fire", meta=(Units="Centimeters"))
	float MeshHeight = 40.f;

	/** Loops; one is picked at random per fire and starts at a random point. */
	UPROPERTY(Config, EditAnywhere, Category="Fire")
	TArray<TSoftObjectPtr<USoundBase>> Loops;
	UPROPERTY(Config, EditAnywhere, Category="Fire", meta=(ClampMin="0"))
	float Volume = 1.f;
	UPROPERTY(Config, EditAnywhere, Category="Fire", meta=(ClampMin="0"))
	float PitchJitter = .04f;

	/** Full volume within this distance of the cat. */
	UPROPERTY(Config, EditAnywhere, Category="Fire", meta=(ClampMin="0", Units="Centimeters"))
	float InnerRadius = 150.f;
	/** Fades to silence over this distance beyond InnerRadius. */
	UPROPERTY(Config, EditAnywhere, Category="Fire", meta=(ClampMin="1", Units="Centimeters"))
	float FalloffDistance = 1200.f;
	/** Only the nearest N fires of this kind sound at once (0 = no limit). */
	UPROPERTY(Config, EditAnywhere, Category="Fire", meta=(ClampMin="0"))
	int32 MaxAudible = 0;

	/** Occasional log pops on top of the loop. */
	UPROPERTY(Config, EditAnywhere, Category="Fire")
	bool bPops = false;
};

/**
 * Fire ambience (Project Settings > Game > Catrun Fire Ambience). Code finds the fires and attaches the
 * sounds; Blueprints and maps are untouched. Distance, low-pass and occlusion are measured from the cat
 * (quarter view: the camera is far away), so the engine listener and the other effects stay as they were.
 * Fire never reaches armor hearing (nothing here calls ASoundGridManager::EmitSound).
 * Sound class (SC_Catrun_Ambience) and the stone-room reverb send live on the fire sound assets.
 */
UCLASS(Config=Game, DefaultConfig, meta=(DisplayName="Catrun Fire Ambience"))
class CATRUN_API UCatrunFireAmbienceSettings : public UDeveloperSettings
{
	GENERATED_BODY()
public:
	UCatrunFireAmbienceSettings();
	virtual FName GetCategoryName() const override { return TEXT("Game"); }

	UPROPERTY(Config, EditAnywhere, Category="Fire")
	bool bEnabled = true;

	UPROPERTY(Config, EditAnywhere, Category="Fire")
	TArray<FCatrunFireKind> Kinds;

	/** Low-pass cutoff at the inner radius and at the far end of the falloff (log-interpolated between). */
	UPROPERTY(Config, EditAnywhere, Category="Distance", meta=(ClampMin="100"))
	float NearLowPassHz = 20000.f;
	UPROPERTY(Config, EditAnywhere, Category="Distance", meta=(ClampMin="100"))
	float FarLowPassHz = 3000.f;

	/** A wall between the cat and the fire (Visibility trace): volume x this and a low-pass at OccludedLowPassHz. */
	UPROPERTY(Config, EditAnywhere, Category="Occlusion", meta=(ClampMin="0", ClampMax="1"))
	float OccludedVolume = .4f;
	UPROPERTY(Config, EditAnywhere, Category="Occlusion", meta=(ClampMin="100"))
	float OccludedLowPassHz = 1500.f;

	UPROPERTY(Config, EditAnywhere, Category="Pops")
	TArray<TSoftObjectPtr<USoundBase>> PopSounds;
	UPROPERTY(Config, EditAnywhere, Category="Pops", meta=(ClampMin="0"))
	float PopVolume = .6f;
	UPROPERTY(Config, EditAnywhere, Category="Pops", meta=(ClampMin="0.2", Units="Seconds"))
	float PopIntervalMin = 2.5f;
	UPROPERTY(Config, EditAnywhere, Category="Pops", meta=(ClampMin="0.2", Units="Seconds"))
	float PopIntervalMax = 8.f;

	/** How often distances and occlusion are re-measured; changes glide over SmoothSeconds. */
	UPROPERTY(Config, EditAnywhere, Category="Timing", meta=(ClampMin="0.02", Units="Seconds"))
	float UpdateInterval = .1f;
	UPROPERTY(Config, EditAnywhere, Category="Timing", meta=(ClampMin="0", Units="Seconds"))
	float SmoothSeconds = .25f;
	/** Fade when a fire starts or stops sounding (enters/leaves range or the nearest-N set). */
	UPROPERTY(Config, EditAnywhere, Category="Timing", meta=(ClampMin="0", Units="Seconds"))
	float FadeSeconds = .8f;
};

USTRUCT()
struct FCatrunFireEmitter
{
	GENERATED_BODY()

	UPROPERTY() TObjectPtr<UAudioComponent> Audio;
	TWeakObjectPtr<USceneComponent> Anchor;
	FVector LocalOffset = FVector::ZeroVector;
	int32 Kind = INDEX_NONE;
	bool bActive = false;
	float Gain = 0.f;          // smoothed distance x occlusion gain
	float LowPassHz = 20000.f; // smoothed
	double NextPopTime = 0.0;

	FVector GetLocation() const;
};

UCLASS()
class CATRUN_API UCatrunFireAmbienceSubsystem : public UWorldSubsystem
{
	GENERATED_BODY()
public:
	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual void Deinitialize() override;

	int32 GetEmitterCount() const { return Emitters.Num(); }
	int32 GetActiveCount() const;

private:
	void ScanActor(AActor* Actor);
	void AddEmitter(int32 Kind, USceneComponent* Anchor, const FVector& LocalOffset);
	void Update();
	bool GetListener(FVector& Out, const AActor*& OutPawn) const;
	void PlayPop(const FCatrunFireEmitter& E);

	UPROPERTY() TArray<FCatrunFireEmitter> Emitters;
	UPROPERTY() TObjectPtr<USoundAttenuation> PanOnly; // spatialize from the camera, no engine distance falloff
	// Per kind; every object here is also held by KeepLoaded.
	TArray<TArray<USoundBase*>> KindLoops;
	UPROPERTY() TArray<TObjectPtr<USoundBase>> Pops;
	UPROPERTY() TArray<TObjectPtr<UObject>> KeepLoaded;
	TArray<UClass*> KindClasses;
	TArray<UStaticMesh*> KindMeshes;
	TSet<TWeakObjectPtr<AActor>> Scanned;
	FDelegateHandle SpawnHandle;
	FTimerHandle UpdateTimer;
	double LastUpdate = 0.0;
};
