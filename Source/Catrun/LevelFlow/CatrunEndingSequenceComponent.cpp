#include "CatrunEndingSequenceComponent.h"
#include "CatrunEndingChoiceComponent.h"
#include "Interaction/CatrunStage3Objectives.h"
#include "Interaction/CatrunPuzzleRevealComponent.h"
#include "Camera/CameraComponent.h"
#include "Components/BoxComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Animation/AnimInstance.h"
#include "AnimSequencerInstance.h"
#include "SequencerAnimationSupport.h"
#include "GameFramework/Character.h"
#include "GameFramework/PlayerController.h"
#include "Engine/World.h"
#include "LevelSequence.h"
#include "LevelSequenceActor.h"
#include "LevelSequencePlayer.h"
#include "DefaultLevelSequenceInstanceData.h"
#include "MovieScene.h"
#include "MovieSceneTrack.h"
#include "Sections/MovieSceneCameraCutSection.h"
#include "Tracks/MovieSceneSubTrack.h"
#include "Animation/AnimSequence.h"
#include "Sections/MovieSceneSkeletalAnimationSection.h"
#include "Tracks/MovieScene3DTransformTrack.h"
#include "Sections/MovieScene3DTransformSection.h"
#include "Channels/MovieSceneChannelProxy.h"

namespace
{
bool IsSequencerDriven(UAnimInstance* Instance)
{
    auto* Support = Cast<ISequencerAnimationSupport>(Instance);
    return Support && Cast<UAnimSequencerInstance>(Support->GetSourceAnimInstance());
}

bool HasLiveSequenceEvaluation(ULevelSequencePlayer* SequencePlayer)
{
    // UObject validity outlives ALevelSequenceActor::EndPlay. That EndPlay calls
    // TearDown(), clearing the evaluation shared state while the UObject remains
    // referenced by this bridge until its own (unordered) EndPlay runs.
    if (!IsValid(SequencePlayer) || !SequencePlayer->IsValid()) return false;
    const auto* Actor = SequencePlayer->GetTypedOuter<ALevelSequenceActor>();
    const auto* World = Actor ? Actor->GetWorld() : nullptr;
    return IsValid(Actor) && Actor->HasActorBegunPlay() && !Actor->IsActorBeingDestroyed()
        && World && !World->bIsTearingDown;
}
}

UCatrunEndingSequenceComponent::UCatrunEndingSequenceComponent()
{
    PrimaryComponentTick.bCanEverTick = true;
    PrimaryComponentTick.bStartWithTickEnabled = false;
    bAutoActivate = false;
}

