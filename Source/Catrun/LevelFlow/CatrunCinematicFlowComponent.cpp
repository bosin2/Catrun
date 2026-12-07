#include "CatrunCinematicFlowComponent.h"
#include "Speedrun/CatrunSpeedrunSubsystem.h"
#include "CatrunEndingChoiceComponent.h"
#include "Interaction/CatrunBasketInteractionComponent.h"
#include "Interaction/CatrunPuzzleSuspension.h"
#include "Interaction/CatrunPuzzleRevealComponent.h"
#include "Camera/CameraComponent.h"
#include "Camera/CameraActor.h"
#include "Camera/PlayerCameraManager.h"
#include "Camera/CameraModifier_CameraShake.h"
#include "Components/CapsuleComponent.h"
#include "Components/InputComponent.h"
#include "Engine/World.h"
#include "Engine/GameViewportClient.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "Rendering/DrawElements.h"
#include "Styling/CoreStyle.h"
#include "Widgets/SLeafWidget.h"

namespace
{
    class SEndingLetterbox : public SLeafWidget
    {
    public:
        SLATE_BEGIN_ARGS(SEndingLetterbox) {} SLATE_END_ARGS()
        void Construct(const FArguments&) {}
        virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D::ZeroVector; }
        virtual int32 OnPaint(const FPaintArgs&, const FGeometry& Geometry, const FSlateRect&,
            FSlateWindowElementList& Elements, int32 Layer, const FWidgetStyle&, bool) const override
        {
            const FVector2f Size(Geometry.GetLocalSize());
            const float Height = Size.Y * UCatrunCinematicFlowComponent::EndingLetterboxFraction;
            const FSlateBrush* Brush = FCoreStyle::Get().GetBrush(TEXT("WhiteBrush"));
            const FVector2f BarSize(Size.X, Height);
            FSlateDrawElement::MakeBox(Elements, Layer, Geometry.ToPaintGeometry(BarSize, FSlateLayoutTransform()),
                Brush, ESlateDrawEffect::None, FLinearColor::Black);
            FSlateDrawElement::MakeBox(Elements, Layer,
                Geometry.ToPaintGeometry(BarSize, FSlateLayoutTransform(FVector2f(0.f, Size.Y - Height))),
                Brush, ESlateDrawEffect::None, FLinearColor::Black);
            return Layer;
        }
    };
}

UCatrunCinematicFlowComponent::UCatrunCinematicFlowComponent()
{
    PrimaryComponentTick.bCanEverTick = true;
    PrimaryComponentTick.bStartWithTickEnabled = false;
    bAutoActivate = false;
}

void UCatrunCinematicFlowComponent::NormalizePresentationCamera(AActor* Camera)
{
    auto* Component = IsValid(Camera) ? Camera->FindComponentByClass<UCameraComponent>() : nullptr;
    if (!Component || SavedCameraAspectConstraints.Contains(Component)) return;
    SavedCameraAspectConstraints.Add(Component, Component->bConstrainAspectRatio);
    // The single viewport mask owns framing across camera cuts and fullscreen media.
    // Camera bars would otherwise stack with it or disappear at the media handoff.
    Component->bConstrainAspectRatio = false;
}

void UCatrunCinematicFlowComponent::BeginPresentationMask()
{
    auto* PC = Controller.Get();
    auto* Manager = PC ? PC->PlayerCameraManager.Get() : nullptr;
    if (Manager)
    {
        Manager->StopAllCameraShakes(true);
        auto* Modifier = Cast<UCameraModifier_CameraShake>(Manager->FindCameraModifierByClass(UCameraModifier_CameraShake::StaticClass()));
        SuppressedShakeModifier = Modifier;
        bOwnShakeSuppression = Modifier && !Modifier->IsDisabled() && !Modifier->IsPendingDisable();
        if (Modifier) Modifier->DisableModifier(true);
    }
    auto* Viewport = GetWorld() ? GetWorld()->GetGameViewport() : nullptr;
    if (!Viewport || EndingLetterbox.IsValid()) return;
    EndingLetterbox = SNew(SEndingLetterbox).Visibility(EVisibility::HitTestInvisible);
    LetterboxViewport = Viewport;
    Viewport->AddViewportWidgetContent(EndingLetterbox.ToSharedRef(), 2000);
}

