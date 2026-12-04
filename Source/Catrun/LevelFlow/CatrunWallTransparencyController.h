#pragma once
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "CatrunWallTransparencyController.generated.h"

class UMaterialInterface;
class UPrimitiveComponent;
class ACatrunEndingDirector;

USTRUCT(BlueprintType)
struct FCatrunWallMaterialPair
{
    GENERATED_BODY()
    UPROPERTY(EditAnywhere, BlueprintReadWrite) TObjectPtr<UMaterialInterface> Opaque;
    UPROPERTY(EditAnywhere, BlueprintReadWrite) TObjectPtr<UMaterialInterface> Translucent;
};

/** Placed only in Stage3 and its ending-test copy. Collision is never changed. */
UCLASS()
class CATRUN_API ACatrunWallTransparencyController : public AActor
{
    GENERATED_BODY()
public:
    ACatrunWallTransparencyController();
    UPROPERTY(EditInstanceOnly, BlueprintReadWrite, Category="Wall Transparency") bool bEnabled = false;
    UPROPERTY(EditInstanceOnly, BlueprintReadWrite, Category="Wall Transparency") TArray<FCatrunWallMaterialPair> MaterialPairs;
    UPROPERTY(VisibleInstanceOnly, BlueprintReadOnly, Category="Wall Transparency") int32 ManagedSlotCount = 0;
    UPROPERTY(VisibleInstanceOnly, BlueprintReadOnly, Category="Wall Transparency") int32 FadedSlotCount = 0;
    static bool IntersectsCatRays(const FVector& Cat, const FVector& Camera, const FRotator& Rotation,
        bool bOrtho, const FVector& Center, const FVector& Extent, float Radius);
private:
    virtual void BeginPlay() override;
    virtual void Tick(float DeltaSeconds) override;
    virtual void EndPlay(const EEndPlayReason::Type Reason) override;
    struct FBinding
    {
        TWeakObjectPtr<UPrimitiveComponent> Component;
        TWeakObjectPtr<UMaterialInterface> Original;
        int32 Slot = 0;
        int32 Pair = 0;
        float Radius = 24.f;
        bool bFaded = false;
        bool bOwned = true;
    };
    TArray<FBinding> Bindings;
    TArray<TWeakObjectPtr<ACatrunEndingDirector>> Directors;
    void SwitchBinding(FBinding& Binding, bool bFade);
    void RestoreBindings();
    friend class FCatrunWallTransparencySwitchTest;
};
