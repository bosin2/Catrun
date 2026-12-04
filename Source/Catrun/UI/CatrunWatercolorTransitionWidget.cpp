#include "UI/CatrunWatercolorTransitionWidget.h"

#include "Blueprint/WidgetTree.h"
#include "Components/Image.h"
#include "Curves/CurveFloat.h"
#include "Engine/Texture.h"
#include "Materials/Material.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Styling/WidgetStyle.h"

namespace
{
	const FName ProgressParam(TEXT("Progress"));
	const FName ImageParam(TEXT("Image"));

	bool IsUserInterfaceMaterial(const UMaterialInterface* Material)
	{
		const UMaterial* Base = Material ? Material->GetMaterial() : nullptr;
		return Base && Base->MaterialDomain == MD_UI;
	}
}

bool UCatrunWatercolorTransitionWidget::EnsureImage()
{
	// Not in NativeOnInitialized: UUserWidget::Initialize skips it without a player context.
	if (!WidgetTree) Initialize();
	// Standalone use: a widget with no designer tree gets one full-size image. A designer tree without WipeImage is left
	// alone (Play* then fails with a clear error instead of rewriting someone's layout).
	if (!WipeImage && WidgetTree && !WidgetTree->RootWidget)
	{
		WipeImage = WidgetTree->ConstructWidget<UImage>(UImage::StaticClass(), TEXT("WipeImage"));
		WidgetTree->RootWidget = WipeImage;
	}
	return WipeImage != nullptr;
}

TSharedRef<SWidget> UCatrunWatercolorTransitionWidget::RebuildWidget()
{
	SetVisibility(ESlateVisibility::HitTestInvisible);   // presentation only: never takes clicks or focus
	EnsureImage();                                        // before Super builds the Slate tree from WidgetTree
	if (WipeImage && Mid) WipeImage->SetBrushFromMaterial(Mid);
	return Super::RebuildWidget();
}

void UCatrunWatercolorTransitionWidget::NativeConstruct()
{
	bTearingDown = false;   // re-added / rebuilt: playable again
	Super::NativeConstruct();
}

void UCatrunWatercolorTransitionWidget::NativeDestruct()
{
	bTearingDown = true;    // a BP Destruct event below cannot restart a transition
	Cancel();
	Super::NativeDestruct();
	Cancel();
}

void UCatrunWatercolorTransitionWidget::RemoveFromParent()
{
	Cancel();               // RemoveFromParent does not reach NativeDestruct while Slate still holds the widget
	Super::RemoveFromParent();
}

void UCatrunWatercolorTransitionWidget::BeginDestroy()
{
	bTearingDown = true;
	++Serial;
	bPlaying = false;
	StopTicker();
	Super::BeginDestroy();
}

bool UCatrunWatercolorTransitionWidget::Fail(const TCHAR* Reason)
{
	LastError = FText::FromString(Reason);
	UE_LOG(LogTemp, Warning, TEXT("CatrunWatercolorTransition %s: %s"), *GetName(), Reason);
	return false;
}

bool UCatrunWatercolorTransitionWidget::SetWipeMaterial(UMaterialInterface* Material)
{
	if (bPlaying) return Fail(TEXT("SetWipeMaterial refused while a transition is playing."));
	if (!IsUserInterfaceMaterial(Material)) return Fail(TEXT("SetWipeMaterial requires a User Interface domain material."));
	WipeMaterial = Material;
	Mid = nullptr;            // recreated from the new parent on the next Play*
	bAwaitingPreparedPaint = false;
	PreparedPaintFrame = MAX_uint64;
	DefaultImage = nullptr;
	LastError = FText::GetEmpty();
	return true;
}

bool UCatrunWatercolorTransitionWidget::EnsureMaterialInstance()
{
	if (Mid && Mid->Parent == WipeMaterial) return true;
	Mid = UMaterialInstanceDynamic::Create(WipeMaterial, this);
	if (!Mid) return false;
	UTexture* Found = nullptr;
	DefaultImage = WipeMaterial->GetTextureParameterValue(FMaterialParameterInfo(ImageParam), Found) ? Found : nullptr;
	return true;
}