bool UCatrunCinematicFlowComponent::IsEndingCameraShakeSuppressed() const
{
    return SuppressedShakeModifier.IsValid() && SuppressedShakeModifier->IsDisabled();
}

void UCatrunCinematicFlowComponent::EndPresentationMask()
{
    if (EndingLetterbox.IsValid() && LetterboxViewport.IsValid())
        LetterboxViewport->RemoveViewportWidgetContent(EndingLetterbox.ToSharedRef());
    EndingLetterbox.Reset();
    LetterboxViewport.Reset();
    for (const auto& Entry : SavedCameraAspectConstraints)
        if (auto* Camera = Entry.Key.Get(); Camera && !Camera->bConstrainAspectRatio)
            Camera->bConstrainAspectRatio = Entry.Value;
    SavedCameraAspectConstraints.Reset();
    // Drop any gate impact queued while the modifier was disabled; never replay it on return.
    if (auto* PC = Controller.Get(); SuppressedShakeModifier.IsValid() && PC && PC->PlayerCameraManager)
        PC->PlayerCameraManager->StopAllCameraShakes(true);
    if (auto* Modifier = SuppressedShakeModifier.Get(); Modifier && bOwnShakeSuppression && Modifier->IsDisabled())
        Modifier->EnableModifier();
    SuppressedShakeModifier.Reset();
    bOwnShakeSuppression = false;
}

bool UCatrunCinematicFlowComponent::IsLive() const
{
    return !bEnding && !bCleaning && IsRegistered() && HasBegunPlay() && GetWorld() && !GetWorld()->bIsTearingDown
        && IsValid(GetOwner()) && !GetOwner()->IsActorBeingDestroyed()
        && Character.IsValid() && !Character->IsActorBeingDestroyed()
        && Controller.IsValid() && !Controller->IsActorBeingDestroyed()
        && Controller->GetPawn() == Character.Get() && Character->GetController() == Controller.Get()
        && Choice.IsValid() && Choice->IsRegistered() && Choice->GetOwner() == GetOwner();
}

bool UCatrunCinematicFlowComponent::Matches(int32 Id, ECatrunCinematicPhase Expected) const
{
    return IsLive() && Id == PlaybackId && Phase == Expected && !bChanging;
}

bool UCatrunCinematicFlowComponent::ChangePhase(ECatrunCinematicPhase Next)
{
    Phase = Next;
    const int32 Id = PlaybackId;
    OnPhaseChanged.Broadcast(Next, Id, SelectedEnding);
    return IsLive() && Id == PlaybackId && Phase == Next;
}

