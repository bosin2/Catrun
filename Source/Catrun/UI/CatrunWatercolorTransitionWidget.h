#pragma once

#include "CoreMinimal.h"
#include "Blueprint/UserWidget.h"
#include "Containers/Ticker.h"
#include "CatrunWatercolorTransitionWidget.generated.h"

class UCurveFloat;
class UImage;
class UMaterialInstanceDynamic;
class UMaterialInterface;
class UTexture;

DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(FCatrunWatercolorTransitionFinished, bool, bReveal);
DECLARE_MULTICAST_DELEGATE_OneParam(FCatrunWatercolorTransitionFinishedNative, bool /*bReveal*/);

/**
 * Reusable watercolor wipe transition (OpeningEnding.md 2-3 / 6-6: one UI material shared by the menu reveal and the
 * ending -> epilogue transition). C++ owns only the flow; the look (material, colours, softness, layout) is set by the
 * consuming Widget Blueprint or explicitly via SetWipeMaterial. No consumer is wired yet: this widget never marks
 * opening/ending seen, plays media, owns input or touches the menu/intro.
 *
 * Tick policy (UE 5.8 UserWidget.h/.cpp; TickFrequency is private, there is no SetTickFrequency):
 *  - Timing never uses the widget tick. A core FTSTicker is registered only while a transition plays and removed on
 *    completion, Cancel, replacement, NativeDestruct and BeginDestroy (a stale ticker also removes itself by returning
 *    false). So no transition timing code runs while idle, for every instance.
 *  - NativeTick is not overridden and SetCanTick is never touched, so UpdateCanTick keeps full control of BP ticks,
 *    latent actions and animations.
 *  - meta=(DisableNativeTick): a Widget Blueprint derived from this class with TickFrequency Auto and no BP Tick /
 *    latent action / animation / ticking extension is not ticked at all while idle (widget tick 0). This is the only
 *    path for which "idle widget tick 0" is claimed. A raw C++ instance without a Blueprint class still has its
 *    (empty base) NativeTick scheduled by UpdateCanTick (UserWidget.cpp: !WidgetBPClass requires native tick).
 *  - Timing runs while hidden or off-viewport too (FTSTicker is app time, not paint), so a transition always ends.
 * Lifetime: RemoveFromParent cancels first (it does not call NativeDestruct while Slate still references the widget).
 * NativeDestruct cancels, refuses Play* until the next NativeConstruct (so a BP Destruct event cannot restart a
 * transition during teardown) and cancels again after Super. The fallback image and the material instance are created
 * on demand (RebuildWidget / Play*), not in NativeOnInitialized, which UUserWidget::Initialize skips without a player
 * context. Both survive a Slate rebuild, so a re-added/rebuilt widget plays again.
 *
 * Contract: Progress (the material's 0 = covered .. 1 = revealed) ends exactly at 0 or 1; completion is broadcast
 * exactly once per transition and never after Cancel, replacement or destruction. A callback may start a new
 * transition; it is never affected by the finishing one, and a ticked transition never advances in the frame it
 * started (no reuse of that frame's delta, no same-frame chains). Duration <= 0 / NaN / inf finishes immediately; non-finite or
 * negative frame deltas are ignored. Play* returns false (and changes nothing) when the material is unset, not a
 * User Interface material, or there is no image to draw into.
 */
UCLASS(Blueprintable, meta = (DisableNativeTick))
class CATRUN_API UCatrunWatercolorTransitionWidget : public UUserWidget
{
	GENERATED_BODY()

public:
	/** Prepare the covering image/brush while idle, without advancing time or emitting completion.
	 * Consumers can do this while their movie is playing so the reveal does not create its MID at the cut. */
	bool PreparePicture(UTexture* Picture);
	/** True on a later frame after Slate painted the prepared covering image. */
	UFUNCTION(BlueprintPure, Category = "Catrun|Transition")
	bool HasPreparedPicturePainted() const;

	/** Reveal the picture (Progress 0 -> 1). Picture null keeps the material's default image. */
	UFUNCTION(BlueprintCallable, Category = "Catrun|Transition")
	bool PlayReveal(UTexture* Picture, float Duration, float Seed = 0.f);

	/** Cover with the picture (Progress 1 -> 0). */
	UFUNCTION(BlueprintCallable, Category = "Catrun|Transition")
	bool PlayCover(UTexture* Picture, float Duration, float Seed = 0.f);

	/** Stops without broadcasting; Progress stays where it is. */
	UFUNCTION(BlueprintCallable, Category = "Catrun|Transition")
	void Cancel();

	/** Explicit material assignment (idle only). Must be a User Interface domain material. */
	UFUNCTION(BlueprintCallable, Category = "Catrun|Transition")
	bool SetWipeMaterial(UMaterialInterface* Material);