bool UCatrunWatercolorTransitionWidget::PlayReveal(UTexture* Picture, float Duration, float Seed)
{
	return Start(true, Picture, Duration, Seed);
}

bool UCatrunWatercolorTransitionWidget::PreparePicture(UTexture* Picture)
{
	if (bPlaying || bTearingDown) return Fail(TEXT("PreparePicture requires an idle, live widget."));
	if (!IsUserInterfaceMaterial(WipeMaterial)) return Fail(TEXT("PreparePicture requires a User Interface wipe material."));
	if (!EnsureImage() || !EnsureMaterialInstance()) return Fail(TEXT("Could not prepare the wipe image and material instance."));
	Mid->SetTextureParameterValue(ImageParam, Picture ? Picture : DefaultImage.Get());
	ApplyProgress(0.f);
	if (WipeImage->GetBrush().GetResourceObject() != Mid) WipeImage->SetBrushFromMaterial(Mid);
	PreparedPaintFrame = MAX_uint64;
	bAwaitingPreparedPaint = true;
	LastError = FText::GetEmpty();
	return true;
}

void UCatrunWatercolorTransitionWidget::RecordPreparedPaint(uint64 Frame) const
{
	if (bAwaitingPreparedPaint)
	{
		PreparedPaintFrame = Frame;
		bAwaitingPreparedPaint = false;
	}
}

bool UCatrunWatercolorTransitionWidget::PreparedPaintReady(uint64 Frame) const
{
	return PreparedPaintFrame != MAX_uint64 && Frame > PreparedPaintFrame;
}

bool UCatrunWatercolorTransitionWidget::HasPreparedPicturePainted() const
{
	return PreparedPaintReady(GFrameCounter);
}

int32 UCatrunWatercolorTransitionWidget::NativePaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry,
	const FSlateRect& MyCullingRect, FSlateWindowElementList& OutDrawElements, int32 LayerId,
	const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	const int32 Result = Super::NativePaint(Args, AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle, bParentEnabled);
	// SObjectWidget paints children before this callback. Release the image behind
	// us only from a subsequent ticker, never within this same paint/frame.
	if (bAwaitingPreparedPaint && !bPlaying && Progress == 0.f && IsVisible()
		&& WipeImage && WipeImage->IsVisible() && Mid && WipeImage->GetBrush().GetResourceObject() == Mid
		&& AllottedGeometry.GetLocalSize().X > 0.f && AllottedGeometry.GetLocalSize().Y > 0.f
		&& InWidgetStyle.GetColorAndOpacityTint().A > 0.f)
		RecordPreparedPaint(GFrameCounter);
	return Result;
}

bool UCatrunWatercolorTransitionWidget::PlayCover(UTexture* Picture, float Duration, float Seed)
{
	return Start(false, Picture, Duration, Seed);
}