bool UCatrunEndingSequenceComponent::Validate(FText& Failure) const
{
    auto Reject = [&Failure](const TCHAR* Text) { Failure = FText::FromString(Text); return false; };
    // A configured production sequence must use the exact reviewed endpoint clips.
    // Unconfigured maps remain inactive. The transient fixture tests lifecycle alone.
#if WITH_DEV_AUTOMATION_TESTS
    if (!bAllowUnstagedTest)
#endif
    {
        if (!IsValid(StepTurnClip) || !IsValid(HeldGazeClip) || StepTurnClip->bEnableRootMotion
            || StepTurnClip->bForceRootLock || HeldGazeClip->bEnableRootMotion || HeldGazeClip->bForceRootLock
            || !FMath::IsNearlyEqual(StepTurnClip->GetPlayLength(), 43. / 30., 1.e-4)
            || !FMath::IsFinite(EntryWalkCm) || EntryWalkCm <= 0 || EntryWalkCm > 200)
            return Reject(TEXT("Actual-entry capsule staging requires configured embedded-root StepTurn and HeldGaze clips."));
    }
    const auto Live = [this](const AActor* A) { return IsValid(A) && !A->IsActorBeingDestroyed() && A->GetWorld() == GetWorld(); };
    if (!IsRegistered() || !HasBegunPlay() || bEnding || bCleaning || !GetWorld() || GetWorld()->bIsTearingDown
        || !Live(GetOwner()) || !Live(Objectives) || !IsValid(Flow) || !IsValid(Choice)
        || Flow->GetOwner() != GetOwner() || Choice->GetOwner() != GetOwner()
        || !Flow->IsRegistered() || !Choice->IsRegistered() || Flow->GetPhase() != ECatrunCinematicPhase::Idle)
        return Reject(TEXT("Ending director requires live owned flow/choice components and Stage3 objectives."));
    if (!OnEpilogueRequested.IsBound()) return Reject(TEXT("Bind the validated real epilogue consumer before arming the ending."));
    if (LeaveBox == StayBox || !IsValid(LeaveBox) || !IsValid(StayBox)
        || !LeaveBox->IsRegistered() || !StayBox->IsRegistered()
        || LeaveBox->GetWorld() != GetWorld() || StayBox->GetWorld() != GetWorld())
        return Reject(TEXT("Ending director requires distinct registered choice volumes."));
    if (!PresentationCameras.Contains(FirstCamera) || !PresentationCameras.Contains(QuarterView))
        return Reject(TEXT("All endpoint cameras must be listed as owned presentation cameras."));
    for (AActor* Camera : PresentationCameras)
        if (!Live(Camera) || !Camera->FindComponentByClass<UCameraComponent>())
            return Reject(TEXT("Presentation camera is missing or belongs to another world."));
    if (Arrival == LeaveOutcome || Arrival == StayOutcome || LeaveOutcome == StayOutcome)
        return Reject(TEXT("E1, A and B require distinct sequence actors."));
    for (auto* Actor : {Arrival.Get(), LeaveOutcome.Get(), StayOutcome.Get()})
    {
        if (!Live(Actor) || !Actor->GetSequence() || !Actor->GetSequencePlayer())
            return Reject(TEXT("All three real level sequence actors must be loaded and initialized."));
        const auto& Settings = Actor->PlaybackSettings;
        auto* SequencePlayer = Actor->GetSequencePlayer();
        const auto* Movie = Actor->GetSequence()->GetMovieScene();
        const auto& PlayerBindings = Actor->FindNamedBindings(TEXT("CatrunEndingPlayer"));
        if (PlayerBindings.Num() != 1 || PlayerBindings[0].GetRelativeSequenceID() != MovieSceneSequenceID::Root)
            return Reject(TEXT("Each sequence must have exactly one root CatrunEndingPlayer possessable tag."));
        if (!Movie || Movie->GetSpawnableCount() || !Movie->GetCameraCutTrack()
            || Movie->GetCameraCutTrack()->GetAllSections().IsEmpty() || SequencePlayer->GetDuration().AsSeconds() <= 0
            || SequencePlayer->IsPlaying() || SequencePlayer->IsPaused()
            || Settings.bAutoPlay || Settings.LoopCount.Value != 0 || Settings.PlayRate != 1.f
            || Settings.StartTime != 0.f || Settings.bRandomStartTime || !Settings.bPauseAtEnd
            || Settings.bDisableMovementInput || Settings.bDisableLookAtInput || Settings.bHidePlayer || Settings.bHideHud
            || Settings.bDisableCameraCuts)
            return Reject(TEXT("Ending sequences require possessable cuts, finite forward playback, pause-at-end and flow-owned control."));
        if (Actor == Arrival && StepTurnClip && HeldGazeClip)
        {
            const auto* Binding = Movie->FindBinding(PlayerBindings[0].GetGuid());
            bool bStep = false, bHeld = false;
            if (!Binding || Movie->GetDisplayRate() != FFrameRate(30,1)
                || !FMath::IsNearlyEqual(SequencePlayer->GetDuration().AsSeconds(), 20., 1.e-4))
                return Reject(TEXT("E1 staging requires the 600-frame 30fps arrival layout."));
            for (const auto* Track : Binding->GetTracks())
            {
                if (Track->IsA<UMovieScene3DTransformTrack>())
                    return Reject(TEXT("E1 pawn transform must be owned exclusively by native capsule staging."));
                for (const auto* Section : Track->GetAllSections())
                    if (const auto* Anim = Cast<UMovieSceneSkeletalAnimationSection>(Section))
                    {
                        const double Start = Movie->GetTickResolution().AsSeconds(Anim->GetInclusiveStartFrame()) * 30.;
                        const double End = Movie->GetTickResolution().AsSeconds(Anim->GetExclusiveEndFrame()) * 30.;
                        bStep |= Anim->Params.Animation == StepTurnClip && FMath::IsNearlyEqual(Start,165.) && FMath::IsNearlyEqual(End,208.);
                        bHeld |= Anim->Params.Animation == HeldGazeClip && FMath::IsNearlyEqual(Start,208.) && FMath::IsNearlyEqual(End,599.);
                    }
            }
            if (!bStep || !bHeld) return Reject(TEXT("E1 endpoint clips do not match the authored turn/held boundary."));
        }
        for (const UMovieSceneTrack* Track : Movie->GetTracks())
            if (IsValid(Track) && Track->IsA<UMovieSceneSubTrack>())
                return Reject(TEXT("Nested ending sequences require a separately reviewed binding contract."));
    }
    Failure = FText::GetEmpty();
    return true;
}

bool UCatrunEndingSequenceComponent::ArmForFinalGate(ACharacter* LocalPlayer, FText& Failure)
{
    Failure = FText::GetEmpty();
    if (bArmed || bStarted || !Validate(Failure)) { LastArmFailure=Failure; return false; }
    auto* PC = IsValid(LocalPlayer) ? Cast<APlayerController>(LocalPlayer->GetController()) : nullptr;
    if (!PC || !PC->IsLocalController() || !PC->GetLocalPlayer() || PC->GetPawn() != LocalPlayer
        || LocalPlayer->GetWorld() != GetWorld() || Objectives->bFinalGateOpen)
    { Failure = FText::FromString(TEXT("Arm before the final gate opens with the possessed local player.")); LastArmFailure=Failure; return false; }
    Player = LocalPlayer; BoundObjectives = Objectives; BoundFlow = Flow;
    if (!BindActualPlayer(Failure)) { LastArmFailure=Failure; Disarm(); return false; }
    Objectives->OnFinalGateOpening.AddUniqueDynamic(this, &ThisClass::GateOpening);
    Flow->OnPhaseChanged.AddUniqueDynamic(this, &ThisClass::PhaseChanged);
    bArmed = true;
    LastArmFailure=FText::GetEmpty();
    return true;
}