	UFUNCTION(BlueprintPure, Category = "Catrun|Transition")
	float GetProgress() const { return Progress; }

	UFUNCTION(BlueprintPure, Category = "Catrun|Transition")
	bool IsPlaying() const { return bPlaying; }

	UFUNCTION(BlueprintPure, Category = "Catrun|Transition")
	FText GetLastError() const { return LastError; }

	UPROPERTY(BlueprintAssignable, Category = "Catrun|Transition")
	FCatrunWatercolorTransitionFinished OnTransitionFinished;

	/** Native mirror of OnTransitionFinished for C++ owners (same once-only rule). */
	FCatrunWatercolorTransitionFinishedNative OnTransitionFinishedNative;

#if WITH_DEV_AUTOMATION_TESTS
	/** Drives the same step the ticker runs, without the ticker. */
	void AdvanceForTests(float DeltaSeconds) { Step(DeltaSeconds, Serial, false); }
	bool HasActiveTickerForTests() const { return TickerHandle.IsValid(); }
	UMaterialInstanceDynamic* GetMaterialInstanceForTests() const { return Mid; }
	UMaterialInterface* GetConfiguredMaterialForTests() const { return WipeMaterial; }
	UImage* GetImageForTests() const { return WipeImage; }
	void RecordPreparedPaintForTests(uint64 Frame) const { RecordPreparedPaint(Frame); }
	bool PreparedPaintReadyForTests(uint64 Frame) const { return PreparedPaintReady(Frame); }
#endif

protected:
	/** The watercolor wipe UI material. Set in the consuming Widget Blueprint's defaults or via SetWipeMaterial. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Watercolor")
	TObjectPtr<UMaterialInterface> WipeMaterial;

	/** Optional easing over normalized time 0..1 (output clamped; endpoints forced exact). Null = smoothstep. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Watercolor")
	TObjectPtr<UCurveFloat> Easing;

	// Look parameters pushed to the material when a transition starts (presentation, BP-tunable).
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Watercolor|Look") float Softness = .12f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Watercolor|Look") float NoiseScale = 4.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Watercolor|Look") float DirectionRadians = 0.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Watercolor|Look") float DirectionWeight = .35f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Watercolor|Look") float EdgeStrength = .35f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Watercolor|Look") FLinearColor EdgeColor = FLinearColor(.16f, .12f, .10f, 1.f);

	/** Optional designer-placed image. When absent and the widget has no root, a full-size image is created. */
	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UImage> WipeImage;

	virtual TSharedRef<SWidget> RebuildWidget() override;
	virtual void NativeConstruct() override;
	virtual void NativeDestruct() override;
	virtual void BeginDestroy() override;
	virtual int32 NativePaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;

public:
	/** Cancels a running transition before detaching (RemoveFromParent does not call NativeDestruct while Slate still
	 * holds the widget, so a ticker could otherwise complete after removal). */
	virtual void RemoveFromParent() override;

private:
	bool Start(bool bInReveal, UTexture* Picture, float Duration, float Seed);
	/** Independent of NativeOnInitialized (which UUserWidget::Initialize skips without a player context). */
	bool EnsureImage();
	bool EnsureMaterialInstance();
	bool Step(float DeltaSeconds, uint32 ForSerial, bool bFromTicker);
	void ApplyProgress(float Value);
	void StopTicker();
	void Finish();
	bool Fail(const TCHAR* Reason);
	void RecordPreparedPaint(uint64 Frame) const;
	bool PreparedPaintReady(uint64 Frame) const;
	mutable uint64 PreparedPaintFrame = MAX_uint64;
	mutable bool bAwaitingPreparedPaint = false;

	UPROPERTY(Transient)
	TObjectPtr<UMaterialInstanceDynamic> Mid;

	UPROPERTY(Transient)
	TObjectPtr<UTexture> DefaultImage;

	FTSTicker::FDelegateHandle TickerHandle;
	FText LastError;
	float Progress = 0.f;
	float Elapsed = 0.f;
	float PlayDuration = 0.f;
	uint32 Serial = 0;
	/** GFrameCounter when the current transition started. FTSTicker runs tickers added during a callback in the SAME
	 * Tick with the same DeltaTime (Ticker.cpp: pump-added loop), so a transition started from a completion callback
	 * would otherwise consume the previous frame's delta, skip its start frame and, with Duration <= delta, chain
	 * endlessly inside one frame. Ticker steps on the start frame are therefore ignored. */
	uint64 StartFrame = 0;
	bool bPlaying = false;
	bool bRevealing = true;
	/** Set from NativeDestruct/BeginDestroy until the next NativeConstruct: Play* is refused, so a BP Destruct event
	 * cannot restart a transition during teardown. */
	bool bTearingDown = false;
};
