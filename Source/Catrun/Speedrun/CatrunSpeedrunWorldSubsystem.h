#pragma once
#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "CatrunSpeedrunWorldSubsystem.generated.h"

class APlayerController;
class UButton;
class UCatrunCutsceneSkipWidget;
class UCatrunSpeedrunResultWidget;
class UCatrunSpeedrunTimerWidget;
class UCatrunSpeedrunToastWidget;
class ULevelSequencePlayer;
class UPanelSlot;
class UUserWidget;
class UWidget;
class UWidgetTree;

/**
 * World side of speedrun mode. Stages: split timer, clock driving, catch notice, single-stage result.
 * Main menu: the "스피드런 도전" entry (cloned at runtime from the authored 이어하기 button, the asset is never
 * edited), the unlock notice and the speedrun panel. Every stage: the cutscene skip button.
 */
UCLASS()
class CATRUN_API UCatrunSpeedrunWorldSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()
public:
	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual void Tick(float DeltaSeconds) override;
	virtual TStatId GetStatId() const override;

	/** What the skip control would skip right now (None = hidden). */
	enum class ESkipKind : uint8 { None, Elevator, EndingOutcome, Epilogue, Sequence };
	ESkipKind FindSkippable(ULevelSequencePlayer** OutSequence = nullptr) const;
	bool PerformSkip();

	/** Development aid: logs the widget trees of everything in the viewport. */
	static void DumpViewportWidgets(UWorld* World);

private:
	void TickStage(APlayerController& PC, float DeltaSeconds);
	void TickMenu(APlayerController& PC);
	void TickSkip(APlayerController& PC);
	UUserWidget* FindMainMenu(APlayerController& PC) const;
	bool InjectMenuButton(UUserWidget& Menu);
	void RefreshMenuButton(APlayerController& PC);
	UFUNCTION() void OpenPanelFromMenu();
	UFUNCTION() void SkipClicked();
	UWidget* CloneWidget(UWidget& Source, UWidgetTree& Tree);
	static void CopySlot(const UPanelSlot* From, UPanelSlot* To);

	bool bShowCaughtNotice = false;
	bool bPanelRequested = false;
	bool bMenuInjectTried = false;
	bool bWasCatching = false;
	bool bCursorOwned = false;
	bool bCursorBefore = false;
	TWeakObjectPtr<UUserWidget> MainMenu;
	TWeakObjectPtr<UButton> MenuButton;
	/** Cloned hover lines of the menu entry. */
	TArray<TWeakObjectPtr<UWidget>> MenuLines;
	/** Rows added to a menu box; once measured, the box grows and the canvas items below it move down. */
	TArray<TWeakObjectPtr<UWidget>> PendingLayoutRows;
	/** Canvas items below the grown box, with the Y last given to them (the menu Blueprint may place them again). */
	TArray<TPair<TWeakObjectPtr<UWidget>, float>> ShiftedItems;
	float MenuRowStep = 0.f;
	float MenuReadySeconds = 0.f;
	UPROPERTY(Transient) TObjectPtr<UCatrunSpeedrunTimerWidget> Timer;
	UPROPERTY(Transient) TObjectPtr<UCatrunSpeedrunToastWidget> Toast;
	UPROPERTY(Transient) TObjectPtr<UCatrunCutsceneSkipWidget> Skip;
	UPROPERTY(Transient) TObjectPtr<UCatrunSpeedrunResultWidget> Result;
};
