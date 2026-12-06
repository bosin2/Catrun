#include "Sound/CatrunUiSoundSubsystem.h"

#include "Engine/GameInstance.h"
#include "Engine/GameViewportClient.h"
#include "Framework/Application/IInputProcessor.h"
#include "Framework/Application/SlateApplication.h"
#include "GameFramework/PlayerController.h"
#include "Sound/CatrunSfx.h"

class FCatrunUiSoundInput : public IInputProcessor
{
public:
	explicit FCatrunUiSoundInput(UCatrunUiSoundSubsystem* InOwner) : Owner(InOwner) {}
	virtual void Tick(const float, FSlateApplication&, TSharedRef<ICursor>) override {}
	virtual bool HandleKeyDownEvent(FSlateApplication&, const FKeyEvent& Event) override
	{
		if (!Event.IsRepeat()) if (auto* O = Owner.Get()) O->HandleKey(Event.GetKey());
		return false; // listen only
	}
	virtual bool HandleMouseMoveEvent(FSlateApplication&, const FPointerEvent& Event) override
	{
		if (auto* O = Owner.Get()) O->HandleMouseMove(Event.GetScreenSpacePosition());
		return false;
	}
	virtual bool HandleMouseButtonDownEvent(FSlateApplication&, const FPointerEvent& Event) override
	{
		if (Event.GetEffectingButton() == EKeys::LeftMouseButton) if (auto* O = Owner.Get()) O->HandleMouseDown(Event.GetScreenSpacePosition());
		return false;
	}
	virtual bool HandleMouseButtonUpEvent(FSlateApplication&, const FPointerEvent& Event) override
	{
		if (Event.GetEffectingButton() == EKeys::LeftMouseButton) if (auto* O = Owner.Get()) O->HandleMouseUp(Event.GetScreenSpacePosition());
		return false;
	}
	virtual const TCHAR* GetDebugName() const override { return TEXT("CatrunUiSound"); }
private:
	TWeakObjectPtr<UCatrunUiSoundSubsystem> Owner;
};

namespace
{
	bool IsPressable(const TSharedPtr<SWidget>& Widget)
	{
		if (!Widget.IsValid()) return false;
		static const FName Button(TEXT("SButton")), CheckBox(TEXT("SCheckBox"));
		const FName Type = Widget->GetType();
		return Type == Button || Type == CheckBox;
	}
}

void UCatrunUiSoundSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	if (!FSlateApplication::IsInitialized() || IsRunningCommandlet()) return;
	Input = MakeShared<FCatrunUiSoundInput>(this);
	FSlateApplication::Get().RegisterInputPreProcessor(Input);
	FocusHandle = FSlateApplication::Get().OnFocusChanging().AddUObject(this, &UCatrunUiSoundSubsystem::HandleFocusChanging);
}

void UCatrunUiSoundSubsystem::Deinitialize()
{
	if (FSlateApplication::IsInitialized())
	{
		if (Input.IsValid()) FSlateApplication::Get().UnregisterInputPreProcessor(Input);
		FSlateApplication::Get().OnFocusChanging().Remove(FocusHandle);
	}
	Input.Reset();
	Super::Deinitialize();
}

TSharedPtr<SWidget> UCatrunUiSoundSubsystem::GameViewportWidget() const
{
	const UGameViewportClient* Client = GetGameInstance() ? GetGameInstance()->GetGameViewportClient() : nullptr;
	return Client ? StaticCastSharedPtr<SWidget>(Client->GetGameViewportWidget()) : nullptr;
}

bool UCatrunUiSoundSubsystem::IsMouseUiActive() const
{
	const APlayerController* PC = GetGameInstance() ? GetGameInstance()->GetFirstLocalPlayerController() : nullptr;
	return PC && PC->bShowMouseCursor;
}

void UCatrunUiSoundSubsystem::Play(uint8 Sfx, double MinGap)
{
	const UWorld* World = GetGameInstance() ? GetGameInstance()->GetWorld() : nullptr;
	if (!World) return;
	const double Now = FPlatformTime::Seconds();
	if (Now - LastPlayTime < MinGap) return;
	LastPlayTime = Now;
	UCatrunSfxLibrary::PlaySfx2D(World, static_cast<ECatrunSfx>(Sfx));
}