bool UCatrunEndingSequenceComponent::BindActualPlayer(FText& Failure)
{
    for (auto* Actor : {Arrival.Get(), LeaveOutcome.Get(), StayOutcome.Get()})
    {
        // A private runtime copy preserves unrelated authored overrides and permits exact restoration.
        auto* Previous = Actor->BindingOverrides.Get();
        auto* Owned = Previous ? DuplicateObject<UMovieSceneBindingOverrides>(Previous, Actor)
            : NewObject<UMovieSceneBindingOverrides>(Actor);
        BoundSequenceActors.Add(Actor); PreviousOverrides.Add(Previous); OwnedOverrides.Add(Owned);
        Actor->BindingOverrides = Owned;
        Actor->SetBindingByTag(TEXT("CatrunEndingPlayer"), {Player.Get()}, false);
        auto* SequencePlayer = Actor->GetSequencePlayer();
        const auto& Id = Actor->FindNamedBindings(TEXT("CatrunEndingPlayer"))[0];
        const auto Objects = SequencePlayer->GetBoundObjects(Id);
        if (Objects.Num() != 1 || Objects[0] != Player.Get())
        { Failure = FText::FromString(TEXT("Ending player tag did not resolve exclusively to the possessed pawn.")); return false; }
        const auto* Movie = Actor->GetSequence()->GetMovieScene();
        for (const auto& Binding : Movie->GetBindings())
            if (SequencePlayer->GetBoundObjects(FMovieSceneObjectBindingID(UE::MovieScene::FRelativeObjectBindingID(Binding.GetObjectGuid()))).IsEmpty())
            { Failure = FText::FromString(TEXT("A real ending possessable is unresolved.")); return false; }
        for (const auto* Section : Movie->GetCameraCutTrack()->GetAllSections())
        {
            const auto* Cut = Cast<UMovieSceneCameraCutSection>(Section);
            const auto Cameras = Cut ? SequencePlayer->GetBoundObjects(Cut->GetCameraBindingID()) : TArray<UObject*>();
            if (Cameras.Num() != 1 || !PresentationCameras.Contains(Cast<AActor>(Cameras[0])))
            { Failure = FText::FromString(TEXT("Camera cut must resolve to one registered level camera.")); return false; }
        }
    }
    return true;
}

bool UCatrunEndingSequenceComponent::MakeArrivalOrigin(const FTransform& Reference, const FTransform& Actual, FTransform& Origin)
{
    for (const FTransform* T : {&Reference, &Actual})
    {
        const FRotator R = T->Rotator();
        if (T->ContainsNaN() || !T->GetRotation().IsNormalized()
            || !T->GetScale3D().Equals(FVector::OneVector, 1.e-4)
            || FMath::Abs(R.Pitch) > .05 || FMath::Abs(R.Roll) > .05) return false;
    }
    Origin = Reference.Inverse() * Actual;
    Origin.NormalizeRotation();
    return !Origin.ContainsNaN();
}