bool UCatrunCinematicFlowComponent::BeginEnding(ACharacter* Player, AActor* ArrivalCamera,
    UCatrunEndingChoiceComponent* ChoiceComponent, FText& Failure)
{
    return BeginEndingInternal(Player, ArrivalCamera, ChoiceComponent, nullptr, 0, Failure);
}
bool UCatrunCinematicFlowComponent::BeginEndingFromReveal(ACharacter* Player, AActor* ArrivalCamera,
    UCatrunEndingChoiceComponent* ChoiceComponent, UCatrunPuzzleRevealComponent* Reveal, int32 ExpectedRevealSession, FText& Failure)
{
    if (!IsValid(Reveal)) { Failure = FText::FromString(TEXT("A live final reveal is required.")); return false; }
    return BeginEndingInternal(Player, ArrivalCamera, ChoiceComponent, Reveal, ExpectedRevealSession, Failure);
}
bool UCatrunCinematicFlowComponent::BeginEndingInternal(ACharacter* Player, AActor* ArrivalCamera,
    UCatrunEndingChoiceComponent* ChoiceComponent, UCatrunPuzzleRevealComponent* Reveal, int32 ExpectedRevealSession, FText& Failure)
{
    Failure = FText::GetEmpty();
    auto Reject = [&Failure](const TCHAR* Reason) { Failure = FText::FromString(Reason); return false; };
    if (Phase != ECatrunCinematicPhase::Idle || bChanging || bCleaning || bEnding || !IsRegistered() || !HasBegunPlay()
        || !GetWorld() || GetWorld()->bIsTearingDown || !IsValid(GetOwner()) || GetOwner()->IsActorBeingDestroyed())
        return Reject(TEXT("Ending director is not live and idle."));
    TGuardValue<bool> Changing(bChanging, true);
    auto* PC = IsValid(Player) ? Cast<APlayerController>(Player->GetController()) : nullptr;
    auto* Move = Player ? Player->GetCharacterMovement() : nullptr;
    if (!IsValid(PC) || PC->IsActorBeingDestroyed() || Player->IsActorBeingDestroyed() || Player->GetWorld() != GetWorld()
        || !PC->IsLocalController() || !PC->GetLocalPlayer() || PC->GetPawn() != Player
        || (!Reveal && (PC->IsMoveInputIgnored() || PC->IsLookInputIgnored())) || GetWorld()->IsPaused() || PC->bCinematicMode
        || !PC->PlayerCameraManager || PC->PlayerCameraManager->bEnableFading || !IsValid(PC->GetViewTarget()))
        return Reject(TEXT("Player input/view is unavailable; complete the final reveal handoff before starting E1."));
    if (Reveal && !Reveal->CanHandOffEnding(PC, ExpectedRevealSession))
        return Reject(TEXT("Final reveal session, camera or input ownership changed."));
    if (Reveal && ArrivalCamera == Reveal->GetRevealCamera())
        return Reject(TEXT("E1 must provide its own persistent camera, not the retiring reveal camera."));
    if (!Move || Move->MovementMode != MOVE_Walking || !Move->IsComponentTickEnabled()
        || !Player->GetCapsuleComponent()->IsQueryCollisionEnabled())
        return Reject(TEXT("Ending requires a walking collision-enabled player."));
    if (const auto* Actions = Player->FindComponentByClass<UCatrunBasketInteractionComponent>(); Actions && (Actions->Busy || Actions->IsHidden))
        return Reject(TEXT("Player is busy with another interaction."));
    if (!IsValid(ArrivalCamera) || ArrivalCamera->GetWorld() != GetWorld() || ArrivalCamera->IsActorBeingDestroyed()
        || !ArrivalCamera->FindComponentByClass<UCameraComponent>() || !IsValid(ChoiceComponent)
        || ChoiceComponent->GetOwner() != GetOwner() || !ChoiceComponent->IsRegistered() || !ChoiceComponent->HasBegunPlay()
        || ChoiceComponent->IsChoiceActive()) return Reject(TEXT("Explicit live camera and idle owned choice component are required."));
    auto* Guard = UCatrunPuzzleSuspension::Get(this);
    auto* Flow = UCatrunLevelFlowSubsystem::Get(this);
    if (!Guard || !Flow || !Flow->ReserveExitTransition(this, Reveal)) return Reject(TEXT("Another presentation owns gameplay."));
    bOwnReservation = true;
    if (Reveal ? !Reveal->TakeEndingOwnership(this, PC, ExpectedRevealSession, PreviousView, InputBlocker) : !Guard->Acquire(this))
    { Cleanup(); return Reject(TEXT("Another presentation owns enemy suspension.")); }
    bOwnSuspension = true;
    bOwnInput = Reveal != nullptr;
    Character = Player; Controller = PC; Choice = ChoiceComponent;
    if (!Reveal) PreviousView = PC->GetViewTarget();
    SelectedEnding = PendingChoice = ECatrunEnding::None;
    bPreviouslySeen = bSeenSaveAccepted = bReturnPending = false;
    PlaybackId = PlaybackId == MAX_int32 ? 1 : PlaybackId + 1;
    Phase = ECatrunCinematicPhase::Arrival;
    PC->OnPossessedPawnChanged.AddUniqueDynamic(this, &ThisClass::PossessionChanged);
    PC->OnEndPlay.AddUniqueDynamic(this, &ThisClass::SubjectEnded);
    Player->OnEndPlay.AddUniqueDynamic(this, &ThisClass::SubjectEnded);
    ChoiceComponent->OnChoiceSelected.AddUniqueDynamic(this, &ThisClass::ChoiceSelected);
    OwnedViews.AddUnique(ArrivalCamera);
    NormalizePresentationCamera(ArrivalCamera);
    PC->SetViewTarget(ArrivalCamera);
    const bool Acquired = IsLive() && LockPlayer(false, Reveal != nullptr);
    if (Reveal) Reveal->FinishEndingHandoff();
    if (!Acquired || !IsLive() || Phase != ECatrunCinematicPhase::Arrival)
    { Cleanup(); return Reject(TEXT("Ending ownership changed during acquisition.")); }
    BeginPresentationMask();
    SetComponentTickEnabled(true);
    // Reaching the ending stops a speedrun clock; choosing and watching the ending costs no time.
    UCatrunSpeedrunSubsystem::NotifyStageGoal(this);
    return ChangePhase(ECatrunCinematicPhase::Arrival);
}

