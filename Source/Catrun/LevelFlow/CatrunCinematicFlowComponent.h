#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "CatrunLevelFlow.h"
#include "CatrunCinematicFlowComponent.generated.h"

class ACharacter;
class APlayerController;
class UBoxComponent;
class UInputComponent;
class UCatrunEndingChoiceComponent;
class UCatrunPuzzleRevealComponent;
class UCameraComponent;
class UCameraModifier_CameraShake;
class UGameViewportClient;
class SWidget;

UENUM(BlueprintType)
enum class ECatrunCinematicPhase : uint8 { Idle, Arrival, Choice, Outcome, Epilogue, Complete };
DECLARE_DYNAMIC_MULTICAST_DELEGATE_ThreeParams(FCatrunCinematicPhaseChanged, ECatrunCinematicPhase, Phase, int32, PlaybackId, ECatrunEnding, Ending);
DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(FCatrunCinematicReturnFailed, FText, Reason);

/** Ending control/flow adapter. BP owns real sequences, art, media and their completion callbacks.
 * Not auto-activated: the director validates its content and uses BeginEndingFromReveal for a continuous handoff.
 * Choice releases only player control. Suspension, travel exclusion and the fixed camera remain owned.
 * Nothing here supplies placeholder content, teleports the player, chooses staging or alters tutorial timing.
 */
UCLASS(ClassGroup=(Catrun), meta=(BlueprintSpawnableComponent))
class CATRUN_API UCatrunCinematicFlowComponent : public UActorComponent
{
    GENERATED_BODY()
public:
    UCatrunCinematicFlowComponent();

    UFUNCTION(BlueprintCallable, Category="Catrun|Ending")
    bool BeginEnding(ACharacter* Player, AActor* ArrivalCamera, UCatrunEndingChoiceComponent* ChoiceComponent, FText& Failure);
    /** Same-session final reveal handoff; preserves its input layer and suspension without a gameplay return. */
    UFUNCTION(BlueprintCallable, Category="Catrun|Ending")
    bool BeginEndingFromReveal(ACharacter* Player, AActor* ArrivalCamera, UCatrunEndingChoiceComponent* ChoiceComponent,
        UCatrunPuzzleRevealComponent* Reveal, int32 ExpectedRevealSession, FText& Failure);
    /** Invoke from the matching E1 sequence's natural completion, after placement/overlaps have settled. */
    UFUNCTION(BlueprintCallable, Category="Catrun|Ending")
    bool BeginPlayerChoice(int32 ExpectedPlaybackId, AActor* QuarterView, UBoxComponent* Leave, UBoxComponent* Stay, FText& Failure);
    /** Register each level-placed possessable camera before sequence playback. Spawnable camera cuts are unsupported.
     * The director must retain the final registered camera rather than restoring a pre-ending gameplay camera.
     * A newer unregistered camera is never restored over. */
    UFUNCTION(BlueprintCallable, Category="Catrun|Ending")
    bool RememberPresentationCamera(AActor* Camera);
    UFUNCTION(BlueprintCallable, Category="Catrun|Ending")
    bool OutcomePlaybackFinished(int32 ExpectedPlaybackId);
    /** Only a real completed epilogue calls this. Selection and cancelled playback never mark seen. */
    UFUNCTION(BlueprintCallable, Category="Catrun|Ending")
    bool EpiloguePlaybackFinished(int32 ExpectedPlaybackId);
    /** Previously watched ending only; permission is snapshotted at selection, never inferred from this run.
     * Invoke from the focused presentation widget; the gameplay controller's action stack remains blocked. */
    UFUNCTION(BlueprintCallable, Category="Catrun|Ending")
    bool SkipPreviouslySeenEnding(int32 ExpectedPlaybackId);
    /** Holds the completed presentation through travel. Rejection/failure permits an explicit retry. */
    UFUNCTION(BlueprintCallable, Category="Catrun|Ending")
    bool ReturnToMenuAfterEnding(int32 ExpectedPlaybackId);
    UFUNCTION(BlueprintCallable, Category="Catrun|Ending")
    void AbortEnding();
    UFUNCTION(BlueprintPure, Category="Catrun|Ending") ECatrunCinematicPhase GetPhase() const { return Phase; }
    UFUNCTION(BlueprintPure, Category="Catrun|Ending") int32 GetPlaybackId() const { return PlaybackId; }
    UFUNCTION(BlueprintPure, Category="Catrun|Ending") ECatrunEnding GetEnding() const { return SelectedEnding; }
    UFUNCTION(BlueprintPure, Category="Catrun|Ending") bool CanSkipSelectedEnding() const { return bPreviouslySeen; }
    /** Request acceptance only; the session's checkpoint state supplies the durable write result. */
    UFUNCTION(BlueprintPure, Category="Catrun|Ending") bool WasSeenSaveAccepted() const { return bSeenSaveAccepted; }
    UFUNCTION(BlueprintPure, Category="Catrun|Ending") bool IsReturnPending() const { return bReturnPending; }
    /** One viewport-owned mask survives every camera/media handoff until cleanup. */
    static constexpr float EndingLetterboxFraction = .102f;
    UFUNCTION(BlueprintPure, Category="Catrun|Ending") bool HasEndingLetterbox() const { return EndingLetterbox.IsValid(); }
    UFUNCTION(BlueprintPure, Category="Catrun|Ending") bool IsEndingCameraShakeSuppressed() const;
    UPROPERTY(BlueprintAssignable, Category="Catrun|Ending") FCatrunCinematicPhaseChanged OnPhaseChanged;
    UPROPERTY(BlueprintAssignable, Category="Catrun|Ending") FCatrunCinematicReturnFailed OnReturnFailed;

    virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* TickFunction) override;
    virtual void EndPlay(const EEndPlayReason::Type Reason) override;
    virtual void OnUnregister() override;
private:
    bool IsLive() const;
    bool Matches(int32 Id, ECatrunCinematicPhase Expected) const;
    bool ChangePhase(ECatrunCinematicPhase Next);
    bool BeginEndingInternal(ACharacter* Player, AActor* ArrivalCamera, UCatrunEndingChoiceComponent* ChoiceComponent,
        UCatrunPuzzleRevealComponent* Reveal, int32 ExpectedRevealSession, FText& Failure);
    bool LockPlayer(bool bAllowAirborne = false, bool bAdoptRevealInput = false);
    void UnlockPlayer();
    void Cleanup();
    void BeginPresentationMask();
    void EndPresentationMask();
    void NormalizePresentationCamera(AActor* Camera);
    UFUNCTION() void ChoiceSelected(ECatrunEnding Ending);
    UFUNCTION() void PossessionChanged(APawn* OldPawn, APawn* NewPawn);
    UFUNCTION() void SubjectEnded(AActor* Actor, EEndPlayReason::Type Reason);

    TWeakObjectPtr<ACharacter> Character;
    TWeakObjectPtr<APlayerController> Controller;
    TWeakObjectPtr<AActor> PreviousView;
    TWeakObjectPtr<UCatrunEndingChoiceComponent> Choice;
    TArray<TWeakObjectPtr<AActor>> OwnedViews;
    TMap<TWeakObjectPtr<UCameraComponent>, bool> SavedCameraAspectConstraints;
    TWeakObjectPtr<UCameraModifier_CameraShake> SuppressedShakeModifier;
    bool bOwnShakeSuppression = false;
    TWeakObjectPtr<UGameViewportClient> LetterboxViewport;
    TSharedPtr<SWidget> EndingLetterbox;
    UPROPERTY(Transient) TObjectPtr<UInputComponent> InputBlocker;
    ECatrunCinematicPhase Phase = ECatrunCinematicPhase::Idle;
    ECatrunEnding SelectedEnding = ECatrunEnding::None;
    int32 PlaybackId = 0;
    bool bOwnReservation = false, bOwnSuspension = false, bOwnInput = false, bOwnMovement = false;
    bool bChanging = false, bCleaning = false, bEnding = false, bPreviouslySeen = false;
    bool bArmingChoice = false, bSeenSaveAccepted = false, bReturnPending = false;
    ECatrunEnding PendingChoice = ECatrunEnding::None;
    bool bSavedMovementTick = false, bSavedControllerYaw = false;
    uint8 SavedMovementMode = 0, SavedCustomMode = 0;
};