bool UCatrunEndingSequenceComponent::PrepareArrivalScene(FText& Failure)
{
    if (!bUseEntryRelativeArrival) return true;
    FTransform Origin;
    if (!Player.IsValid() || !MakeArrivalOrigin(ArrivalReferenceEntry, Player->GetActorTransform(), Origin)
        || !IsValid(Arrival) || !IsValid(FirstCamera) || !FirstCamera->GetRootComponent()
        || !IsValid(LeaveBox) || !IsValid(StayBox) || !OwnedSceneInstanceData.IsEmpty())
    { Failure = FText::FromString(TEXT("Invalid actual-entry arrival scene basis or existing instance-data owner.")); return false; }
    for (const FTransform* T : {&ArrivalReferenceFirstCamera, &ArrivalReferenceLeaveBox, &ArrivalReferenceStayBox})
        if (T->ContainsNaN() || !T->GetRotation().IsNormalized() || T->GetScale3D().GetMin() <= 0.)
        { Failure = FText::FromString(TEXT("Invalid arrival camera or choice-volume reference transform.")); return false; }
    // Validate every owner before touching any instance data. A/B use the same
    // world basis as E1 so Maou and camera tracks cannot jump back to review space.
    for (auto* Actor : {Arrival.Get(), LeaveOutcome.Get(), StayOutcome.Get()})
        if (!IsValid(Actor) || (Actor->DefaultInstanceData && !Actor->DefaultInstanceData->IsA<UDefaultLevelSequenceInstanceData>()))
        { Failure = FText::FromString(TEXT("Ending scene has an incompatible instance-data owner.")); return false; }
    SharedSceneOrigin = Origin;
    for (auto* Actor : {Arrival.Get(), LeaveOutcome.Get(), StayOutcome.Get()})
    {
        OriginSequenceActors.Add(Actor);
        PreviousSceneInstanceData.Add(Actor->DefaultInstanceData);
        PreviousOverrideInstanceData.Add(Actor->bOverrideInstanceData);
        auto* Owned = NewObject<UDefaultLevelSequenceInstanceData>(this);
        Owned->TransformOrigin = Origin;
        Owned->TransformOriginActor = nullptr;
        OwnedSceneInstanceData.Add(Owned);
        Actor->DefaultInstanceData = Owned;
        Actor->bOverrideInstanceData = true;
    }
    const auto Place = [this,&Origin](USceneComponent* Component, const FTransform& Reference)
    {
        FPlacedSceneComponent Owned;
        Owned.Component = Component; Owned.Before = Component->GetComponentTransform(); Owned.Applied = Reference * Origin;
        EntrySceneComponents.Add(Owned);
        Component->SetWorldTransform(Owned.Applied);
    };
    // Flow takes the first camera before Sequencer's first evaluation. Position
    // it now to avoid one frame of the saved review-camera location.
    Place(FirstCamera->GetRootComponent(), ArrivalReferenceFirstCamera);
    Place(LeaveBox, ArrivalReferenceLeaveBox);
    Place(StayBox, ArrivalReferenceStayBox);
    return true;
}

void UCatrunEndingSequenceComponent::RestoreArrivalScene()
{
    for (int32 Index = OriginSequenceActors.Num() - 1; Index >= 0; --Index)
        if (auto* Actor = OriginSequenceActors[Index].Get(); Actor && Actor->DefaultInstanceData == OwnedSceneInstanceData[Index])
        {
            Actor->DefaultInstanceData = PreviousSceneInstanceData[Index];
            Actor->bOverrideInstanceData = PreviousOverrideInstanceData[Index];
        }
    // Called after Sequencer restores its own preanimated transforms. Do not
    // overwrite a component that a new external owner has subsequently moved.
    for (const auto& Owned : EntrySceneComponents)
        if (auto* Component = Owned.Component.Get(); Component && Component->GetComponentTransform().Equals(Owned.Applied, .01))
            Component->SetWorldTransform(Owned.Before);
    EntrySceneComponents.Reset(); OriginSequenceActors.Reset();
    OwnedSceneInstanceData.Reset(); PreviousSceneInstanceData.Reset(); PreviousOverrideInstanceData.Reset();
    SharedSceneOrigin = FTransform::Identity;
    OutcomeTransformSection = nullptr;
}

bool UCatrunEndingSequenceComponent::PrepareOutcomePlayer(ALevelSequenceActor* Actor, FText& Failure)
{
    OutcomeTransformSection = nullptr;
    if (!bAdaptOutcomePlayer) return true;
    if (!Player.IsValid() || !Player->GetRootComponent() || Player->GetRootComponent()->GetAttachParent())
    { Failure = FText::FromString(TEXT("Outcome adaptation requires an unattached actual player capsule.")); return false; }
    OutcomeEntry = Player->GetActorTransform();
    bStayOutcome = Actor == StayOutcome;
    OutcomeTargetEntry = bStayOutcome ? StayReferenceEntry * SharedSceneOrigin : OutcomeEntry;
    if (OutcomeEntry.ContainsNaN() || OutcomeTargetEntry.ContainsNaN()
        || !OutcomeTargetEntry.GetRotation().IsNormalized())
    { Failure = FText::FromString(TEXT("Invalid outcome reference entry.")); return false; }
    const auto& Ids = Actor->FindNamedBindings(TEXT("CatrunEndingPlayer"));
    const auto* Movie = Actor->GetSequence()->GetMovieScene();
    const auto* Binding = Ids.Num() == 1 ? Movie->FindBinding(Ids[0].GetGuid()) : nullptr;
    if (Binding)
        for (const auto* Track : Binding->GetTracks())
            if (Track->IsA<UMovieScene3DTransformTrack>())
                for (auto* Section : Track->GetAllSections())
                {
                    auto* Transform = Cast<UMovieScene3DTransformSection>(Section);
                    if (!Transform || OutcomeTransformSection || !(Transform->GetBlendType() == EMovieSceneBlendType::Relative)
                        || Transform->GetTrueRange() != Movie->GetPlaybackRange())
                    { Failure = FText::FromString(TEXT("Outcome adaptation needs one full-length relative pawn transform section.")); return false; }
                    OutcomeTransformSection = Transform;
                }
    if (!OutcomeTransformSection)
    { Failure = FText::FromString(TEXT("Outcome relative player transform is missing.")); return false; }
    const auto Channels = OutcomeTransformSection->GetChannelProxy().GetChannels<FMovieSceneDoubleChannel>();
    if (Channels.Num() != 9)
    { Failure = FText::FromString(TEXT("Unexpected outcome transform channels.")); return false; }
    for (int32 Index = 0; Index < 9; ++Index)
    {
        double Value = 0.;
        if (!Channels[Index]->Evaluate(Movie->GetPlaybackRange().GetLowerBoundValue(), Value) || !FMath::IsNearlyZero(Value, .001))
        { Failure = FText::FromString(TEXT("Outcome must start with zero relative transform; no entry teleport is allowed.")); return false; }
    }
    return true;
}

