#pragma once

#include "CoreMinimal.h"
#include "Subsystems/GameInstanceSubsystem.h"
#include "CatrunUiSoundSubsystem.generated.h"

class SWidget;
class FCatrunUiSoundInput;
struct FFocusEvent;
class FWeakWidgetPath;
class FWidgetPath;

/**
 * UI sounds for every menu (C++ and Blueprint widgets alike) without editing any widget:
 * listens to Slate input and focus inside the game viewport only.
 *  - Select : keyboard/gamepad navigation moves focus to a button, or the mouse starts hovering one
 *  - Confirm: a button or check box is clicked / activated with Enter, Space or gamepad A
 *  - Invalid: a disabled button is clicked
 *  - Cancel : Escape / gamepad B while a menu widget has focus
 */
UCLASS()
class CATRUN_API UCatrunUiSoundSubsystem : public UGameInstanceSubsystem
{
	GENERATED_BODY()
public:
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;

	void HandleKey(const FKey& Key);
	void HandleMouseMove(const FVector2D& ScreenPosition);
	void HandleMouseDown(const FVector2D& ScreenPosition);
	void HandleMouseUp(const FVector2D& ScreenPosition);

private:
	void HandleFocusChanging(const FFocusEvent& Event, const FWeakWidgetPath& OldPath, const TSharedPtr<SWidget>& OldWidget,
		const FWidgetPath& NewPath, const TSharedPtr<SWidget>& NewWidget);
	TSharedPtr<SWidget> GameViewportWidget() const;
	bool IsMouseUiActive() const;
	/** Innermost button or check box on the widget path under the cursor, if it is inside the game viewport. */
	TSharedPtr<SWidget> FindPressableUnder(const FVector2D& ScreenPosition) const;
	void Play(uint8 Sfx, double MinGap = 0.04);

	TSharedPtr<FCatrunUiSoundInput> Input;
	FDelegateHandle FocusHandle;
	TWeakPtr<SWidget> FocusedPressable;
	TWeakPtr<SWidget> HoveredPressable;
	TWeakPtr<SWidget> PressedPressable;
	bool bMenuFocused = false;
	double LastPlayTime = -1.0;
};