bool UCatrunWatercolorTransitionWidget::Start(bool bInReveal, UTexture* Picture, float Duration, float Seed)
{
	if (!WipeMaterial) return Fail(TEXT("WipeMaterial is not set (assign it in the Widget Blueprint defaults or call SetWipeMaterial)."));
	if (!IsUserInterfaceMaterial(WipeMaterial)) return Fail(TEXT("WipeMaterial is not a User Interface domain material."));
	if (bTearingDown) return Fail(TEXT("Widget is being destructed; play again after it is constructed (added/rebuilt)."));
	if (!EnsureImage()) return Fail(TEXT("No WipeImage: place an Image named WipeImage or leave the widget tree empty."));
	if (!EnsureMaterialInstance()) return Fail(TEXT("Could not create the wipe material instance."));
	if (WipeImage->GetBrush().GetResourceObject() != Mid) WipeImage->SetBrushFromMaterial(Mid);

	// Replacing a running transition: the old one ends silently and its ticker can never step again.
	++Serial;
	bPlaying = false;
	StopTicker();
	bAwaitingPreparedPaint = false;
	PreparedPaintFrame = MAX_uint64;

	Mid->SetTextureParameterValue(ImageParam, Picture ? Picture : DefaultImage.Get());
	Mid->SetScalarParameterValue(TEXT("Seed"), FMath::IsFinite(Seed) ? Seed : 0.f);
	Mid->SetScalarParameterValue(TEXT("Softness"), Softness);
	Mid->SetScalarParameterValue(TEXT("NoiseScale"), NoiseScale);
	Mid->SetScalarParameterValue(TEXT("DirectionRadians"), DirectionRadians);
	Mid->SetScalarParameterValue(TEXT("DirectionWeight"), DirectionWeight);
	Mid->SetScalarParameterValue(TEXT("EdgeStrength"), EdgeStrength);
	Mid->SetVectorParameterValue(TEXT("EdgeColor"), EdgeColor);

	LastError = FText::GetEmpty();
	bRevealing = bInReveal;
	StartFrame = GFrameCounter;
	Elapsed = 0.f;
	PlayDuration = FMath::IsFinite(Duration) && Duration > 0.f ? Duration : 0.f;
	ApplyProgress(bRevealing ? 0.f : 1.f);
	bPlaying = true;
	if (PlayDuration <= 0.f)
	{
		Finish();
		return true;
	}
	const uint32 MySerial = Serial;
	TickerHandle = FTSTicker::GetCoreTicker().AddTicker(FTickerDelegate::CreateWeakLambda(this, [this, MySerial](float DeltaSeconds)
	{
		return Step(DeltaSeconds, MySerial, true);
	}));
	return true;
}

bool UCatrunWatercolorTransitionWidget::Step(float DeltaSeconds, uint32 ForSerial, bool bFromTicker)
{
	// A ticker from a replaced/cancelled transition removes itself here (returning false).
	if (!bPlaying || ForSerial != Serial) return false;
	// Same-frame guard: never spend the delta of the frame the transition started in (see StartFrame).
	if (bFromTicker && GFrameCounter == StartFrame) return true;
	if (FMath::IsFinite(DeltaSeconds) && DeltaSeconds > 0.f) Elapsed += DeltaSeconds;
	const float T = PlayDuration > 0.f ? FMath::Clamp(Elapsed / PlayDuration, 0.f, 1.f) : 1.f;
	if (T >= 1.f)
	{
		// From the ticker: it is removed by returning false; never RemoveTicker on it from inside its own callback.
		// From a test step: Finish() removes the still-registered ticker normally.
		if (bFromTicker) TickerHandle.Reset();
		Finish();
		return false;
	}
	float Eased = Easing ? Easing->GetFloatValue(T) : T * T * (3.f - 2.f * T);
	Eased = FMath::IsFinite(Eased) ? FMath::Clamp(Eased, 0.f, 1.f) : T;
	ApplyProgress(bRevealing ? Eased : 1.f - Eased);
	return true;
}

void UCatrunWatercolorTransitionWidget::ApplyProgress(float Value)
{
	Progress = Value;
	if (Mid) Mid->SetScalarParameterValue(ProgressParam, Value);
}

void UCatrunWatercolorTransitionWidget::StopTicker()
{
	if (TickerHandle.IsValid())
	{
		FTSTicker::GetCoreTicker().RemoveTicker(TickerHandle);
		TickerHandle.Reset();
	}
}

void UCatrunWatercolorTransitionWidget::Cancel()
{
	++Serial;
	bPlaying = false;
	StopTicker();
	bAwaitingPreparedPaint = false;
	PreparedPaintFrame = MAX_uint64;
}

void UCatrunWatercolorTransitionWidget::Finish()
{
	const bool bWasReveal = bRevealing;
	ApplyProgress(bWasReveal ? 1.f : 0.f);   // exact endpoint regardless of easing/delta
	bPlaying = false;
	StopTicker();                            // no-op when called from Step (handle already reset)
	// Completion state is committed before any callback; a callback may start a new transition (new Serial/ticker),
	// cancel, or destroy this widget.
	const TWeakObjectPtr<UCatrunWatercolorTransitionWidget> Self(this);
	OnTransitionFinished.Broadcast(bWasReveal);
	if (!Self.IsValid()) return;
	OnTransitionFinishedNative.Broadcast(bWasReveal);
}