bool UCatrunEndingSequenceComponent::UpdateOutcomePlayer(const UMovieSceneSequencePlayer& Sequence, FFrameTime Current, FText& Failure)
{
    if (!OutcomeTransformSection || !Player.IsValid()) return false;
    // Sample the authored channels, never our last corrected actor transform.
    // This is idempotent even if Sequencer reevaluates the same timestamp or uses
    // a cached preanimated baseline that predates the correction.
    const auto Channels = OutcomeTransformSection->GetChannelProxy().GetChannels<FMovieSceneDoubleChannel>();
    double Values[9] = {};
    const FFrameTime Time = FFrameRate::TransformTime(Current, Sequence.GetFrameRate(), OutcomeTransformSection->GetTypedOuter<UMovieScene>()->GetTickResolution());
    for (int32 Index = 0; Index < 9; ++Index)
        if (!Channels[Index]->Evaluate(Time, Values[Index]) || !FMath::IsFinite(Values[Index]) || (Index >= 6 && !FMath::IsNearlyZero(Values[Index], .001)))
        { Failure = FText::FromString(TEXT("Invalid outcome channel evaluation or unsupported relative scale.")); return false; }
    const double Frame = FFrameRate::TransformTime(Current, Sequence.GetFrameRate(), FFrameRate(30,1)).AsDecimal();
    const double T = FMath::Clamp(Frame / 30., 0., 1.);
    const double Blend = T * T * (3. - 2. * T);
    const FVector Delta = SharedSceneOrigin.TransformVectorNoScale(FVector(Values[0], Values[1], Values[2]));
    FVector Position = OutcomeEntry.GetLocation() + Delta;
    FRotator Base = OutcomeEntry.Rotator();
    if (bStayOutcome)
    {
        const FVector Offset = OutcomeTargetEntry.GetLocation() - OutcomeEntry.GetLocation();
        Position.X += Offset.X * Blend;
        Position.Y += Offset.Y * Blend;
        Base.Yaw += FMath::FindDeltaAngleDegrees(Base.Yaw, OutcomeTargetEntry.Rotator().Yaw) * Blend;
    }
    else
    {
        const double DoorYaw = SharedSceneOrigin.TransformVectorNoScale(FVector(0.,-1.,0.)).Rotation().Yaw;
        Base.Yaw += FMath::FindDeltaAngleDegrees(Base.Yaw, DoorYaw) * Blend;
    }
    // Keep actual ground height; only the authored lift contributes vertical motion.
    Position.Z = OutcomeEntry.GetLocation().Z + Values[2];
    FRotator Rotation(Base.Pitch + Values[4], Base.Yaw + Values[5], Base.Roll + Values[3]);
    Rotation.Normalize();
    Player->SetActorLocationAndRotation(Position, Rotation, false, nullptr, ETeleportType::None);
    return true;
}

void UCatrunEndingSequenceComponent::GateOpening()
{
    if (!bArmed || bStarted || bCleaning || BoundObjectives.Get() != Objectives || BoundFlow.Get() != Flow) return;
    FText Failure;
    if (!Validate(Failure) || !Player.IsValid()) { Fail(Failure); return; }
    bStarted = true;
    PlayerMesh = Player->GetMesh();
    if (!PlayerMesh.IsValid() || !PlayerMesh->GetAnimInstance() || IsSequencerDriven(PlayerMesh->GetAnimInstance())
        || PlayerMesh->GetAnimationMode() != EAnimationMode::AnimationBlueprint)
    { Fail(FText::FromString(TEXT("Ending requires the actual gameplay animation instance before E1."))); return; }
    SavedPlayerAnimInstance = PlayerMesh->GetAnimInstance();
    SavedAnimationMode = PlayerMesh->GetAnimationMode();
    if (StepTurnClip && HeldGazeClip)
    {
        if (!PlayerMesh->GetSkeletalMeshAsset() || !StepTurnClip->GetSkeleton()
            || StepTurnClip->GetSkeleton() != PlayerMesh->GetSkeletalMeshAsset()->GetSkeleton()
            || HeldGazeClip->GetSkeleton() != StepTurnClip->GetSkeleton())
        { Fail(FText::FromString(TEXT("E1 endpoint clips use a different player skeleton."))); return; }
        const FTransform StepRoot = StepTurnClip->ExtractRootTrackTransform(FAnimExtractContext(StepTurnClip->GetPlayLength()), nullptr);
        const FTransform HeldRoot = HeldGazeClip->ExtractRootTrackTransform(FAnimExtractContext(0.), nullptr);
        if (!EntryMotion.Begin(Player.Get(), EntryWalkCm, StepRoot, HeldRoot, Failure)) { Fail(Failure); return; }
    }
    if (!PrepareArrivalScene(Failure)) { Fail(Failure); return; }
    auto* Reveal = Objectives->FinalReveal.Get();
    const bool HasReveal = IsValid(Reveal) && Reveal->PuzzleId == ACatrunStage3Objectives::FinalRevealId()
        && Reveal->Phase == ECatrunPuzzleRevealPhase::Opening;
    const bool Accepted = HasReveal
        ? Flow->BeginEndingFromReveal(Player.Get(), FirstCamera, Choice, Reveal, Reveal->SessionId, Failure)
        : Flow->BeginEnding(Player.Get(), FirstCamera, Choice, Failure);
    if (!Accepted) { Fail(Failure); return; }
    PlaybackId = Flow->GetPlaybackId();
    for (AActor* Camera : PresentationCameras)
        if (!Flow->RememberPresentationCamera(Camera)) { Fail(FText::FromString(TEXT("Camera registration changed during handoff."))); return; }
    SetComponentTickEnabled(true);
}

