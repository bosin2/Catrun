#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "Components/PrimitiveComponent.h"
#include "CatrunLevelFlow.h"
#include "CatrunEndingChoiceComponent.generated.h"

class UBoxComponent;
class UShapeComponent;

DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(FCatrunEndingChoiceSelected, ECatrunEnding, Ending);

/** E2 admission only. The E1 director owns activation; Blueprint owns E3 presentation/completion. */
UCLASS(ClassGroup=(Catrun), meta=(BlueprintSpawnableComponent))
class CATRUN_API UCatrunEndingChoiceComponent : public UActorComponent
{
    GENERATED_BODY()
public:
    UCatrunEndingChoiceComponent();

    /**
     * Call explicitly after E1 finishes. The local pawn must have an overlap-enabled shape root.
     * Both externally configured boxes must already accept that root's overlaps. Their collision
     * and their other listeners are never changed. A pawn already in either box is rejected:
     * place it outside both, then explicitly retry; no ending is inferred from initial placement.
     * Call AbortChoice before changing these collision/overlap settings or replacing the pawn root;
     * setters such as SetGenerateOverlapEvents do not emit a lifecycle/collision notification.
     * A successful call starts a new choice and clears the previous result. No automatic activation.
     */
    UFUNCTION(BlueprintCallable, Category="Ending|Choice", meta=(DisplayName="Begin Ending Choice After E1"))
    bool BeginChoice(APawn* LocalPlayerPawn, UBoxComponent* LeaveBox, UBoxComponent* StayBox, FText& Failure);

    /** Stops both choices and releases only this component's listeners. Keeps any committed result. */
    UFUNCTION(BlueprintCallable, Category="Ending|Choice")
    void AbortChoice();

    UFUNCTION(BlueprintPure, Category="Ending|Choice")
    bool IsChoiceActive() const;

    UFUNCTION(BlueprintPure, Category="Ending|Choice")
    ECatrunEnding GetSelectedEnding() const { return SelectedEnding; }

    /** Exactly once per accepted choice. Both choices are disarmed before any listener runs.
     * BeginChoice is rejected while this event is dispatching. Selection does not mark an ending seen.
     */
    UPROPERTY(BlueprintAssignable, Category="Ending|Choice")
    FCatrunEndingChoiceSelected OnChoiceSelected;

    virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;
    virtual void OnUnregister() override;

private:
    bool HasValidSubjects() const;
    void StopTracking();
    void TrackActor(AActor* Actor);
    void TrackPrimitive(UPrimitiveComponent* Primitive);
    UFUNCTION() void HandleChoiceOverlap(UPrimitiveComponent* OverlappedComponent, AActor* OtherActor,
        UPrimitiveComponent* OtherComponent, int32 OtherBodyIndex, bool bFromSweep, const FHitResult& SweepResult);
    UFUNCTION() void HandlePossessionChanged(APawn* OldPawn, APawn* NewPawn);
    UFUNCTION() void HandleSubjectEndPlay(AActor* Actor, EEndPlayReason::Type Reason);
    UFUNCTION() void HandleCollisionChanged(UPrimitiveComponent* Primitive);
    UFUNCTION() void HandlePhysicsChanged(UPrimitiveComponent* Primitive, EComponentPhysicsStateChange Change);

    TWeakObjectPtr<APawn> PlayerPawn;
    TWeakObjectPtr<APlayerController> PlayerController;
    TWeakObjectPtr<UShapeComponent> PlayerBody;
    TWeakObjectPtr<UBoxComponent> LeaveVolume;
    TWeakObjectPtr<UBoxComponent> StayVolume;
    TArray<TWeakObjectPtr<AActor>> TrackedActors;
    ECatrunEnding SelectedEnding = ECatrunEnding::None;
    bool bChoiceActive = false;
    bool bDispatching = false;
    bool bEnding = false;
};
