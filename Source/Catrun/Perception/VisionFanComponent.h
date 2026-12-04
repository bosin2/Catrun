#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "VisionFanComponent.generated.h"

class ASoundGridManager;
class UCatrunSoundSettings;
class UMaterialInstanceDynamic;
class UMaterialInterface;
class UStaticMeshComponent;
class UTexture2D;

/**
 * What a monster can see: a fan of rays seen from above.
 *
 * Every frame the owner calls Update with the direction and width of the fan. The component
 * shoots rays across the fan and stops each one at the first wall, tall piece of furniture or
 * closed door. CanSee uses those distances to test targets. The floor display traces the
 * same blockers up to its visual radius, which can include padding for the cat's body.
 *
 * A candle displays a filled fan. An armor displays the outline of a full circle (half angle 180).
 *
 * Settings (heights, colors, opacity) come from the sound settings asset of the level.
 */
UCLASS(ClassGroup = (Catrun), meta = (BlueprintSpawnableComponent))
class CATRUN_API UCatrunVisionFanComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	UCatrunVisionFanComponent();

	// Shape of the fan. Set once (usually in the owner's BeginPlay).
	void Configure(float InRange, int32 InRayCount, const FLinearColor& InColor);

	// Recomputes the fan. CenterAngle is a yaw in degrees (0 = east, 90 = south), HalfAngle is
	// half the width in degrees (180 = full circle). bWriteDisplay = false only recomputes the sight
	// (CanSee); the owner then calls WriteDisplay once it knows the final fan for the frame.
	void Update(float CenterAngleDegrees, float HalfAngleDegrees, bool bWriteDisplay = true);

	// Draws the fan of the last Update on the floor display. Skipped while the owner or a cinematic
	// camera hides it. Showing it again redraws the latest fan before revealing the plane.
	void WriteDisplay();

	// True if a point is inside the fan and not hidden behind a wall. PointRadius makes the
	// test use the edge of the point's body instead of its centre.
	bool CanSee(const FVector& WorldPoint, float PointRadius = 0.f) const;

	// The fan is centred on the owner. While an animation moves the body away from the actor (for
	// example the open-door animation), the owner can centre the fan on a point that follows the body.
	void SetOriginOverride(const FVector& WorldPoint);
	void ClearOriginOverride();

	// Cuts off the point of the fan: nothing closer than this (cm) to the fan's origin is drawn,
	// traced or seen. A candle puts the origin behind its body and clips up to the body, so the
	// view starts at the body and the origin may even be inside a wall. 0 = a full fan.
	void SetNearClip(float Distance) { NearClip = FMath::Max(Distance, 0.f); }

	// How far (cm, at most MaxDistance) one can go from a point along a direction before a blocker
	// (wall, obstacle, closed door). Returns MaxDistance while the sound system is not ready.
	float GetFreeDistance(const FVector& From, const FVector& Direction, float MaxDistance) const;

	// Shows or hides the floor display. The sight itself keeps working while hidden.
	void SetDisplayVisible(bool bVisible);
	// True while a perspective presentation camera (sequence, capture) owns the local player's screen.
	static bool IsCinematicView(const UWorld* World);
	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;

	// Changes the color of the floor display (for example orange -> red when the cat is spotted).
	void SetColor(const FLinearColor& NewColor);
	// Sets the floor material on the owner's default subobject before the first Update.
	void SetDisplayMaterialOverride(UMaterialInterface* InMaterial);
	// Presentation only: draw the cat-center threshold and use an independent opacity.
	// Perception Range, CanSee and collision queries remain unchanged.
	void SetDisplayStyle(float InOpacity, float InRadiusPadding = 0.f);
	float GetDisplayRange() const { return Range + DisplayRadiusPadding; }
	float GetDisplayOpacity() const { return DisplayOpacity; }

#if WITH_DEV_AUTOMATION_TESTS
	// Counts distance-data uploads, excluding the texture's one-time allocation.
	uint32 GetDisplayUploadCountForTests() const { return DisplayUploadCountForTests; }
#endif

private:
	FVector GetOrigin() const;

	// Waits until the sound system of the level is ready, then builds the floor display.
	bool EnsureReady();

	// Distance (cm) from Start along Direction to the first thing that blocks the view.
	float TraceRay(const FVector& Start, const FVector& Direction, float MaxDistance) const;

	void WriteTexture();

	bool bOriginOverridden = false;
	FVector OriginOverride = FVector::ZeroVector;

	bool ShouldDisplay() const;
	void ApplyDisplayVisibility(bool bRefreshFan = false);
	void WriteVisibleDisplay();
	void WriteDisplayStyle();

	// Keep the native default subobject's material reference available to the cooker.
	UPROPERTY()
	TObjectPtr<UMaterialInterface> DisplayMaterialOverride;

	UPROPERTY(Transient)
	TObjectPtr<const UCatrunSoundSettings> Settings;

	UPROPERTY(Transient)
	TObjectPtr<UStaticMeshComponent> Plane;

	UPROPERTY(Transient)
	TObjectPtr<UMaterialInstanceDynamic> Material;

	UPROPERTY(Transient)
	TObjectPtr<UTexture2D> DistanceTexture;

	float Range = 500.f;
	float DisplayRadiusPadding = 0.f;
	float DisplayOpacity = -1.f;
	float NearClip = 0.f;
	int32 RayCount = 48;
	FLinearColor Color = FLinearColor::White;

	float FloorZ = 0.f;
	float CenterAngle = 0.f;
	float HalfAngle = 15.f;
	bool bReady = false;
	bool bDisplayVisible = true;
	// A camera can acquire and release within one frame, before the plane ever hides.
	bool bDisplayPropertiesDirty = false;
	// Origin and ray start of the last Update, reused by WriteDisplay.
	bool bHasFan = false;
	FVector LastOrigin = FVector::ZeroVector;
	FVector LastStart = FVector::ZeroVector;

	// Distance to the first blocker for every ray (cm), left edge of the fan first.
	TArray<float> RayDistances;
	TArray<float> DisplayRayDistances;
	// Values last uploaded to DistanceTexture; an unchanged fan skips the texture upload.
	TArray<float> WrittenRayDistances;
#if WITH_DEV_AUTOMATION_TESTS
	uint32 DisplayUploadCountForTests = 0;
#endif
};