void UCatrunEndingSequenceComponent::PhaseChanged(ECatrunCinematicPhase Phase, int32 Id, ECatrunEnding Ending)
{
    if (bCleaning || !bStarted) return;
    if (Phase == ECatrunCinematicPhase::Idle) { Disarm(); return; }
    // Flow broadcasts inside its transition guard. Consume only on a subsequent tick.
    if (PlaybackId && Id != PlaybackId) return;
    PendingPhase = Phase; PendingEnding = Ending; bPhasePending = true;
    SetComponentTickEnabled(true);
}

bool UCatrunEndingSequenceComponent::StartSequence(ALevelSequenceActor* Actor, ECatrunCinematicPhase Phase)
{
    if (!IsValid(Actor) || !Actor->GetSequencePlayer()) return false;
    const int32 BoundIndex = BoundSequenceActors.IndexOfByKey(Actor);
    if (BoundIndex == INDEX_NONE || Actor->BindingOverrides != OwnedOverrides[BoundIndex]) return false;
    auto* Next = Actor->GetSequencePlayer();
    if (Next->IsPlaying() || Next->IsPaused() || PlayedPlayers.Contains(Next)) return false;
    if (Phase == ECatrunCinematicPhase::Outcome && !PrepareOutcomePlayer(Actor, MotionFailure)) return false;
    ActivePlayer = Next; PlayingPhase = Phase; bFinished = bStopped = false;
    PlayedPlayers.Add(Next);
    PreviousCompletionOverrides.Add(static_cast<uint8>(Next->GetCompletionModeOverride()));
    // Natural completion pauses, leaving preanimated state available for reverse-order abort.
    // Stop/teardown must restore rather than discard it. Asset section settings remain unchanged.
    Next->SetCompletionModeOverride(EMovieSceneCompletionModeOverride::ForceRestoreState);
    Next->OnFinished.AddUniqueDynamic(this, &ThisClass::SequenceFinished);
    Next->OnStop.AddUniqueDynamic(this, &ThisClass::SequenceStopped);
    if ((Phase == ECatrunCinematicPhase::Arrival && StepTurnClip && HeldGazeClip)
        || (Phase == ECatrunCinematicPhase::Outcome && bAdaptOutcomePlayer))
        Next->OnSequenceUpdated().AddUObject(this, &ThisClass::SequenceUpdated);
    Next->Play();
    return IsValid(Next) && (Next->IsPlaying() || bFinished);
}

void UCatrunEndingSequenceComponent::SequenceFinished() { if (ActivePlayer && !bCleaning) bFinished = true; }
void UCatrunEndingSequenceComponent::SequenceStopped() { if (ActivePlayer && !bCleaning) bStopped = true; }

void UCatrunEndingSequenceComponent::SequenceUpdated(const UMovieSceneSequencePlayer& Sequence, FFrameTime Current, FFrameTime)
{
    if (bCleaning || &Sequence != ActivePlayer || !BoundFlow.IsValid()
        || BoundFlow->GetPhase() != PlayingPhase || !MotionFailure.IsEmpty()) return;
    if (PlayingPhase == ECatrunCinematicPhase::Outcome && bAdaptOutcomePlayer)
    {
        if (!UpdateOutcomePlayer(Sequence, Current, MotionFailure) && MotionFailure.IsEmpty())
            MotionFailure = FText::FromString(TEXT("Outcome player adaptation lost its sequence or pawn."));
        return;
    }
    if (PlayingPhase != ECatrunCinematicPhase::Arrival) return;
    // PostEvaluation runs before the world is rendered. Apply the capsule delta
    // alongside the first HeldGaze evaluation, never one animation frame later.
    EntryMotion.Advance(FFrameRate::TransformTime(Current, Sequence.GetFrameRate(), FFrameRate(30,1)).AsDecimal(), MotionFailure);
}

