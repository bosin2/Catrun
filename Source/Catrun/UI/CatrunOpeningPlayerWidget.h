#pragma once

#include "CoreMinimal.h"
#include "Blueprint/UserWidget.h"
#include "Containers/Ticker.h"
#include "CatrunOpeningPlayerWidget.generated.h"

class UImage;
class UMaterialInterface;
class UMaterialInstanceDynamic;
class UMediaPlayer;
class UMediaSource;
class UMediaTexture;
class UMediaSoundComponent;
class UTexture;
class UTextureRenderTarget2D;
class UCatrunWatercolorTransitionWidget;

UENUM(BlueprintType)
enum class ECatrunOpeningPhase : uint8 { Idle, OpeningMedia, Playing, Revealing, MenuFade };
DECLARE_DYNAMIC_MULTICAST_DELEGATE_TwoParams(FCatrunOpeningFinished, bool, bCompletedPlayback, FText, Failure);

/** WBP_OpeningPlayer supplies layout, actual media, UI material and the capture-matched I6.
 * Lives over an already loaded MainMenu. Never travels or substitutes missing content.
 * Each run owns a fresh media player; retired players have all callbacks removed before Close.
 */
UCLASS(Abstract, Blueprintable, meta=(DisableNativeTick))
class CATRUN_API UCatrunOpeningPlayerWidget : public UUserWidget
{
    GENERATED_BODY()
public:
    /** Automatic playback only for an unseen opening. Explicit replay uses the identical reveal path.
     * A false return leaves the existing menu untouched. Missing content is reported in Failure.
     */
    UFUNCTION(BlueprintCallable, Category="Catrun|Opening")
    bool StartOpening(UUserWidget* MainMenu, bool bReplay, FText& Failure);
    UFUNCTION(BlueprintCallable, Category="Catrun|Opening") bool SkipOpening();
    UFUNCTION(BlueprintCallable, Category="Catrun|Opening") void CancelOpening();
    UFUNCTION(BlueprintPure, Category="Catrun|Opening") bool CanSkipOpening() const { return bWasSeen && Phase == ECatrunOpeningPhase::Playing; }
    UFUNCTION(BlueprintPure, Category="Catrun|Opening") ECatrunOpeningPhase GetPhase() const { return Phase; }
    UFUNCTION(BlueprintPure, Category="Catrun|Opening") bool WasSeenSaveAccepted() const { return bSeenSaveAccepted; }
    UFUNCTION(BlueprintPure, Category="Catrun|Opening|Diagnostics") bool IsWaitingForRevealPaint() const { return bWaitingForRevealPaint; }
    UPROPERTY(BlueprintAssignable, Category="Catrun|Opening") FCatrunOpeningFinished OnOpeningFinished;
#if WITH_EDITOR
    /** Explicit test readback of this widget's actual Slate output; not a viewport/composite capture. */
    UFUNCTION(BlueprintCallable, Category="Catrun|Opening|Diagnostics")
    UTextureRenderTarget2D* CaptureDiagnosticSlate(FIntPoint Size);
#endif
    virtual void RemoveFromParent() override;
protected:
    UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Opening") TObjectPtr<UMediaSource> OpeningSource;
    /** UI-domain material with a MediaTexture texture parameter; authored sampler must support the chosen player. */
    UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Opening") TObjectPtr<UMaterialInterface> MovieMaterial;
    UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Opening") TObjectPtr<UTexture> MenuMatchedImage;
    UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Opening") TObjectPtr<UMaterialInterface> WipeMaterial;
    UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Opening", meta=(ClampMin="0")) float RevealSeconds = 2.f;
    UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Opening", meta=(ClampMin="0")) float MenuFadeSeconds = .6f;
    UPROPERTY(meta=(BindWidget)) TObjectPtr<UImage> MovieImage;
    UPROPERTY(meta=(BindWidget)) TObjectPtr<UCatrunWatercolorTransitionWidget> MenuReveal;
    virtual void NativeConstruct() override;
    virtual void NativeDestruct() override;
    virtual void BeginDestroy() override;
private:
    UFUNCTION() void MediaOpened(FString Url);
    UFUNCTION() void MediaOpenFailed(FString Url);
    UFUNCTION() void MediaEnded();
    UFUNCTION() void MediaClosed();
    void BeginReveal();
    void RevealFinished(bool bReveal);
    bool Step(float DeltaSeconds);
    void RetireMedia();
    void Finish(const FText& Failure, bool bNotify);
    void RestoreMenu();
    UPROPERTY(Transient) TObjectPtr<UMediaPlayer> Player;
    UPROPERTY(Transient) TObjectPtr<UMediaTexture> Texture;
    UPROPERTY(Transient) TObjectPtr<UMaterialInstanceDynamic> MovieMID;
    UPROPERTY(Transient) TObjectPtr<UMediaSoundComponent> Sound;
    TWeakObjectPtr<UUserWidget> Menu;
    FTSTicker::FDelegateHandle Ticker;
    FDelegateHandle RevealDelegate;
    uint64 PhaseStartFrame = 0;
    ECatrunOpeningPhase Phase = ECatrunOpeningPhase::Idle;
    float Elapsed = 0.f, LastMediaSeconds = -1.f, StalledSeconds = 0.f, SavedMenuOpacity = 1.f;
    bool bSavedMenuEnabled = true, bWasSeen = false, bCompletedPlayback = false, bSeenSaveAccepted = false;
    bool bFinishing = false, bStarting = false, bTearingDown = false;
    bool bWaitingForRevealPaint = false;
};
