#pragma once
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "CatrunLevelFlow.h"
#include "CatrunEndingDirector.generated.h"
class UCatrunCinematicFlowComponent;
class UCatrunEndingChoiceComponent;
class UCatrunEndingSequenceComponent;
class UBoxComponent;
class UCatrunEpilogueWidget;
class ACharacter;

/** Placed BP_EndingDirector base. Content and epilogue bindings are configured in
 * the Blueprint; the sequence bridge still validates them before explicit arming. */
UCLASS(Blueprintable)
class CATRUN_API ACatrunEndingDirector : public AActor
{
    GENERATED_BODY()
public:
    ACatrunEndingDirector();
    UFUNCTION(BlueprintCallable,Category="Ending",meta=(WorldContext="WorldContext"))
    static ACatrunEndingDirector* SpawnRuntime(UObject* WorldContext);
    UFUNCTION(BlueprintCallable,Category="Ending") bool ArmConfiguredEnding(ACharacter* Player,FText& Failure);
    UPROPERTY(EditAnywhere,BlueprintReadOnly,Category="Ending") TSubclassOf<UCatrunEpilogueWidget> EpilogueClass;
    /** Opt in only on the fully configured placed director. */
    UPROPERTY(EditAnywhere,BlueprintReadWrite,Category="Ending") bool bArmOnBeginPlay = false;
    UPROPERTY(VisibleAnywhere,BlueprintReadOnly,Category="Ending") TObjectPtr<UCatrunCinematicFlowComponent> Flow;
    UPROPERTY(VisibleAnywhere,BlueprintReadOnly,Category="Ending") TObjectPtr<UCatrunEndingChoiceComponent> Choice;
    UPROPERTY(VisibleAnywhere,BlueprintReadOnly,Category="Ending") TObjectPtr<UCatrunEndingSequenceComponent> Sequences;
    UPROPERTY(VisibleAnywhere,BlueprintReadOnly,Category="Ending") TObjectPtr<UBoxComponent> LeaveVolume;
    UPROPERTY(VisibleAnywhere,BlueprintReadOnly,Category="Ending") TObjectPtr<UBoxComponent> StayVolume;
    /** Explicitly sized to the final gate room, not the whole stage. No player collision/input lock. */
    UPROPERTY(EditAnywhere,BlueprintReadWrite,Category="Ending|Sanctuary") bool bEnableSanctuary = false;
    UPROPERTY(VisibleAnywhere,BlueprintReadOnly,Category="Ending|Sanctuary") TObjectPtr<UBoxComponent> SanctuaryVolume;
    UFUNCTION(BlueprintPure,Category="Ending|Sanctuary") bool ContainsSanctuaryPoint(FVector Point) const;
    UFUNCTION(BlueprintPure,Category="Ending|Sanctuary",meta=(WorldContext="WorldContext"))
    static bool IsPlayerInSanctuary(const UObject* WorldContext);
    /** Reject a complete armor path segment, including crossings with both endpoints outside. */
    static bool DoesArmorPathEnterSanctuary(const UObject* WorldContext, const FVector& Start, const FVector& End, float Clearance);
private:
    virtual void BeginPlay() override;
    virtual void EndPlay(const EEndPlayReason::Type Reason) override;
    void TryArmLocalPlayer();
    FTimerHandle ArmTimer;
    UFUNCTION() void PresentEpilogue(int32 PlaybackId,ECatrunEnding Ending);
    UPROPERTY(Transient) TObjectPtr<UCatrunEpilogueWidget> Epilogue;
};