void UCatrunEndingSequenceComponent::TickComponent(float Dt, ELevelTick Type, FActorComponentTickFunction* Tick)
{
    Super::TickComponent(Dt, Type, Tick);
    if (!bStarted || bCleaning) return;
    if (!MotionFailure.IsEmpty()) { const FText Failure = MotionFailure; Fail(Failure); return; }
    if (!BoundFlow.IsValid() || BoundFlow.Get() != Flow || !Player.IsValid()
        || Flow->GetPlaybackId() != PlaybackId || Flow->GetPhase() == ECatrunCinematicPhase::Idle)
    { Disarm(); return; }
    if (Flow->GetPhase() == ECatrunCinematicPhase::Complete)
    {
        if (ActivePlayer)
        {
            ActivePlayer->OnFinished.RemoveDynamic(this, &ThisClass::SequenceFinished);
            ActivePlayer->OnStop.RemoveDynamic(this, &ThisClass::SequenceStopped);
            ActivePlayer->Pause(); ActivePlayer = nullptr;
        }
        bFinished = bStopped = bPhasePending = false;
        return;
    }
    if (bStopped) { Fail(FText::FromString(TEXT("Ending sequence was stopped before its natural completion."))); return; }
    if (ActivePlayer && !bFinished && !ActivePlayer->IsPlaying())
    { Fail(FText::FromString(TEXT("Ending sequence was interrupted without a natural completion."))); return; }
    if (bFinished)
    {
        bFinished = false;
        if (!ActivePlayer || !ActivePlayer->IsPaused()) { Fail(FText::FromString(TEXT("Ending sequence did not retain its final evaluated state."))); return; }
        ActivePlayer->OnFinished.RemoveDynamic(this, &ThisClass::SequenceFinished);
        ActivePlayer->OnStop.RemoveDynamic(this, &ThisClass::SequenceStopped);
        ActivePlayer->OnSequenceUpdated().RemoveAll(this);
        ActivePlayer = nullptr;
        const auto Completed = PlayingPhase; PlayingPhase = ECatrunCinematicPhase::Idle;
        if (Completed == ECatrunCinematicPhase::Arrival && StepTurnClip && !EntryMotion.HasConsumedEndpoint())
        { Fail(FText::FromString(TEXT("E1 ended without consuming the turn endpoint."))); return; }
        if (Completed == ECatrunCinematicPhase::Arrival && (!PlayerMesh.IsValid()
            || PlayerMesh->GetAnimationMode() != SavedAnimationMode || !SavedPlayerAnimInstance
            || PlayerMesh->GetAnimInstance() != SavedPlayerAnimInstance || IsSequencerDriven(PlayerMesh->GetAnimInstance())))
        { Fail(FText::FromString(TEXT("E1 must release the player's animation section before E2; locomotion is still sequence-owned."))); return; }
        FText Failure;
        const bool Accepted = Completed == ECatrunCinematicPhase::Arrival
            ? Flow->BeginPlayerChoice(PlaybackId, QuarterView, LeaveBox, StayBox, Failure)
            : Completed == ECatrunCinematicPhase::Outcome && Flow->OutcomePlaybackFinished(PlaybackId);
        if (!Accepted) { Fail(Failure.IsEmpty() ? FText::FromString(TEXT("Ending completion no longer matches the active phase.")) : Failure); return; }
        if (Completed == ECatrunCinematicPhase::Arrival) StartWaitingBreath();
    }
    if (!bPhasePending) return;
    bPhasePending = false;
    const auto Phase = PendingPhase; const auto Ending = PendingEnding;
    if (Phase != Flow->GetPhase()) return;
    if (Phase == ECatrunCinematicPhase::Arrival || Phase == ECatrunCinematicPhase::Outcome)
    {
        auto* Actor = Phase == ECatrunCinematicPhase::Arrival ? Arrival.Get()
            : Ending == ECatrunEnding::Leave ? LeaveOutcome.Get() : StayOutcome.Get();
        if (!StartSequence(Actor, Phase))
        {
            const FText Failure = MotionFailure.IsEmpty()
                ? FText::FromString(TEXT("Configured ending sequence could not start.")) : MotionFailure;
            Fail(Failure);
        }
    }
    else if (Phase == ECatrunCinematicPhase::Epilogue)
    {
        if (!OnEpilogueRequested.IsBound()) { Fail(FText::FromString(TEXT("Epilogue consumer was removed."))); return; }
        OnEpilogueRequested.Broadcast(PlaybackId, Ending);
    }
}

