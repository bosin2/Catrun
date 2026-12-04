#include "UI/CatrunOpeningPlayerWidget.h"
#include "UI/CatrunWatercolorTransitionWidget.h"
#include "LevelFlow/CatrunLevelFlow.h"
#include "Components/Image.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Materials/Material.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "MediaPlayer.h"
#include "MediaSource.h"
#include "MediaSoundComponent.h"
#include "MediaTexture.h"
#if WITH_EDITOR
#include "Slate/WidgetRenderer.h"
#include "Engine/TextureRenderTarget2D.h"
#include "RenderingThread.h"
#endif

bool UCatrunOpeningPlayerWidget::StartOpening(UUserWidget* MainMenu, bool bReplay, FText& Failure)
{
    Failure = FText::GetEmpty();
    auto Reject = [&Failure](const TCHAR* Reason) { Failure = FText::FromString(Reason); return false; };
    if (Phase != ECatrunOpeningPhase::Idle || bStarting || bFinishing || bTearingDown)
        return Reject(TEXT("Opening player is not idle."));
    TGuardValue<bool> Starting(bStarting, true);
    auto* PC = GetOwningPlayer();
    auto* Flow = UCatrunLevelFlowSubsystem::Get(this);
    auto* Session = UCatrunLevelFlowLibrary::GetFlowSession(this);
    if (!GetWorld() || GetWorld()->bIsTearingDown || !PC || !PC->IsLocalController() || !PC->GetLocalPlayer()
        || !Flow || !Flow->IsMainMenuWorld() || Flow->IsTransitioning() || !Session)
        return Reject(TEXT("Opening playback requires the live MainMenu world and a local player."));
    if (!IsValid(MainMenu) || MainMenu == this || MainMenu->GetWorld() != GetWorld()
        || MainMenu->GetOwningPlayer() != PC || !MainMenu->IsInViewport() || !IsInViewport()
        || !MainMenu->IsVisible() || !MainMenu->GetIsEnabled())
        return Reject(TEXT("Opening and enabled menu must already be on the same player's viewport."));
    bWasSeen = Session->CanSkipOpening();
    if (!bReplay && bWasSeen) return false;
    UTexture* MaterialTexture = nullptr;
    if (!OpeningSource || !OpeningSource->Validate() || !MenuMatchedImage || !MovieImage || !MenuReveal
        || !MovieMaterial || !MovieMaterial->GetMaterial() || MovieMaterial->GetMaterial()->MaterialDomain != MD_UI
        || !MovieMaterial->GetTextureParameterValue(FMaterialParameterInfo(TEXT("MediaTexture")), MaterialTexture)
        || !WipeMaterial || !FMath::IsFinite(RevealSeconds) || RevealSeconds < 0.f
        || !FMath::IsFinite(MenuFadeSeconds) || MenuFadeSeconds < 0.f)
        return Reject(TEXT("Opening media, MediaTexture UI material, matched I6 image and widget slots must be authored first."));
    if (MenuReveal->IsPlaying() || !MenuReveal->SetWipeMaterial(WipeMaterial))
        return Reject(TEXT("Menu wipe material is unavailable or its widget is already in use."));
    // Prewarm resources. BeginReveal also waits for a real Slate covering paint
    // before releasing the decoded frame behind it and starting the wipe clock.
    if (!MenuReveal->PreparePicture(MenuMatchedImage))
        return Reject(TEXT("Menu wipe image could not be prepared."));

    Menu = MainMenu; SavedMenuOpacity = MainMenu->GetRenderOpacity(); bSavedMenuEnabled = MainMenu->GetIsEnabled();
    bCompletedPlayback = bSeenSaveAccepted = false;
    Elapsed = StalledSeconds = 0.f; LastMediaSeconds = -1.f;
    Player = NewObject<UMediaPlayer>(this); Player->PlayOnOpen = false; Player->SetLooping(false);
    Texture = NewObject<UMediaTexture>(this);
    // PostInitProperties selects this automatically only in editor builds. Keep
    // packaged playback on the same Texture2D/Color sampler contract explicitly.
    Texture->NewStyleOutput = true;
    Texture->AutoClear = false; // retain the final decoded sample through the presentation handoff
    Texture->SetMediaPlayer(Player); Texture->UpdateResource();
    MovieMID = UMaterialInstanceDynamic::Create(MovieMaterial, this);
    MovieMID->SetTextureParameterValue(TEXT("MediaTexture"), Texture);
    MovieImage->SetBrushFromMaterial(MovieMID);
    MovieImage->SetVisibility(ESlateVisibility::HitTestInvisible);
    MenuReveal->SetVisibility(ESlateVisibility::Collapsed);
    Sound = NewObject<UMediaSoundComponent>(PC);
    Sound->bIsUISound = true; Sound->SetMediaPlayer(Player); Sound->RegisterComponent(); Sound->Activate(true);
    Player->OnMediaOpened.AddUniqueDynamic(this, &ThisClass::MediaOpened);
    Player->OnMediaOpenFailed.AddUniqueDynamic(this, &ThisClass::MediaOpenFailed);
    Player->OnEndReached.AddUniqueDynamic(this, &ThisClass::MediaEnded);
    Player->OnMediaClosed.AddUniqueDynamic(this, &ThisClass::MediaClosed);
    RevealDelegate = MenuReveal->OnTransitionFinishedNative.AddUObject(this, &ThisClass::RevealFinished);
    Phase = ECatrunOpeningPhase::OpeningMedia; PhaseStartFrame = GFrameCounter;
    MainMenu->SetIsEnabled(false); MainMenu->SetRenderOpacity(0.f);
    SetVisibility(ESlateVisibility::Visible);
    Ticker = FTSTicker::GetCoreTicker().AddTicker(FTickerDelegate::CreateUObject(this, &ThisClass::Step));
    const bool Accepted = Player->OpenSource(OpeningSource);
    // OpenSource may dispatch success/failure synchronously, including destruction by a listener.
    if (!Accepted && Phase != ECatrunOpeningPhase::Idle)
        Finish(FText::FromString(TEXT("Opening media could not be opened.")), true);
    if (Phase == ECatrunOpeningPhase::Idle)
        return Reject(TEXT("Opening media failed; the existing menu was restored."));
    return true;
}