bool UCatrunCinematicFlowComponent::LockPlayer(bool bAllowAirborne, bool bAdoptRevealInput)
{
    if (!IsLive() || bOwnMovement || (bAdoptRevealInput ? (!bOwnInput || !InputBlocker) : bOwnInput)) return false;
    auto* PC = Controller.Get();
    auto* Cat = Character.Get();
    auto* Move = Cat->GetCharacterMovement();
    if (!Move || (!bAdoptRevealInput && (PC->IsMoveInputIgnored() || PC->IsLookInputIgnored()))
        || (Move->MovementMode != MOVE_Walking && !(bAllowAirborne && Move->MovementMode == MOVE_Falling))
        || !Move->IsComponentTickEnabled()) return false;
    SavedMovementMode = Move->MovementMode; SavedCustomMode = Move->CustomMovementMode;
    bSavedMovementTick = Move->IsComponentTickEnabled(); bSavedControllerYaw = Cat->bUseControllerRotationYaw;
    if (!bAdoptRevealInput)
    {
        PC->SetIgnoreMoveInput(true); PC->SetIgnoreLookInput(true); bOwnInput = true;
        InputBlocker = NewObject<UInputComponent>(PC);
        InputBlocker->Priority = MAX_int32; InputBlocker->bBlockInput = true;
        InputBlocker->RegisterComponent(); PC->PushInputComponent(InputBlocker);
    }
    bOwnMovement = true;
    Move->SetComponentTickEnabled(false); Cat->bUseControllerRotationYaw = false;
    Cat->ConsumeMovementInputVector(); Move->StopMovementImmediately();
    Move->SetMovementMode(MOVE_None);
    return IsLive() && bOwnMovement && bOwnInput;
}

void UCatrunCinematicFlowComponent::UnlockPlayer()
{
    // Retire ownership flags before setters can dispatch synchronous gameplay callbacks.
    const bool RestoreMovement = bOwnMovement; bOwnMovement = false;
    const bool RestoreInput = bOwnInput; bOwnInput = false;
    if (auto* PC = Controller.Get())
    {
        if (InputBlocker) PC->PopInputComponent(InputBlocker);
        if (RestoreInput) { PC->SetIgnoreMoveInput(false); PC->SetIgnoreLookInput(false); }
    }
    if (InputBlocker) InputBlocker->DestroyComponent();
    InputBlocker = nullptr;
    if (auto* Cat = Character.Get(); RestoreMovement && Cat && !Cat->IsActorBeingDestroyed())
    {
        auto* Move = Cat->GetCharacterMovement();
        // Preserve newer explicit movement ownership rather than overriding it.
        if (Move && Move->MovementMode == MOVE_None && !Move->IsComponentTickEnabled())
        {
            if (!Cat->bUseControllerRotationYaw) Cat->bUseControllerRotationYaw = bSavedControllerYaw;
            Move->SetComponentTickEnabled(bSavedMovementTick);
            Move->SetMovementMode(static_cast<EMovementMode>(SavedMovementMode), SavedCustomMode);
        }
    }
}

bool UCatrunCinematicFlowComponent::BeginPlayerChoice(int32 Id, AActor* QuarterView,
    UBoxComponent* Leave, UBoxComponent* Stay, FText& Failure)
{
    Failure = FText::GetEmpty();
    if (!Matches(Id, ECatrunCinematicPhase::Arrival) || !IsValid(QuarterView)
        || QuarterView->GetWorld() != GetWorld() || QuarterView->IsActorBeingDestroyed()
        || !QuarterView->FindComponentByClass<UCameraComponent>())
    { Failure = FText::FromString(TEXT("E1 completion must match the active playback and a live quarter-view camera.")); return false; }
    TGuardValue<bool> Changing(bChanging, true);
    TGuardValue<bool> Arming(bArmingChoice, true);
    if (!Choice->BeginChoice(Character.Get(), Leave, Stay, Failure)) return false;
    OwnedViews.AddUnique(QuarterView);
    NormalizePresentationCamera(QuarterView);
    Controller->SetViewTarget(QuarterView);
    UnlockPlayer();
    if (!IsLive() || (!Choice->IsChoiceActive() && PendingChoice == ECatrunEnding::None)
        || Character->GetCharacterMovement()->MovementMode != MOVE_Walking
        || Controller->IsMoveInputIgnored() || Controller->IsLookInputIgnored())
    { Cleanup(); Failure = FText::FromString(TEXT("Player control could not be restored for E2.")); return false; }
    return ChangePhase(ECatrunCinematicPhase::Choice);
}