// The paused E1 no longer evaluates, so the mesh is free to loop the breathing clip. The outcome sequence's own
// animation track rebinds the mesh when it starts; nothing has to be undone here.
void UCatrunEndingSequenceComponent::StartWaitingBreath()
{
    if (!IsValid(WaitingBreathActor) || !IsValid(WaitingBreathClip)) return;
    auto* Mesh = WaitingBreathActor->FindComponentByClass<USkeletalMeshComponent>();
    if (!Mesh || !Mesh->GetSkeletalMeshAsset()
        || WaitingBreathClip->GetSkeleton() != Mesh->GetSkeletalMeshAsset()->GetSkeleton()) return;
    Mesh->PlayAnimation(WaitingBreathClip, true);
}

void UCatrunEndingSequenceComponent::RetirePlayers()
{
    ActivePlayer = nullptr;
    for (int32 Index = PlayedPlayers.Num() - 1; Index >= 0; --Index)
    {
        auto* SequencePlayer = PlayedPlayers[Index].Get();
        if (!IsValid(SequencePlayer)) continue;
        SequencePlayer->OnFinished.RemoveDynamic(this, &ThisClass::SequenceFinished);
        SequencePlayer->OnStop.RemoveDynamic(this, &ThisClass::SequenceStopped);
        SequencePlayer->OnSequenceUpdated().RemoveAll(this);
        // During travel each sequence actor owns Stop/TearDown; never access its
        // retired evaluation state from a later director/component EndPlay.
        if (HasLiveSequenceEvaluation(SequencePlayer))
        {
            SequencePlayer->Stop();
            // Stop dispatches callbacks which can synchronously destroy the
            // actor or begin world travel. Recheck before restoring preanimation.
            if (HasLiveSequenceEvaluation(SequencePlayer)) SequencePlayer->RestoreState();
        }
        if (!IsValid(SequencePlayer)) continue;
        if (SequencePlayer->GetCompletionModeOverride() == EMovieSceneCompletionModeOverride::ForceRestoreState)
            SequencePlayer->SetCompletionModeOverride(static_cast<EMovieSceneCompletionModeOverride>(PreviousCompletionOverrides[Index]));
    }
    PlayedPlayers.Reset();
    PreviousCompletionOverrides.Reset();
}

void UCatrunEndingSequenceComponent::Disarm()
{
    if (bCleaning) return;
    TGuardValue<bool> Cleaning(bCleaning, true);
    if (BoundObjectives.IsValid()) BoundObjectives->OnFinalGateOpening.RemoveDynamic(this, &ThisClass::GateOpening);
    if (BoundFlow.IsValid()) BoundFlow->OnPhaseChanged.RemoveDynamic(this, &ThisClass::PhaseChanged);
    auto* PC = Player.IsValid() ? Cast<APlayerController>(Player->GetController()) : nullptr;
    const TWeakObjectPtr<AActor> ViewBeforeRestore = PC ? PC->GetViewTarget() : nullptr;
    RetirePlayers();
    RestoreArrivalScene();
    // Sequence restoration may restore its entry camera. Preserve the flow's already
    // restored gameplay view or a newer foreign view before asking flow to release.
    if (IsValid(PC) && ViewBeforeRestore.IsValid() && !ViewBeforeRestore->IsActorBeingDestroyed())
        PC->SetViewTarget(ViewBeforeRestore.Get());
    if (bStarted && BoundFlow.IsValid()) BoundFlow->AbortEnding();
    for (int32 Index = 0; Index < BoundSequenceActors.Num(); ++Index)
        if (IsValid(BoundSequenceActors[Index]) && BoundSequenceActors[Index]->BindingOverrides == OwnedOverrides[Index])
        {
            BoundSequenceActors[Index]->BindingOverrides = PreviousOverrides[Index];
            if (auto* SequencePlayer = BoundSequenceActors[Index]->GetSequencePlayer(); HasLiveSequenceEvaluation(SequencePlayer))
                for (const auto& Binding : BoundSequenceActors[Index]->FindNamedBindings(TEXT("CatrunEndingPlayer")))
                    SequencePlayer->RequestInvalidateBinding(Binding);
        }
    BoundSequenceActors.Reset(); PreviousOverrides.Reset(); OwnedOverrides.Reset();
    SavedPlayerAnimInstance = nullptr; PlayerMesh.Reset();
    EntryMotion.Reset(); MotionFailure = FText::GetEmpty();
    BoundFlow.Reset(); BoundObjectives.Reset(); Player.Reset();
    bArmed = bStarted = bFinished = bStopped = bPhasePending = false;
    PlaybackId = 0; PlayingPhase = PendingPhase = ECatrunCinematicPhase::Idle;
    SetComponentTickEnabled(false);
}

void UCatrunEndingSequenceComponent::Fail(const FText& Reason)
{
    Disarm();
    if (!bEnding) OnFailure.Broadcast(Reason);
}
void UCatrunEndingSequenceComponent::EndPlay(const EEndPlayReason::Type Reason)
{ bEnding = true; Disarm(); Super::EndPlay(Reason); }
void UCatrunEndingSequenceComponent::OnUnregister() { Disarm(); Super::OnUnregister(); }
