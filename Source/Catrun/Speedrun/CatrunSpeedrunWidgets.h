#pragma once
#include "CoreMinimal.h"
#include "Blueprint/UserWidget.h"
#include "CatrunSpeedrunWidgets.generated.h"

class UBorder;
class UButton;
class UCanvasPanel;
class UHorizontalBox;
class UScrollBox;
class UTextBlock;
class UVerticalBox;
class UWidget;

/** A text button in the chapter-selection style: no plate, ivory label, gold underline on hover/focus. */
USTRUCT()
struct FCatrunSpeedrunTextButton
{
	GENERATED_BODY()
	UPROPERTY(Transient) TObjectPtr<UButton> Button;
	UPROPERTY(Transient) TObjectPtr<UTextBlock> Label;
	UPROPERTY(Transient) TObjectPtr<UBorder> Underline;
	bool bSelected = false; // tabs keep their underline
	void Refresh(const APlayerController* PC) const;
};

/** Top-left split timer (Stage1/2/3 segment rows with deltas, big total below). */
UCLASS()
class CATRUN_API UCatrunSpeedrunTimerWidget : public UUserWidget
{
	GENERATED_BODY()
protected:
	virtual TSharedRef<SWidget> RebuildWidget() override;
	virtual void NativeTick(const FGeometry& Geometry, float DeltaSeconds) override;
private:
	UPROPERTY(Transient) TObjectPtr<UBorder> Plate;
	UPROPERTY(Transient) TArray<TObjectPtr<UBorder>> RowBacks;
	UPROPERTY(Transient) TArray<TObjectPtr<UTextBlock>> RowNames;
	UPROPERTY(Transient) TArray<TObjectPtr<UTextBlock>> RowDeltas;
	UPROPERTY(Transient) TArray<TObjectPtr<UTextBlock>> RowTimes;
	UPROPERTY(Transient) TObjectPtr<UTextBlock> TotalMain;
	UPROPERTY(Transient) TObjectPtr<UTextBlock> TotalFraction;
};

/** Short centered notice in the same ink plate as the gameplay notices. Works on the menu too. */
UCLASS()
class CATRUN_API UCatrunSpeedrunToastWidget : public UUserWidget
{
	GENERATED_BODY()
public:
	void Show(const FText& Text, float Seconds);
protected:
	virtual TSharedRef<SWidget> RebuildWidget() override;
	virtual void NativeTick(const FGeometry& Geometry, float DeltaSeconds) override;
private:
	UPROPERTY(Transient) TObjectPtr<UTextBlock> Text;
	UPROPERTY(Transient) TObjectPtr<UBorder> Plate;
	float Remaining = 0.f;
};

/** Bottom-right skip control, styled like the menu's "오프닝 다시 보기" button. */
UCLASS()
class CATRUN_API UCatrunCutsceneSkipWidget : public UUserWidget
{
	GENERATED_BODY()
public:
	UButton* GetSkipButton() const { return SkipButton; }
protected:
	virtual TSharedRef<SWidget> RebuildWidget() override;
private:
	UPROPERTY(Transient) TObjectPtr<UButton> SkipButton;
};

/** Shared modal frame: scrim, scale-to-fit 1176-wide panel, heading, rules and footer buttons. */
UCLASS(Abstract)
class CATRUN_API UCatrunSpeedrunModalWidget : public UUserWidget
{
	GENERATED_BODY()
public:
	/** Shared Escape preprocessor: the topmost speedrun modal handles Escape before Settings can open. */
	static bool HandleEscapeForWorld(UWorld* World);
protected:
	virtual TSharedRef<SWidget> RebuildWidget() override;
	virtual void NativeTick(const FGeometry& Geometry, float DeltaSeconds) override;
	virtual FReply NativeOnKeyDown(const FGeometry& Geometry, const FKeyEvent& Event) override;
	virtual void BuildContent(UCanvasPanel& Panel) {}
	virtual void OnBack() {}
	virtual float PanelHeight() const { return 600.f; }
	FCatrunSpeedrunTextButton AddTextButton(UCanvasPanel& Panel, FName Name, const FText& Label, FVector2D Position, FVector2D Size,
		int32 FontSize = 26, bool bCentered = true);
	UTextBlock* AddLabel(UCanvasPanel& Panel, FName Name, const FText& Label, FVector2D Position, FVector2D Size, int32 FontSize,
		FLinearColor Color, bool bCentered = true);
	UBorder* AddRule(UCanvasPanel& Panel, FName Name, float Y);
	void FocusWidget(UWidget* Widget);
	UPROPERTY(Transient) TArray<FCatrunSpeedrunTextButton> Buttons;
	UPROPERTY(Transient) TObjectPtr<UTextBlock> Heading;
};

/** Speedrun menu: records (top 20, four tabs) and the two challenge entries. */
UCLASS()
class CATRUN_API UCatrunSpeedrunPanelWidget : public UCatrunSpeedrunModalWidget
{
	GENERATED_BODY()
public:
	static UCatrunSpeedrunPanelWidget* Open(APlayerController* PC, UUserWidget* Menu);
	void Close();
	void RefreshRecords();
	UWidget* GetDefaultFocus() const;
protected:
	virtual void BuildContent(UCanvasPanel& Panel) override;
	virtual void OnBack() override { Close(); }
	virtual float PanelHeight() const override { return 640.f; }
	virtual void NativeDestruct() override;
private:
	UFUNCTION() void StartFull();
	UFUNCTION() void OpenStages();
	UFUNCTION() void BackClicked();
	UFUNCTION() void TabFull();
	UFUNCTION() void TabStage1();
	UFUNCTION() void TabStage2();
	UFUNCTION() void TabStage3();
	void SelectTab(int32 Tab);
	void RestoreMenu();
	UPROPERTY(Transient) TObjectPtr<UScrollBox> Rows;
	UPROPERTY(Transient) TObjectPtr<UHorizontalBox> HeaderRow;
	UPROPERTY(Transient) TObjectPtr<UTextBlock> EmptyText;
	UPROPERTY(Transient) TObjectPtr<UTextBlock> Status;
	TWeakObjectPtr<UUserWidget> Menu;
	ESlateVisibility MenuVisibility = ESlateVisibility::Visible;
	bool bMenuEnabled = true;
	bool bRestored = false;
	int32 SelectedTab = 0;
	int32 TabButtonStart = 0;
	int32 FullButton = 0, StagesButton = 0, BackButton = 0;
};

/** "클리어하셨습니다!" result. In a stage it sits over the paused goal presentation; on the menu, over the panel. */
UCLASS()
class CATRUN_API UCatrunSpeedrunResultWidget : public UCatrunSpeedrunModalWidget
{
	GENERATED_BODY()
public:
	static UCatrunSpeedrunResultWidget* Open(APlayerController* PC, bool bOnMenu);
protected:
	virtual void BuildContent(UCanvasPanel& Panel) override;
	// In a stage the result is the only way on; Escape does nothing there.
	virtual void OnBack() override { if (bOnMenu) BackToMenu(); }
	virtual void NativeDestruct() override;
private:
	UFUNCTION() void Retry();
	UFUNCTION() void BackToMenu();
	bool bOnMenu = false;
	bool bLeaving = false;
};