bool UCatrunCinematicFlowComponent::RememberPresentationCamera(AActor* Camera)
{
    if (!IsLive() || Phase == ECatrunCinematicPhase::Idle || !IsValid(Camera) || Camera->IsActorBeingDestroyed()
        || Camera->GetWorld() != GetWorld() || !Camera->FindComponentByClass<UCameraComponent>()) return false;
    OwnedViews.AddUnique(Camera);
    NormalizePresentationCamera(Camera);
    return true;
}

void UCatrunCinematicFlowComponent::ChoiceSelected(ECatrunEnding Ending)
{
    if (bArmingChoice && IsLive() && (Ending == ECatrunEnding::Leave || Ending == ECatrunEnding::Stay))
    {
        // A synchronous E2 phase/movement callback may enter a real box before activation unwinds.
        // Keep the committed choice and consume it next tick instead of silently losing it.
        PendingChoice = Ending;
        return;
    }
    if (!Matches(PlaybackId, ECatrunCinematicPhase::Choice)
        || (Ending != ECatrunEnding::Leave && Ending != ECatrunEnding::Stay)) return;
    TGuardValue<bool> Changing(bChanging, true);
    if (!LockPlayer(true)) { Cleanup(); return; }
    SelectedEnding = Ending;
    if (auto* Session = UCatrunLevelFlowLibrary::GetFlowSession(this)) bPreviouslySeen = Session->CanSkipEnding(Ending);
    // Speedrun is unlocked only after an ending; its endings are always skippable.
    bPreviouslySeen |= UCatrunSpeedrunSubsystem::IsSpeedrunWorld(this);
    ChangePhase(ECatrunCinematicPhase::Outcome);
}

bool UCatrunCinematicFlowComponent::OutcomePlaybackFinished(int32 Id)
{
    if (!Matches(Id, ECatrunCinematicPhase::Outcome)) return false;
    TGuardValue<bool> Changing(bChanging, true);
    return ChangePhase(ECatrunCinematicPhase::Epilogue);
}

bool UCatrunCinematicFlowComponent::EpiloguePlaybackFinished(int32 Id)
{
    if (!Matches(Id, ECatrunCinematicPhase::Epilogue)) return false;
    TGuardValue<bool> Changing(bChanging, true);
    auto* Session = UCatrunLevelFlowLibrary::GetFlowSession(this);
    bSeenSaveAccepted = Session && Session->MarkEndingSeen(SelectedEnding);
    // Playback can finish even when profile I/O is unavailable. Do not trap the user in the epilogue.
    // The explicit flag reports request acceptance, never durable-save success.
    return ChangePhase(ECatrunCinematicPhase::Complete);
}

bool UCatrunCinematicFlowComponent::SkipPreviouslySeenEnding(int32 Id)
{
    if (!bPreviouslySeen || (!Matches(Id, ECatrunCinematicPhase::Outcome) && !Matches(Id, ECatrunCinematicPhase::Epilogue))) return false;
    TGuardValue<bool> Changing(bChanging, true);
    return ChangePhase(ECatrunCinematicPhase::Complete);
}

bool UCatrunCinematicFlowComponent::ReturnToMenuAfterEnding(int32 Id)
{
    if (!Matches(Id, ECatrunCinematicPhase::Complete) || bReturnPending) return false;
    TGuardValue<bool> Changing(bChanging, true);
    auto* Flow = UCatrunLevelFlowSubsystem::Get(this);
    if (!Flow) return false;
    bReturnPending = true;
    const TWeakObjectPtr<UCatrunCinematicFlowComponent> WeakThis(this);
    const bool Accepted = Flow->ReturnToMenuForPresentation(this, [WeakThis, Id](const FString& Reason)
    {
        auto* Self = WeakThis.Get();
        if (!Self || !Self->IsLive() || Self->PlaybackId != Id || Self->Phase != ECatrunCinematicPhase::Complete) return;
        Self->bReturnPending = false;
        Self->OnReturnFailed.Broadcast(FText::FromString(Reason));
    });
    if (!Accepted && IsLive() && PlaybackId == Id)
    {
        bReturnPending = false;
        OnReturnFailed.Broadcast(NSLOCTEXT("Catrun", "EndingMenuTravelRejected", "메뉴를 불러오지 못했습니다. 다시 시도해 주세요."));
    }
    // No cleanup here: the last epilogue frame and all gameplay guards survive the deferred travel.
    return Accepted;
}