void UCatrunUiSoundSubsystem::HandleFocusChanging(const FFocusEvent& Event, const FWeakWidgetPath&, const TSharedPtr<SWidget>&,
	const FWidgetPath& NewPath, const TSharedPtr<SWidget>& NewWidget)
{
	const TSharedPtr<SWidget> Viewport = GameViewportWidget();
	const bool bInGame = Viewport.IsValid() && NewPath.IsValid() && NewPath.ContainsWidget(Viewport.Get());
	bMenuFocused = bInGame && NewWidget.IsValid() && NewWidget != Viewport;
	FocusedPressable = bInGame && IsPressable(NewWidget) ? NewWidget : nullptr;
	if (FocusedPressable.IsValid() && Event.GetCause() == EFocusCause::Navigation)
		Play(static_cast<uint8>(ECatrunSfx::UISelect));
}

TSharedPtr<SWidget> UCatrunUiSoundSubsystem::FindPressableUnder(const FVector2D& ScreenPosition) const
{
	const TSharedPtr<SWidget> Viewport = GameViewportWidget();
	if (!Viewport.IsValid() || !FSlateApplication::IsInitialized()) return nullptr;
	FSlateApplication& App = FSlateApplication::Get();
	const FWidgetPath Path = App.LocateWindowUnderMouse(ScreenPosition, App.GetInteractiveTopLevelWindows());
	if (!Path.IsValid() || !Path.ContainsWidget(Viewport.Get())) return nullptr;
	for (int32 Index = Path.Widgets.Num() - 1; Index >= 0; --Index)
	{
		const TSharedRef<SWidget>& Widget = Path.Widgets[Index].Widget;
		if (&Widget.Get() == Viewport.Get()) break;
		if (IsPressable(Widget)) return Widget;
	}
	return nullptr;
}

void UCatrunUiSoundSubsystem::HandleMouseMove(const FVector2D& ScreenPosition)
{
	if (!IsMouseUiActive()) { HoveredPressable.Reset(); return; }
	const TSharedPtr<SWidget> Hovered = FindPressableUnder(ScreenPosition);
	if (Hovered != HoveredPressable.Pin())
	{
		HoveredPressable = Hovered;
		if (Hovered.IsValid() && Hovered->IsEnabled() && Hovered != FocusedPressable.Pin())
			Play(static_cast<uint8>(ECatrunSfx::UISelect));
	}
}

void UCatrunUiSoundSubsystem::HandleMouseDown(const FVector2D& ScreenPosition)
{
	PressedPressable = IsMouseUiActive() ? FindPressableUnder(ScreenPosition) : nullptr;
}

void UCatrunUiSoundSubsystem::HandleMouseUp(const FVector2D& ScreenPosition)
{
	const TSharedPtr<SWidget> Pressed = PressedPressable.Pin();
	PressedPressable.Reset();
	if (!Pressed.IsValid() || !IsMouseUiActive() || FindPressableUnder(ScreenPosition) != Pressed) return;
	Play(static_cast<uint8>(Pressed->IsEnabled() ? ECatrunSfx::UIConfirm : ECatrunSfx::UIInvalid), 0.03);
}

void UCatrunUiSoundSubsystem::HandleKey(const FKey& Key)
{
	if (!bMenuFocused) return; // gameplay keys (the viewport has focus) make no UI sound
	if (Key == EKeys::Enter || Key == EKeys::SpaceBar || Key == EKeys::Gamepad_FaceButton_Bottom)
	{
		if (const TSharedPtr<SWidget> Focused = FocusedPressable.Pin())
			Play(static_cast<uint8>(Focused->IsEnabled() ? ECatrunSfx::UIConfirm : ECatrunSfx::UIInvalid), 0.03);
		return;
	}
	if (Key == EKeys::Escape || Key == EKeys::Gamepad_FaceButton_Right)
		Play(static_cast<uint8>(ECatrunSfx::UICancel), 0.03);
}