void UCatrunOpeningPlayerWidget::MediaOpened(FString)
{
    if (Phase != ECatrunOpeningPhase::OpeningMedia || bTearingDown || !Player) return;
    Phase = ECatrunOpeningPhase::Playing; Elapsed = 0.f; PhaseStartFrame = GFrameCounter;
    if (!Player->Play()) Finish(FText::FromString(TEXT("Opening media could not start playback.")), true);
}
void UCatrunOpeningPlayerWidget::MediaOpenFailed(FString)
{
    if (Phase == ECatrunOpeningPhase::OpeningMedia || Phase == ECatrunOpeningPhase::Playing)
        Finish(FText::FromString(TEXT("Opening media failed to load.")), true);
}
void UCatrunOpeningPlayerWidget::MediaClosed()
{
    if (Phase == ECatrunOpeningPhase::OpeningMedia || Phase == ECatrunOpeningPhase::Playing)
        Finish(FText::FromString(TEXT("Opening media closed before completion.")), true);
}
void UCatrunOpeningPlayerWidget::MediaEnded()
{
    if (Phase != ECatrunOpeningPhase::Playing || !Player || bTearingDown) return;
    bCompletedPlayback = true;
    // Only the media's natural end requests seen persistence. Skip, failure and destruction do not.
    if (auto* Session = UCatrunLevelFlowLibrary::GetFlowSession(this)) bSeenSaveAccepted = Session->MarkOpeningSeen();
    BeginReveal();
}
bool UCatrunOpeningPlayerWidget::SkipOpening()
{
    if (!CanSkipOpening() || bTearingDown || bFinishing) return false;
    BeginReveal();
    return true;
}
void UCatrunOpeningPlayerWidget::BeginReveal()
{
    if (Phase != ECatrunOpeningPhase::Playing) return;
    Phase = ECatrunOpeningPhase::Revealing; Elapsed = 0.f; PhaseStartFrame = GFrameCounter;
    // Hold the actual decoded frame behind the covering image until Slate paints
    // that image. Pausing/detaching audio must not clear the media texture.
    if (Player) Player->Pause();
    if (Sound) { Sound->SetMediaPlayer(nullptr); Sound->DestroyComponent(); Sound = nullptr; }
    if (!MenuReveal->PreparePicture(MenuMatchedImage))
    { Finish(MenuReveal->GetLastError(), true); return; }
    bWaitingForRevealPaint = true;
    MenuReveal->SetVisibility(ESlateVisibility::HitTestInvisible);
}
void UCatrunOpeningPlayerWidget::RevealFinished(bool bReveal)
{
    if (!bReveal || Phase != ECatrunOpeningPhase::Revealing || bTearingDown) return;
    MenuReveal->SetVisibility(ESlateVisibility::Collapsed);
    Phase = ECatrunOpeningPhase::MenuFade; Elapsed = 0.f; PhaseStartFrame = GFrameCounter;
    if (MenuFadeSeconds <= 0.f) Finish(FText::GetEmpty(), true);
}
bool UCatrunOpeningPlayerWidget::Step(float DeltaSeconds)
{
    if (Phase == ECatrunOpeningPhase::Idle || bTearingDown) return false;
    if (!Menu.IsValid() || !Menu->IsInViewport() || !IsInViewport() || !GetWorld() || GetWorld()->bIsTearingDown)
    { Finish(FText::FromString(TEXT("Opening presentation lost its menu or world.")), false); return false; }
    if (PhaseStartFrame == GFrameCounter || !FMath::IsFinite(DeltaSeconds) || DeltaSeconds < 0.f) return true;
    Elapsed += DeltaSeconds;
    if (Phase == ECatrunOpeningPhase::OpeningMedia && Elapsed > 30.f)
        Finish(FText::FromString(TEXT("Opening media timed out while loading.")), true);
    else if (Phase == ECatrunOpeningPhase::Playing && Player)
    {
        const float Seconds = static_cast<float>(Player->GetTime().GetTotalSeconds());
        StalledSeconds = Seconds > LastMediaSeconds ? 0.f : StalledSeconds + DeltaSeconds;
        LastMediaSeconds = Seconds;
        if (Player->HasError() || StalledSeconds > 30.f)
            Finish(FText::FromString(TEXT("Opening media stopped advancing.")), true);
    }
    else if (Phase == ECatrunOpeningPhase::Revealing)
    {
        if (bWaitingForRevealPaint)
        {
            if (MenuReveal->HasPreparedPicturePainted())
            {
                bWaitingForRevealPaint = false;
                Elapsed = 0.f; PhaseStartFrame = GFrameCounter;
                // The cover is already painted. Start the entire wipe duration
                // now, releasing the old frame rather than keeping it under the wipe.
                if (!MenuReveal->PlayReveal(MenuMatchedImage, RevealSeconds))
                { Finish(MenuReveal->GetLastError(), true); return false; }
                MovieImage->SetVisibility(ESlateVisibility::Collapsed);
                RetireMedia();
            }
            else if (Elapsed > 30.f)
                Finish(FText::FromString(TEXT("Menu reveal did not receive a covering paint.")), true);
        }
        else if (!MenuReveal->IsPlaying())
            Finish(FText::FromString(TEXT("Menu reveal was interrupted.")), true);
    }
    else if (Phase == ECatrunOpeningPhase::MenuFade)
    {
        const float Alpha = MenuFadeSeconds > 0.f ? FMath::Clamp(Elapsed / MenuFadeSeconds, 0.f, 1.f) : 1.f;
        Menu->SetRenderOpacity(SavedMenuOpacity * Alpha);
        if (Alpha >= 1.f) Finish(FText::GetEmpty(), true);
    }
    return Phase != ECatrunOpeningPhase::Idle;
}
void UCatrunOpeningPlayerWidget::RetireMedia()
{
    if (Player)
    {
        Player->OnMediaOpened.RemoveDynamic(this, &ThisClass::MediaOpened);
        Player->OnMediaOpenFailed.RemoveDynamic(this, &ThisClass::MediaOpenFailed);
        Player->OnEndReached.RemoveDynamic(this, &ThisClass::MediaEnded);
        Player->OnMediaClosed.RemoveDynamic(this, &ThisClass::MediaClosed);
        Player->Close();
    }
    if (Sound) { Sound->SetMediaPlayer(nullptr); Sound->DestroyComponent(); }
    if (Texture) Texture->SetMediaPlayer(nullptr);
    if (MovieImage) MovieImage->SetBrushResourceObject(nullptr);
    Sound = nullptr; Player = nullptr; Texture = nullptr; MovieMID = nullptr;
}
void UCatrunOpeningPlayerWidget::RestoreMenu()
{
    if (auto* Existing = Menu.Get())
    {
        Existing->SetRenderOpacity(SavedMenuOpacity);
        Existing->SetIsEnabled(bSavedMenuEnabled);
    }
    Menu.Reset();
}
void UCatrunOpeningPlayerWidget::Finish(const FText& Failure, bool bNotify)
{
    if (bFinishing) return;
    TGuardValue<bool> Finishing(bFinishing, true);
    const bool WasActive = Phase != ECatrunOpeningPhase::Idle;
    bWaitingForRevealPaint = false;
    Phase = ECatrunOpeningPhase::Idle;
    if (Ticker.IsValid()) { FTSTicker::GetCoreTicker().RemoveTicker(Ticker); Ticker.Reset(); }
    if (MenuReveal && RevealDelegate.IsValid())
    {
        MenuReveal->OnTransitionFinishedNative.Remove(RevealDelegate); RevealDelegate.Reset();
        MenuReveal->Cancel(); MenuReveal->SetVisibility(ESlateVisibility::Collapsed);
    }
    RetireMedia(); RestoreMenu(); SetVisibility(ESlateVisibility::Collapsed);
    if (WasActive && bNotify && !bTearingDown) OnOpeningFinished.Broadcast(bCompletedPlayback, Failure);
}
void UCatrunOpeningPlayerWidget::CancelOpening() { Finish(FText::GetEmpty(), false); }
void UCatrunOpeningPlayerWidget::RemoveFromParent() { CancelOpening(); Super::RemoveFromParent(); }
void UCatrunOpeningPlayerWidget::NativeConstruct() { bTearingDown = false; Super::NativeConstruct(); }
void UCatrunOpeningPlayerWidget::NativeDestruct()
{
    bTearingDown = true; CancelOpening(); Super::NativeDestruct(); CancelOpening();
}
void UCatrunOpeningPlayerWidget::BeginDestroy() { bTearingDown = true; CancelOpening(); Super::BeginDestroy(); }

#if WITH_EDITOR
UTextureRenderTarget2D* UCatrunOpeningPlayerWidget::CaptureDiagnosticSlate(FIntPoint Size)
{
    if (!IsInGameThread() || bTearingDown || !IsInViewport()
        || Size.X < 1 || Size.Y < 1 || Size.X > 1920 || Size.Y > 1080) return nullptr;
    FWidgetRenderer Renderer(true, true);
    UTextureRenderTarget2D* Target = Renderer.DrawWidget(TakeWidget(), FVector2D(Size));
    FlushRenderingCommands();
    return Target;
}
#endif
