#pragma once

#include "CoreMinimal.h"
#include "Engine/DeveloperSettings.h"
#include "Subsystems/WorldSubsystem.h"
#include "CatrunLevelFixSubsystem.generated.h"

class UMaterialInterface;
class UMaterialInstanceDynamic;
class UPrimitiveComponent;

/**
 * Runtime fixes applied to the official maps without editing the maps or their assets
 * (Project Settings > Game > Catrun Level Fixes).
 *
 * Walls: the wall "silhouette/occlusion" materials were always translucent. Translucency writes no
 * depth, so the side and inner faces of neighbouring wall pieces showed through as thin lines, a
 * faded wall did not look like one piece, and every wall pixel paid for per-pixel translucent lighting.
 * Each such parent gets a "front fade" copy (default): still Translucent (smooth alpha), but it writes
 * custom depth and keeps only the front-most wall layer, so inner faces never show through. The older
 * dither-masked copies (catrun.LevelFix.WallDither 1) are kept for comparison only: their per-frame
 * noise smeared under TSR. The swap happens at play.
 */
UCLASS(Config=Game, DefaultConfig, meta=(DisplayName="Catrun Level Fixes"))
class CATRUN_API UCatrunLevelFixSettings : public UDeveloperSettings
{
	GENERATED_BODY()
public:
	UCatrunLevelFixSettings();
	virtual FName GetCategoryName() const override { return TEXT("Game"); }

	// Translucent wall parent material -> its dither-masked copy (catrun.LevelFix.WallDither 1, comparison only).
	UPROPERTY(Config, EditAnywhere, Category="Walls")
	TMap<TSoftObjectPtr<UMaterialInterface>, TSoftObjectPtr<UMaterialInterface>> WallDitherReplacements;

	// Translucent wall parent material -> its front-layer translucent copy (catrun.LevelFix.WallDither 2, default).
	UPROPERTY(Config, EditAnywhere, Category="Walls")
	TMap<TSoftObjectPtr<UMaterialInterface>, TSoftObjectPtr<UMaterialInterface>> WallFrontFadeReplacements;

	// The translucent walls never cast shadows; keep it that way (look and shadow cost unchanged).
	UPROPERTY(Config, EditAnywhere, Category="Walls")
	bool bReplacedWallsCastShadow = false;

	// "<map package>:<actor name>" of candles whose view never turns (no sweep, no tracking turn).
	UPROPERTY(Config, EditAnywhere, Category="Candles")
	TArray<FString> FixedSightCandles;
};

UCLASS()
class CATRUN_API UCatrunLevelFixSubsystem : public UWorldSubsystem
{
	GENERATED_BODY()
public:
	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual void Deinitialize() override;

	// The replacement for a material (a front-fade or dither-masked instance carrying the same parameters), or
	// nullptr when the material is not one of the translucent wall materials.
	UMaterialInterface* GetWallReplacement(UMaterialInterface* Material);
	int32 GetReplacedSlotCount() const { return Bindings.Num(); }

private:
	struct FBinding
	{
		TWeakObjectPtr<UPrimitiveComponent> Component;
		int32 Slot = 0;
		TWeakObjectPtr<UMaterialInterface> Original;
		TWeakObjectPtr<UMaterialInterface> Replacement;
	};
	void LoadReplacementTable();
	void FixActor(AActor* Actor);
	void FixComponent(UPrimitiveComponent* Component);
	void FixCandles(UWorld& World) const;
	void FixWallControllers(UWorld& World);
	void Reapply();
	void MarkFrontLayer(UPrimitiveComponent* Component) const;

	UPROPERTY() TMap<TObjectPtr<UMaterialInterface>, TObjectPtr<UMaterialInterface>> ParentTable;
	UPROPERTY() TMap<TObjectPtr<UMaterialInterface>, TObjectPtr<UMaterialInterface>> Cache;
	UPROPERTY() TSet<TObjectPtr<UMaterialInterface>> ControllerOpaque;
	TArray<FBinding> Bindings;
	FDelegateHandle SpawnHandle;
	FTimerHandle ReapplyTimer;
	bool bEnabled = true;
	bool bFrontFade = true;
	float AppliedFadeStrength = 0.65f;
};
