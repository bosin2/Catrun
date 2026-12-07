#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "CatrunCinematicFlowComponent.h"
#include "CatrunEndingEntryMotion.h"
#include "CatrunEndingSequenceComponent.generated.h"

class ACatrunStage3Objectives;
class ACharacter;
class ALevelSequenceActor;
class ULevelSequencePlayer;
class UMovieSceneBindingOverrides;
class UAnimInstance;
class USkeletalMeshComponent;
class UCatrunEndingChoiceComponent;
class UBoxComponent;
class UAnimSequence;
class UMovieSceneSequencePlayer;
class UDefaultLevelSequenceInstanceData;
class USceneComponent;
class UMovieScene3DTransformSection;

DECLARE_DYNAMIC_MULTICAST_DELEGATE_TwoParams(FCatrunEpilogueRequested, int32, PlaybackId, ECatrunEnding, Ending);
DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(FCatrunSequenceFailure, FText, Reason);

/** BP_EndingDirector's sequence bridge. Explicitly arm only after real media/epilogue and
 * runtime possessable bindings are ready. No placeholder assets or implicit staging.
 * E1 and outcome players pause on natural end, retaining evaluated poses through the
 * successor. Cancellation restores their preanimated state in reverse playback order.
 */
UCLASS(ClassGroup=(Catrun), meta=(BlueprintSpawnableComponent))
class CATRUN_API UCatrunEndingSequenceComponent : public UActorComponent
{
    GENERATED_BODY()
public:
    UCatrunEndingSequenceComponent();
    UFUNCTION(BlueprintCallable, Category="Catrun|Ending")
    bool ArmForFinalGate(ACharacter* LocalPlayer, FText& Failure);
    UFUNCTION(BlueprintCallable, Category="Catrun|Ending") void Disarm();
    UFUNCTION(BlueprintPure, Category="Catrun|Ending") bool IsArmed() const { return bArmed; }
    UFUNCTION(BlueprintPure, Category="Catrun|Ending") FText GetLastArmFailure() const { return LastArmFailure; }

    UPROPERTY(EditInstanceOnly, BlueprintReadWrite, Category="Ending") TObjectPtr<ACatrunStage3Objectives> Objectives;
    UPROPERTY(EditInstanceOnly, BlueprintReadWrite, Category="Ending") TObjectPtr<UCatrunCinematicFlowComponent> Flow;
    UPROPERTY(EditInstanceOnly, BlueprintReadWrite, Category="Ending") TObjectPtr<UCatrunEndingChoiceComponent> Choice;
    UPROPERTY(EditInstanceOnly, BlueprintReadWrite, Category="Ending") TObjectPtr<ALevelSequenceActor> Arrival;
    UPROPERTY(EditInstanceOnly, BlueprintReadWrite, Category="Ending") TObjectPtr<ALevelSequenceActor> LeaveOutcome;
    UPROPERTY(EditInstanceOnly, BlueprintReadWrite, Category="Ending") TObjectPtr<ALevelSequenceActor> StayOutcome;
    UPROPERTY(EditInstanceOnly, BlueprintReadWrite, Category="Ending") TObjectPtr<AActor> FirstCamera;
    UPROPERTY(EditInstanceOnly, BlueprintReadWrite, Category="Ending") TObjectPtr<AActor> QuarterView;
    /** All cut cameras in all three sequences, including the two explicit endpoints. */
    UPROPERTY(EditInstanceOnly, BlueprintReadWrite, Category="Ending") TArray<TObjectPtr<AActor>> PresentationCameras;
    UPROPERTY(EditInstanceOnly, BlueprintReadWrite, Category="Ending") TObjectPtr<UBoxComponent> LeaveBox;
    UPROPERTY(EditInstanceOnly, BlueprintReadWrite, Category="Ending") TObjectPtr<UBoxComponent> StayBox;
    /** Exact imported clips also bound to E1 at [165,208) and [208,599). */
    UPROPERTY(EditInstanceOnly, BlueprintReadWrite, Category="Ending|Entry") TObjectPtr<UAnimSequence> StepTurnClip;
    UPROPERTY(EditInstanceOnly, BlueprintReadWrite, Category="Ending|Entry") TObjectPtr<UAnimSequence> HeldGazeClip;
    UPROPERTY(EditInstanceOnly, BlueprintReadWrite, Category="Ending|Entry", meta=(ClampMin="1", ClampMax="200")) double EntryWalkCm = 100.;
    /** All three sequences' absolute Maou/camera tracks share this review entry.
     * At the gate, move that scene basis to the actual pawn; never move the pawn
     * to the reference. Outcome relative tracks are adapted separately below.
     */
    UPROPERTY(EditInstanceOnly, BlueprintReadWrite, Category="Ending|Entry") bool bUseEntryRelativeArrival = false;
    UPROPERTY(EditInstanceOnly, BlueprintReadWrite, Category="Ending|Entry") FTransform ArrivalReferenceEntry;
    UPROPERTY(EditInstanceOnly, BlueprintReadWrite, Category="Ending|Entry") FTransform ArrivalReferenceFirstCamera;
    UPROPERTY(EditInstanceOnly, BlueprintReadWrite, Category="Ending|Entry") FTransform ArrivalReferenceLeaveBox;
    UPROPERTY(EditInstanceOnly, BlueprintReadWrite, Category="Ending|Entry") FTransform ArrivalReferenceStayBox;
    /** Adapt the authored relative pawn channels from the actual choice entry.
     * Disabled by default for legacy content and lifecycle-only fixtures. */
    UPROPERTY(EditInstanceOnly, BlueprintReadWrite, Category="Ending|Entry") bool bAdaptOutcomePlayer = false;
    UPROPERTY(EditInstanceOnly, BlueprintReadWrite, Category="Ending|Entry") FTransform StayReferenceEntry;
    /** Maou breathes while she waits for the choice. E1 pauses on its last frame, so this looping clip
     * (authored from that frame's pose) plays on the actor's mesh during the choice only. Optional. */
    UPROPERTY(EditInstanceOnly, BlueprintReadWrite, Category="Ending|Wait") TObjectPtr<AActor> WaitingBreathActor;
    UPROPERTY(EditInstanceOnly, BlueprintReadWrite, Category="Ending|Wait") TObjectPtr<UAnimSequence> WaitingBreathClip;
    static bool MakeArrivalOrigin(const FTransform& ReferenceEntry, const FTransform& ActualEntry, FTransform& Origin);
    /** BP must bind a content-validated media/epilogue consumer before arming. */
    UPROPERTY(BlueprintAssignable, Category="Ending") FCatrunEpilogueRequested OnEpilogueRequested;
    UPROPERTY(BlueprintAssignable, Category="Ending") FCatrunSequenceFailure OnFailure;

    virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* TickFunction) override;
    virtual void EndPlay(const EEndPlayReason::Type Reason) override;
    virtual void OnUnregister() override;
private:
#if WITH_DEV_AUTOMATION_TESTS
    friend class FCinematicSequenceBridgeTest;
    bool bAllowUnstagedTest = false;
#endif
    bool Validate(FText& Failure) const;
    bool StartSequence(ALevelSequenceActor* Actor, ECatrunCinematicPhase Phase);
    bool BindActualPlayer(FText& Failure);
    bool PrepareArrivalScene(FText& Failure);
    void RestoreArrivalScene();
    bool PrepareOutcomePlayer(ALevelSequenceActor* Actor, FText& Failure);
    bool UpdateOutcomePlayer(const UMovieSceneSequencePlayer& Sequence, FFrameTime Current, FText& Failure);
    void RetirePlayers();
    void StartWaitingBreath();
    void Fail(const FText& Reason);
    void SequenceUpdated(const UMovieSceneSequencePlayer& Sequence, FFrameTime Current, FFrameTime Previous);
    UFUNCTION() void GateOpening();
    UFUNCTION() void PhaseChanged(ECatrunCinematicPhase Phase, int32 Id, ECatrunEnding Ending);
    UFUNCTION() void SequenceFinished();
    UFUNCTION() void SequenceStopped();

    TWeakObjectPtr<ACharacter> Player;
    TWeakObjectPtr<ACatrunStage3Objectives> BoundObjectives;
    TWeakObjectPtr<UCatrunCinematicFlowComponent> BoundFlow;
    UPROPERTY(Transient) TObjectPtr<ULevelSequencePlayer> ActivePlayer;
    UPROPERTY(Transient) TArray<TObjectPtr<ULevelSequencePlayer>> PlayedPlayers;
    TArray<uint8> PreviousCompletionOverrides;
    UPROPERTY(Transient) TArray<TObjectPtr<ALevelSequenceActor>> BoundSequenceActors;
    UPROPERTY(Transient) TArray<TObjectPtr<UMovieSceneBindingOverrides>> PreviousOverrides;
    UPROPERTY(Transient) TArray<TObjectPtr<UMovieSceneBindingOverrides>> OwnedOverrides;
    UPROPERTY(Transient) TObjectPtr<UAnimInstance> SavedPlayerAnimInstance;
    TWeakObjectPtr<USkeletalMeshComponent> PlayerMesh;
    uint8 SavedAnimationMode = 0;
    int32 PlaybackId = 0;
    ECatrunCinematicPhase PlayingPhase = ECatrunCinematicPhase::Idle;
    ECatrunCinematicPhase PendingPhase = ECatrunCinematicPhase::Idle;
    ECatrunEnding PendingEnding = ECatrunEnding::None;
    bool bArmed = false, bStarted = false, bCleaning = false, bEnding = false;
    bool bPhasePending = false, bFinished = false, bStopped = false;
    FCatrunEndingEntryMotion EntryMotion;
    FText MotionFailure;
    FText LastArmFailure;
    UPROPERTY(Transient) TArray<TObjectPtr<UObject>> PreviousSceneInstanceData;
    UPROPERTY(Transient) TArray<TObjectPtr<UDefaultLevelSequenceInstanceData>> OwnedSceneInstanceData;
    TArray<TWeakObjectPtr<ALevelSequenceActor>> OriginSequenceActors;
    TArray<bool> PreviousOverrideInstanceData;
    FTransform SharedSceneOrigin = FTransform::Identity;
    UPROPERTY(Transient) TObjectPtr<UMovieScene3DTransformSection> OutcomeTransformSection;
    FTransform OutcomeEntry = FTransform::Identity;
    FTransform OutcomeTargetEntry = FTransform::Identity;
    bool bStayOutcome = false;
    struct FPlacedSceneComponent
    {
        TWeakObjectPtr<USceneComponent> Component;
        FTransform Before, Applied;
    };
    TArray<FPlacedSceneComponent> EntrySceneComponents;
};
