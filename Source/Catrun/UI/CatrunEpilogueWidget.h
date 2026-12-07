#pragma once
#include "CoreMinimal.h"
#include "Blueprint/UserWidget.h"
#include "LevelFlow/CatrunLevelFlow.h"
#include "CatrunEpilogueWidget.generated.h"
class UImage;
class UTexture2D;
class UMaterialInterface;
class UMaterialInstanceDynamic;
class UMediaSource;
class UMediaPlayer;
class UMediaTexture;
class UMediaSoundComponent;
class UTextureRenderTarget2D;
class UCatrunCinematicFlowComponent;
class UCatrunWatercolorTransitionWidget;
DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(FCatrunEpilogueFailed,FText,Reason);

/** Content-driven ending consumer. Actual media end and the last picture's hold
 * complete the flow. Failed/cancelled playback never records an ending as seen. */
UCLASS(Blueprintable)
class CATRUN_API UCatrunEpilogueWidget : public UUserWidget
{
    GENERATED_BODY()
public:
    UPROPERTY(EditDefaultsOnly,BlueprintReadOnly,Category="Epilogue") TArray<TObjectPtr<UTexture2D>> LeavePictures;
    UPROPERTY(EditDefaultsOnly,BlueprintReadOnly,Category="Epilogue") TArray<TObjectPtr<UTexture2D>> StayPictures;
    UPROPERTY(EditDefaultsOnly,BlueprintReadOnly,Category="Epilogue") TObjectPtr<UMediaSource> LeaveDayMovie;
    UPROPERTY(EditDefaultsOnly,BlueprintReadOnly,Category="Epilogue") TObjectPtr<UMaterialInterface> MovieMaterial;
    UPROPERTY(EditDefaultsOnly,BlueprintReadOnly,Category="Epilogue") TObjectPtr<UMaterialInterface> WipeMaterial;
    UPROPERTY(EditDefaultsOnly,BlueprintReadOnly,Category="Epilogue",meta=(ClampMin="1",ClampMax="10")) float PictureSeconds=4.f;
    UFUNCTION(BlueprintCallable,Category="Epilogue") bool StartEpilogue(UCatrunCinematicFlowComponent* Flow,int32 PlaybackId,ECatrunEnding Ending,FText& Failure);
    UFUNCTION(BlueprintCallable,Category="Epilogue") void CancelEpilogue();
    /** Same as Esc/Space: finish a completed picture or skip an ending the flow allows skipping. */
    bool RequestSkip();
    UFUNCTION(BlueprintPure,Category="Epilogue") bool ValidateContent(ECatrunEnding Ending,FText& Failure) const;
    UFUNCTION(BlueprintPure,Category="Epilogue|Diagnostics") FString GetPresentationPhase() const;
    UFUNCTION(BlueprintPure,Category="Epilogue|Diagnostics") int32 GetPictureIndex() const { return Index; }
    UFUNCTION(BlueprintPure,Category="Epilogue|Diagnostics") float GetPresentationElapsed() const { return Elapsed; }
    UFUNCTION(BlueprintPure,Category="Epilogue|Diagnostics") float GetMediaSeconds() const;
#if WITH_EDITOR
    /** Capture this widget's actual Slate output, rather than the game viewport beneath it. */
    UFUNCTION(BlueprintCallable,Category="Epilogue|Diagnostics")
    UTextureRenderTarget2D* CaptureDiagnosticSlate(FIntPoint Size);
#endif
    UPROPERTY(BlueprintAssignable,Category="Epilogue") FCatrunEpilogueFailed OnFailure;
    virtual void RemoveFromParent() override;
protected:
    virtual TSharedRef<SWidget> RebuildWidget() override;
    virtual void NativeTick(const FGeometry& Geometry,float DeltaSeconds) override;
    virtual FReply NativeOnKeyDown(const FGeometry& Geometry,const FKeyEvent& Event) override;
    virtual void NativeDestruct() override;
private:
    UFUNCTION() void MediaOpened(FString Url);
    UFUNCTION() void MediaFailed(FString Url);
    UFUNCTION() void MediaEnded();
    UFUNCTION() void MediaClosed();
    void StartPictures();
    void Fail(const TCHAR* Reason);
    void CloseMedia();
    void Complete();
    UPROPERTY(Transient) TObjectPtr<UImage> Back;
    UPROPERTY(Transient) TObjectPtr<UImage> Front;
    UPROPERTY(Transient) TObjectPtr<UCatrunWatercolorTransitionWidget> Wipe;
    UPROPERTY(Transient) TObjectPtr<UMediaPlayer> Player;
    UPROPERTY(Transient) TObjectPtr<UMediaTexture> MediaTexture;
    UPROPERTY(Transient) TObjectPtr<UMediaSoundComponent> MediaSound;
    UPROPERTY(Transient) TObjectPtr<UMaterialInstanceDynamic> MovieMID;
    UPROPERTY(Transient) TArray<TObjectPtr<UTexture2D>> Pictures;
    TWeakObjectPtr<UCatrunCinematicFlowComponent> OwnerFlow;
    int32 Id=0,Index=0;
    enum class EPhase:uint8 {Idle,Loading,Movie,Cover,Pictures,Complete};
    EPhase Phase=EPhase::Idle;
    float Elapsed=0,LastMovieTime=-1,Stalled=0;
    bool bClosing=false;
};