void UCatrunCinematicFlowComponent::Cleanup()
{
    if (bCleaning) return;
    TGuardValue<bool> Cleaning(bCleaning, true);
    const bool WasActive = Phase != ECatrunCinematicPhase::Idle;
    if (bReturnPending && !bEnding && GetWorld() && !GetWorld()->bIsTearingDown)
        if (auto* Flow = UCatrunLevelFlowSubsystem::Get(this)) Flow->AbortOwnedTravel(this);
    Phase = ECatrunCinematicPhase::Idle;
    SetComponentTickEnabled(false);
    if (auto* Component = Choice.Get())
    {
        Component->OnChoiceSelected.RemoveDynamic(this, &ThisClass::ChoiceSelected);
        Component->AbortChoice();
    }
    if (auto* PC = Controller.Get())
    {
        PC->OnPossessedPawnChanged.RemoveDynamic(this, &ThisClass::PossessionChanged);
        PC->OnEndPlay.RemoveDynamic(this, &ThisClass::SubjectEnded);
        if (!PC->IsActorBeingDestroyed() && PreviousView.IsValid() && !PreviousView->IsActorBeingDestroyed()
            && OwnedViews.Contains(PC->GetViewTarget())) PC->SetViewTarget(PreviousView.Get());
    }
    if (auto* Cat = Character.Get()) Cat->OnEndPlay.RemoveDynamic(this, &ThisClass::SubjectEnded);
    UnlockPlayer();
    EndPresentationMask();
    if (bOwnSuspension) if (auto* Guard = UCatrunPuzzleSuspension::Get(this)) Guard->Release(this);
    if (bOwnReservation) if (auto* Flow = UCatrunLevelFlowSubsystem::Get(this)) Flow->ReleaseExitTransition(this);
    bOwnSuspension = bOwnReservation = false;
    Character.Reset(); Controller.Reset(); Choice.Reset(); PreviousView.Reset(); OwnedViews.Reset();
    SelectedEnding = PendingChoice = ECatrunEnding::None;
    bPreviouslySeen = bSeenSaveAccepted = bReturnPending = false;
    // The consumer stops its owned sequence/media on Idle. Cleanup cannot be reentered or restarted here.
    if (WasActive && !bEnding && GetWorld() && !GetWorld()->bIsTearingDown
        && IsValid(GetOwner()) && !GetOwner()->IsActorBeingDestroyed())
        OnPhaseChanged.Broadcast(ECatrunCinematicPhase::Idle, PlaybackId, ECatrunEnding::None);
}

void UCatrunCinematicFlowComponent::AbortEnding() { Cleanup(); }
void UCatrunCinematicFlowComponent::PossessionChanged(APawn*, APawn*) { if (!IsLive()) Cleanup(); }
void UCatrunCinematicFlowComponent::SubjectEnded(AActor*, EEndPlayReason::Type) { Cleanup(); }
void UCatrunCinematicFlowComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* TickFunction)
{
    Super::TickComponent(DeltaTime, TickType, TickFunction);
    if (Phase == ECatrunCinematicPhase::Idle) return;
    if (Phase == ECatrunCinematicPhase::Choice && PendingChoice != ECatrunEnding::None)
    {
        const auto Ending = PendingChoice; PendingChoice = ECatrunEnding::None;
        ChoiceSelected(Ending);
    }
    if (!IsLive() || !IsValid(Controller->GetViewTarget()) || !OwnedViews.Contains(Controller->GetViewTarget())
        || (Phase == ECatrunCinematicPhase::Choice && !Choice->IsChoiceActive())) Cleanup();
}
void UCatrunCinematicFlowComponent::EndPlay(const EEndPlayReason::Type Reason)
{
    bEnding = true; Cleanup(); Super::EndPlay(Reason);
}
void UCatrunCinematicFlowComponent::OnUnregister() { Cleanup(); Super::OnUnregister(); }
