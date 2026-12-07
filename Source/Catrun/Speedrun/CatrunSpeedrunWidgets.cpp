#include "Speedrun/CatrunSpeedrunWidgets.h"
#include "Speedrun/CatrunSpeedrunSubsystem.h"
#include "UI/CatrunChapterSelectWidget.h"
#include "UI/CatrunHUDStyle.h"
#include "LevelFlow/CatrunLevelFlow.h"
#include "Blueprint/WidgetBlueprintLibrary.h"
#include "Blueprint/WidgetTree.h"
#include "Brushes/SlateRoundedBoxBrush.h"
#include "Components/Border.h"
#include "Components/Button.h"
#include "Components/ButtonSlot.h"
#include "Components/CanvasPanel.h"
#include "Components/CanvasPanelSlot.h"
#include "Components/HorizontalBox.h"
#include "Components/HorizontalBoxSlot.h"
#include "Components/ScaleBox.h"
#include "Components/ScaleBoxSlot.h"
#include "Components/ScrollBox.h"
#include "Components/SizeBox.h"
#include "Components/TextBlock.h"
#include "Components/VerticalBox.h"
#include "Components/VerticalBoxSlot.h"
#include "Engine/Font.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "Styling/CoreStyle.h"

namespace CatrunSpeedrunStyle
{
	// The chapter selection's authored palette (Scripts/Menu/author_chapter_selection.py), linear values.
	const FLinearColor Ivory(.90f, .79f, .61f, 1.f);
	const FLinearColor Muted(.63f, .59f, .54f, 1.f);
	const FLinearColor Gold(.77f, .53f, .20f, 1.f);
	const FLinearColor Rule(.49f, .32f, .13f, .68f);
	const FLinearColor Scrim(.013f, .012f, .015f, .88f);
	constexpr float PanelWidth = 1176.f;

	FSlateFontInfo Font(int32 Size)
	{
		if (const auto* Face = LoadObject<UFont>(nullptr, TEXT("/Game/Environment/Font/HSBombaram3_0_Regular_Font.HSBombaram3_0_Regular_Font")))
			return FSlateFontInfo(Face, Size, TEXT("Default"));
		return FCoreStyle::GetDefaultFontStyle("Regular", Size);
	}
	FSlateBrush Flat()
	{
		FSlateBrush Brush;
		Brush.DrawAs = ESlateBrushDrawType::Box;
		Brush.Margin = FMargin(0.f);
		return Brush;
	}
	UBorder* Block(UWidgetTree& Tree, FName Name, FLinearColor Color)
	{
		auto* Border = Tree.ConstructWidget<UBorder>(UBorder::StaticClass(), Name);
		Border->SetBrush(Flat());
		Border->SetBrushColor(Color);
		Border->SetPadding(FMargin(0.f));
		Border->SetVisibility(ESlateVisibility::HitTestInvisible);
		return Border;
	}
	UTextBlock* Text(UWidgetTree& Tree, FName Name, const FText& Value, int32 Size, FLinearColor Color, ETextJustify::Type Justify)
	{
		auto* Block = Tree.ConstructWidget<UTextBlock>(UTextBlock::StaticClass(), Name);
		Block->SetText(Value);
		Block->SetFont(Font(Size));
		Block->SetColorAndOpacity(FSlateColor(Color));
		Block->SetJustification(Justify);
		Block->SetVisibility(ESlateVisibility::HitTestInvisible);
		return Block;
	}
	/** Every glyph gets the same advance so running digits do not jitter (this face's digits differ in width). */
	void Monospace(UTextBlock* Block, float Width = .62f)
	{
		FSlateFontInfo Info = Block->GetFont();
		Info.bForceMonospaced = true;
		Info.MonospacedWidth = Width;
		Block->SetFont(Info);
	}
	void Place(UWidget* Widget, UCanvasPanel& Panel, FVector2D Position, FVector2D Size, int32 Z = 0)
	{
		auto* Slot = Panel.AddChildToCanvas(Widget);
		Slot->SetAnchors(FAnchors(0.f, 0.f));
		Slot->SetPosition(Position);
		Slot->SetSize(Size);
		Slot->SetZOrder(Z);
	}
	FText StageName(int32 Index)
	{
		return FText::Format(NSLOCTEXT("CatrunSpeedrun", "StageLabel", "스테이지 {0}"), FText::AsNumber(Index + 1));
	}
	FText Seconds(int32 Ms) { return FText::FromString(UCatrunSpeedrunSubsystem::FormatTime(Ms / 1000.)); }
	FText Korean(int32 Ms)
	{
		const int32 Minutes = Ms / 60000, Secs = Ms / 1000 % 60, Centis = Ms / 10 % 100;
		return FText::FromString(FString::Printf(TEXT("%d분 %02d.%02d초"), Minutes, Secs, Centis));
	}
	FText Date(const FDateTime& Utc)
	{
		const FDateTime Local = Utc + (FDateTime::Now() - FDateTime::UtcNow());
		return FText::FromString(Local.ToString(TEXT("%Y.%m.%d %H:%M")));
	}
	FLinearColor DeltaColor(int32 DeltaMs) { return DeltaMs <= 0 ? CatrunHUDStyle::Sage : CatrunHUDStyle::Urgent; }
}
using namespace CatrunSpeedrunStyle;

void FCatrunSpeedrunTextButton::Refresh(const APlayerController* PC) const
{
	if (!Button || !Underline) return;
	const bool bActive = Button->GetIsEnabled() && (Button->IsHovered() || (PC && Button->HasUserFocus(const_cast<APlayerController*>(PC))));
	const ESlateVisibility Wanted = bSelected || bActive ? ESlateVisibility::HitTestInvisible : ESlateVisibility::Hidden;
	if (Underline->GetVisibility() != Wanted) Underline->SetVisibility(Wanted);
	if (Label) Label->SetRenderOpacity(Button->GetIsEnabled() ? 1.f : .46f);
}

// ---------------------------------------------------------------- Timer

TSharedRef<SWidget> UCatrunSpeedrunTimerWidget::RebuildWidget()
{
	if (WidgetTree && !WidgetTree->RootWidget)
	{
		auto* Root = WidgetTree->ConstructWidget<UCanvasPanel>(UCanvasPanel::StaticClass(), TEXT("SpeedrunTimerRoot"));
		WidgetTree->RootWidget = Root;
		Plate = WidgetTree->ConstructWidget<UBorder>(UBorder::StaticClass(), TEXT("SpeedrunTimerPlate"));
		// The gameplay card's ink plate; this face is bottom-heavy, so the top padding is larger.
		Plate->SetBrush(FSlateRoundedBoxBrush(CatrunHUDStyle::Ink.CopyWithNewOpacity(.82f), 4.f));
		Plate->SetPadding(FMargin(14.f, 12.f, 14.f, 2.f));
		Plate->SetVisibility(ESlateVisibility::HitTestInvisible);
		auto* Width = WidgetTree->ConstructWidget<USizeBox>();
		Width->SetWidthOverride(384.f);
		auto* Box = WidgetTree->ConstructWidget<UVerticalBox>();
		Width->AddChild(Box);
		Plate->AddChild(Width);
		auto* PlateSlot = Root->AddChildToCanvas(Plate);
		PlateSlot->SetAnchors(FAnchors(0.f, 0.f));
		PlateSlot->SetPosition(FVector2D(24.f, 24.f));
		PlateSlot->SetAutoSize(true);
		for (int32 Index = 0; Index < 3; ++Index)
		{
			auto* Back = Block(*WidgetTree, NAME_None, FLinearColor::Transparent);
			Back->SetPadding(FMargin(6.f, 7.f, 6.f, 0.f));
			auto* Row = WidgetTree->ConstructWidget<UHorizontalBox>();
			Back->AddChild(Row);
			auto* Name = Text(*WidgetTree, NAME_None, StageName(Index), 21, CatrunHUDStyle::Text, ETextJustify::Left);
			Row->AddChildToHorizontalBox(Name)->SetSize(FSlateChildSize(ESlateSizeRule::Fill));
			auto AddFixed = [&](float W, int32 Size, FLinearColor Color, float Gap)
			{
				auto* Fixed = WidgetTree->ConstructWidget<USizeBox>();
				Fixed->SetWidthOverride(W);
				auto* Label = Text(*WidgetTree, NAME_None, FText::GetEmpty(), Size, Color, ETextJustify::Right);
				Monospace(Label);
				Fixed->AddChild(Label);
				auto* FixedSlot = Row->AddChildToHorizontalBox(Fixed);
				FixedSlot->SetVerticalAlignment(VAlign_Center);
				FixedSlot->SetPadding(FMargin(Gap, 0.f, 0.f, 0.f));
				return Label;
			};
			RowDeltas.Add(AddFixed(96.f, 19, CatrunHUDStyle::Sage, 8.f));
			RowTimes.Add(AddFixed(122.f, 21, CatrunHUDStyle::Parchment, 14.f));
			RowNames.Add(Name);
			RowBacks.Add(Back);
			Box->AddChildToVerticalBox(Back)->SetPadding(FMargin(0.f, 1.f));
		}
		auto* Divider = Block(*WidgetTree, TEXT("SpeedrunTimerRule"), CatrunHUDStyle::Rim);
		auto* DividerHeight = WidgetTree->ConstructWidget<USizeBox>();
		DividerHeight->SetHeightOverride(1.f);
		DividerHeight->AddChild(Divider);
		Box->AddChildToVerticalBox(DividerHeight)->SetPadding(FMargin(0.f, 6.f, 0.f, 0.f));
		auto* Total = WidgetTree->ConstructWidget<UHorizontalBox>();
		TotalMain = Text(*WidgetTree, TEXT("SpeedrunTotal"), FText::GetEmpty(), 50, CatrunHUDStyle::Text, ETextJustify::Right);
		TotalFraction = Text(*WidgetTree, TEXT("SpeedrunTotalFraction"), FText::GetEmpty(), 30, CatrunHUDStyle::Text, ETextJustify::Left);
		Monospace(TotalMain);
		Monospace(TotalFraction);
		Total->AddChildToHorizontalBox(TotalMain)->SetVerticalAlignment(VAlign_Bottom);
		auto* FractionSlot = Total->AddChildToHorizontalBox(TotalFraction);
		FractionSlot->SetVerticalAlignment(VAlign_Bottom);
		FractionSlot->SetPadding(FMargin(0.f, 0.f, 0.f, 5.f));
		Box->AddChildToVerticalBox(Total)->SetHorizontalAlignment(HAlign_Right);
	}
	SetVisibility(ESlateVisibility::HitTestInvisible);
	return Super::RebuildWidget();
}

void UCatrunSpeedrunTimerWidget::NativeTick(const FGeometry& Geometry, float DeltaSeconds)
{
	Super::NativeTick(Geometry, DeltaSeconds);
	const auto* Speedrun = UCatrunSpeedrunSubsystem::Get(this);
	if (!Speedrun || !Speedrun->IsActive() || RowTimes.Num() < 3) return;
	const int32 First = Speedrun->GetFirstStage(), Last = Speedrun->GetLastStage(), Current = Speedrun->GetRunStage();
	const bool bFull = Speedrun->GetMode() == ECatrunSpeedrunMode::FullRun;
	int32 LiveDeltaMs = 0;
	bool bCompare = bFull ? Speedrun->GetCompareFullTotalMs() > 0 : Speedrun->GetCompareStageMs(Current) > 0;
	for (int32 Index = 0; Index < 3; ++Index)
	{
		const bool bShown = Index >= First && Index <= Last;
		RowBacks[Index]->SetVisibility(bShown ? ESlateVisibility::HitTestInvisible : ESlateVisibility::Collapsed);
		if (!bShown) continue;
		const bool bDone = Speedrun->IsSegmentDone(Index);
		const bool bReached = bDone || Index == Current;
		const double Seconds = Speedrun->GetSegmentSeconds(Index);
		const int32 Ms = FMath::RoundToInt32(Seconds * 1000.);
		RowBacks[Index]->SetBrushColor(Index == Current && !bDone ? CatrunHUDStyle::Brass.CopyWithNewOpacity(.22f) : FLinearColor::Transparent);
		RowNames[Index]->SetColorAndOpacity(FSlateColor(bReached ? CatrunHUDStyle::Text : CatrunHUDStyle::Rim));
		RowTimes[Index]->SetText(bReached ? FText::FromString(UCatrunSpeedrunSubsystem::FormatTime(Seconds)) : FText::FromString(TEXT("-")));
		// Each segment compares with the stage's best time from any challenge (single stage or full run).
		const int32 Best = Speedrun->GetCompareStageMs(Index);
		FText Delta;
		if (Best > 0 && (bDone || (Index == Current && Ms > Best)))
		{
			Delta = FText::FromString(UCatrunSpeedrunSubsystem::FormatDelta((Ms - Best) / 1000.));
			RowDeltas[Index]->SetColorAndOpacity(FSlateColor(DeltaColor(Ms - Best)));
		}
		else if (bDone) Delta = FText::FromString(TEXT("-"));
		RowDeltas[Index]->SetText(Delta);
		// The big total's colour follows the personal-best run (full) or the stage best (single).
		const int32 Reference = bFull ? Speedrun->GetCompareFullSegmentMs(Index) : Best;
		if (Reference > 0 && bReached) LiveDeltaMs += bDone ? Ms - Reference : FMath::Max(0, Ms - Reference);
	}
	const int32 TotalMs = FMath::RoundToInt32(Speedrun->GetTotalSeconds() * 1000.);
	const FString Full = UCatrunSpeedrunSubsystem::FormatTime(TotalMs / 1000.);
	int32 Dot = INDEX_NONE;
	Full.FindLastChar(TEXT('.'), Dot);
	TotalMain->SetText(FText::FromString(Dot == INDEX_NONE ? Full : Full.Left(Dot)));
	TotalFraction->SetText(FText::FromString(Dot == INDEX_NONE ? FString() : Full.Mid(Dot)));
	const FLinearColor TotalColor = !bCompare ? CatrunHUDStyle::Text : DeltaColor(LiveDeltaMs);
	TotalMain->SetColorAndOpacity(FSlateColor(TotalColor));
	TotalFraction->SetColorAndOpacity(FSlateColor(TotalColor));
}

// ---------------------------------------------------------------- Toast

TSharedRef<SWidget> UCatrunSpeedrunToastWidget::RebuildWidget()
{
	if (WidgetTree && !WidgetTree->RootWidget)
	{
		auto* Root = WidgetTree->ConstructWidget<UCanvasPanel>(UCanvasPanel::StaticClass(), TEXT("SpeedrunToastRoot"));
		WidgetTree->RootWidget = Root;
		Text = CatrunSpeedrunStyle::Text(*WidgetTree, TEXT("SpeedrunToastText"), FText::GetEmpty(), 28, CatrunHUDStyle::Text, ETextJustify::Center);
		Text->SetShadowOffset(FVector2D(1.f, 1.5f));
		Text->SetShadowColorAndOpacity(FLinearColor(0.f, 0.f, 0.f, .8f));
		// Same plate as UCatrunNoticeWidget.
		Plate = WidgetTree->ConstructWidget<UBorder>(UBorder::StaticClass(), TEXT("SpeedrunToastPlate"));
		Plate->SetBrush(FSlateRoundedBoxBrush(CatrunHUDStyle::Ink.CopyWithNewOpacity(.62f), 4.f));
		Plate->SetPadding(FMargin(26.f, 19.f, 26.f, 0.f));
		Plate->SetContent(Text);
		Plate->SetVisibility(ESlateVisibility::HitTestInvisible);
		auto* PlateSlot = Root->AddChildToCanvas(Plate);
		PlateSlot->SetAnchors(FAnchors(.5f, .16f));
		PlateSlot->SetAlignment(FVector2D(.5f, .5f));
		PlateSlot->SetAutoSize(true);
	}
	SetVisibility(ESlateVisibility::HitTestInvisible);
	return Super::RebuildWidget();
}

void UCatrunSpeedrunToastWidget::Show(const FText& Value, float Seconds)
{
	TakeWidget();
	Text->SetText(Value);
	Remaining = FMath::Max(.5f, Seconds);
	SetRenderOpacity(1.f);
	SetVisibility(ESlateVisibility::HitTestInvisible);
}

void UCatrunSpeedrunToastWidget::NativeTick(const FGeometry& Geometry, float DeltaSeconds)
{
	Super::NativeTick(Geometry, DeltaSeconds);
	if (Remaining <= 0.f) return;
	Remaining -= DeltaSeconds;
	SetRenderOpacity(FMath::Clamp(Remaining / .4f, 0.f, 1.f));
	if (Remaining <= 0.f) SetVisibility(ESlateVisibility::Collapsed);
}

// ---------------------------------------------------------------- Skip

TSharedRef<SWidget> UCatrunCutsceneSkipWidget::RebuildWidget()
{
	if (WidgetTree && !WidgetTree->RootWidget)
	{
		// Same control as UCatrunOpeningReplayWidget ("오프닝 다시 보기"): bottom right, 180x38.
		auto* Canvas = WidgetTree->ConstructWidget<UCanvasPanel>(UCanvasPanel::StaticClass(), TEXT("SkipCanvas"));
		WidgetTree->RootWidget = Canvas;
		SkipButton = WidgetTree->ConstructWidget<UButton>(UButton::StaticClass(), TEXT("SkipCutscene"));
		SkipButton->SetCursor(EMouseCursor::Hand);
		SkipButton->SetBackgroundColor(FLinearColor(.08f, .09f, .12f, .55f));
		if (auto* Focusable = CastField<FBoolProperty>(UButton::StaticClass()->FindPropertyByName(TEXT("IsFocusable")))) Focusable->SetPropertyValue_InContainer(SkipButton, false);
		auto* Label = WidgetTree->ConstructWidget<UTextBlock>(UTextBlock::StaticClass(), TEXT("SkipLabel"));
		Label->SetText(NSLOCTEXT("CatrunSpeedrun", "SkipCutscene", "건너뛰기  Space"));
		FSlateFontInfo LabelFont = Label->GetFont();
		LabelFont.Size = 16;
		Label->SetFont(LabelFont);
		Label->SetColorAndOpacity(FSlateColor(FLinearColor(.92f, .94f, .96f, 1.f)));
		Label->SetJustification(ETextJustify::Center);
		SkipButton->AddChild(Label);
		auto* SkipSlot = Canvas->AddChildToCanvas(SkipButton);
		SkipSlot->SetAnchors(FAnchors(1.f, 1.f));
		SkipSlot->SetAlignment(FVector2D(1.f, 1.f));
		SkipSlot->SetPosition(FVector2D(-24.f, -24.f));
		SkipSlot->SetSize(FVector2D(180.f, 38.f));
	}
	SetVisibility(ESlateVisibility::SelfHitTestInvisible);
	return Super::RebuildWidget();
}

// ---------------------------------------------------------------- Modal frame

bool UCatrunSpeedrunModalWidget::HandleEscapeForWorld(UWorld* World)
{
	if (!World) return false;
	TArray<UUserWidget*> Found;
	UWidgetBlueprintLibrary::GetAllWidgetsOfClass(World, Found, UCatrunSpeedrunResultWidget::StaticClass(), true);
	if (Found.IsEmpty()) UWidgetBlueprintLibrary::GetAllWidgetsOfClass(World, Found, UCatrunSpeedrunPanelWidget::StaticClass(), true);
	for (UUserWidget* Widget : Found)
		if (auto* Modal = Cast<UCatrunSpeedrunModalWidget>(Widget); Modal && Modal->GetWorld() == World && Modal->IsInViewport())
		{
			Modal->OnBack();
			return true;
		}
	return false;
}

TSharedRef<SWidget> UCatrunSpeedrunModalWidget::RebuildWidget()
{
	if (WidgetTree && !WidgetTree->RootWidget)
	{
		auto* Root = WidgetTree->ConstructWidget<UCanvasPanel>(UCanvasPanel::StaticClass(), TEXT("SpeedrunCanvas"));
		WidgetTree->RootWidget = Root;
		auto* ScrimBlock = Block(*WidgetTree, TEXT("SpeedrunScrim"), CatrunSpeedrunStyle::Scrim);
		ScrimBlock->SetVisibility(ESlateVisibility::Visible); // blocks clicks to the menu below
		auto* ScrimSlot = Root->AddChildToCanvas(ScrimBlock);
		ScrimSlot->SetAnchors(FAnchors(0.f, 0.f, 1.f, 1.f));
		ScrimSlot->SetOffsets(FMargin(0.f));
		auto* Fit = WidgetTree->ConstructWidget<UScaleBox>(UScaleBox::StaticClass(), TEXT("SpeedrunViewportFit"));
		Fit->SetStretch(EStretch::ScaleToFit);
		Fit->SetStretchDirection(EStretchDirection::DownOnly);
		auto* FitSlot = Root->AddChildToCanvas(Fit);
		FitSlot->SetAnchors(FAnchors(.04f, .04f, .96f, .96f));
		FitSlot->SetOffsets(FMargin(0.f));
		FitSlot->SetZOrder(1);
		auto* Bounds = WidgetTree->ConstructWidget<USizeBox>(USizeBox::StaticClass(), TEXT("SpeedrunPanelBounds"));
		Bounds->SetWidthOverride(PanelWidth);
		Bounds->SetHeightOverride(PanelHeight());
		if (auto* BoundsSlot = Cast<UScaleBoxSlot>(Fit->AddChild(Bounds)))
		{
			BoundsSlot->SetHorizontalAlignment(HAlign_Center);
			BoundsSlot->SetVerticalAlignment(VAlign_Center);
		}
		auto* Panel = WidgetTree->ConstructWidget<UCanvasPanel>(UCanvasPanel::StaticClass(), TEXT("SpeedrunPanel"));
		Bounds->AddChild(Panel);
		Heading = AddLabel(*Panel, TEXT("SpeedrunHeading"), FText::GetEmpty(), FVector2D(24.f, 0.f), FVector2D(1128.f, 57.f), 40, Ivory);
		AddRule(*Panel, TEXT("SpeedrunHeadingRule"), 69.f);
		BuildContent(*Panel);
	}
	SetIsFocusable(true);
	return Super::RebuildWidget();
}

UTextBlock* UCatrunSpeedrunModalWidget::AddLabel(UCanvasPanel& Panel, FName Name, const FText& Label, FVector2D Position, FVector2D Size,
	int32 FontSize, FLinearColor Color, bool bCentered)
{
	auto* Block = CatrunSpeedrunStyle::Text(*WidgetTree, Name, Label, FontSize, Color, bCentered ? ETextJustify::Center : ETextJustify::Left);
	Place(Block, Panel, Position, Size, 1);
	return Block;
}

UBorder* UCatrunSpeedrunModalWidget::AddRule(UCanvasPanel& Panel, FName Name, float Y)
{
	auto* Line = Block(*WidgetTree, Name, CatrunSpeedrunStyle::Rule);
	Place(Line, Panel, FVector2D(24.f, Y), FVector2D(1128.f, 1.f));
	return Line;
}

FCatrunSpeedrunTextButton UCatrunSpeedrunModalWidget::AddTextButton(UCanvasPanel& Panel, FName Name, const FText& Label,
	FVector2D Position, FVector2D Size, int32 FontSize, bool bCentered)
{
	FCatrunSpeedrunTextButton Entry;
	Entry.Button = WidgetTree->ConstructWidget<UButton>(UButton::StaticClass(), Name);
	FButtonStyle Style = Entry.Button->GetStyle();
	FSlateBrush None;
	None.DrawAs = ESlateBrushDrawType::NoDrawType;
	Style.SetNormal(None).SetHovered(None).SetPressed(None).SetDisabled(None);
	Style.SetNormalPadding(FMargin(0.f)).SetPressedPadding(FMargin(0.f));
	Entry.Button->SetStyle(Style);
	Entry.Button->SetCursor(EMouseCursor::Hand);
	auto* Content = WidgetTree->ConstructWidget<UVerticalBox>();
	Entry.Label = CatrunSpeedrunStyle::Text(*WidgetTree, NAME_None, Label, FontSize, Ivory, bCentered ? ETextJustify::Center : ETextJustify::Left);
	Content->AddChildToVerticalBox(Entry.Label);
	Entry.Underline = Block(*WidgetTree, NAME_None, Gold);
	auto* Height = WidgetTree->ConstructWidget<USizeBox>();
	Height->SetHeightOverride(1.f);
	Height->AddChild(Entry.Underline);
	Content->AddChildToVerticalBox(Height)->SetHorizontalAlignment(HAlign_Fill);
	Entry.Underline->SetVisibility(ESlateVisibility::Hidden);
	if (auto* LabelSlot = Cast<UButtonSlot>(Entry.Button->AddChild(Content)))
	{
		LabelSlot->SetHorizontalAlignment(bCentered ? HAlign_Center : HAlign_Left);
		LabelSlot->SetVerticalAlignment(VAlign_Center);
		LabelSlot->SetPadding(FMargin(0.f));
	}
	Place(Entry.Button, Panel, Position, Size, 2);
	Buttons.Add(Entry);
	return Entry;
}

void UCatrunSpeedrunModalWidget::FocusWidget(UWidget* Widget)
{
	if (auto* PC = GetOwningPlayer(); PC && Widget) Widget->SetUserFocus(PC);
}

void UCatrunSpeedrunModalWidget::NativeTick(const FGeometry& Geometry, float DeltaSeconds)
{
	Super::NativeTick(Geometry, DeltaSeconds);
	const auto* PC = GetOwningPlayer();
	for (const auto& Entry : Buttons) Entry.Refresh(PC);
}

FReply UCatrunSpeedrunModalWidget::NativeOnKeyDown(const FGeometry& Geometry, const FKeyEvent& Event)
{
	if (Event.GetKey() == EKeys::Escape || Event.GetKey() == EKeys::Gamepad_FaceButton_Right)
	{
		OnBack();
		return FReply::Handled();
	}
	return Super::NativeOnKeyDown(Geometry, Event);
}

// ---------------------------------------------------------------- Panel

UCatrunSpeedrunPanelWidget* UCatrunSpeedrunPanelWidget::Open(APlayerController* PC, UUserWidget* Menu)
{
	if (!PC || !PC->IsLocalController()) return nullptr;
	TArray<UUserWidget*> Existing;
	UWidgetBlueprintLibrary::GetAllWidgetsOfClass(PC, Existing, StaticClass(), true);
	for (UUserWidget* Widget : Existing) if (Widget->GetWorld() == PC->GetWorld()) return Cast<UCatrunSpeedrunPanelWidget>(Widget);
	auto* Panel = CreateWidget<UCatrunSpeedrunPanelWidget>(PC, StaticClass());
	if (!Panel) return nullptr;
	Panel->Menu = Menu;
	if (Menu)
	{
		Panel->MenuVisibility = Menu->GetVisibility();
		Panel->bMenuEnabled = Menu->GetIsEnabled();
		Menu->SetIsEnabled(false);
		Menu->SetVisibility(ESlateVisibility::Hidden);
	}
	Panel->AddToViewport(115);
	Panel->FocusWidget(Panel->GetDefaultFocus());
	return Panel;
}

UWidget* UCatrunSpeedrunPanelWidget::GetDefaultFocus() const
{
	return Buttons.IsValidIndex(FullButton) ? Buttons[FullButton].Button.Get() : nullptr;
}

void UCatrunSpeedrunPanelWidget::BuildContent(UCanvasPanel& Panel)
{
	Heading->SetText(NSLOCTEXT("CatrunSpeedrun", "PanelHeading", "스피드런 도전"));
	Heading->SetJustification(ETextJustify::Left); // like the chapter selection's heading
	TabButtonStart = Buttons.Num();
	const FText Tabs[] = {
		NSLOCTEXT("CatrunSpeedrun", "TabFull", "전체 도전"), StageName(0), StageName(1), StageName(2) };
	for (int32 Index = 0; Index < 4; ++Index)
		AddTextButton(Panel, FName(*FString::Printf(TEXT("SpeedrunTab%d"), Index)), Tabs[Index],
			FVector2D(24.f + Index * 212.f, 82.f), FVector2D(200.f, 40.f), 24);
	Buttons[TabButtonStart + 0].Button->OnClicked.AddDynamic(this, &ThisClass::TabFull);
	Buttons[TabButtonStart + 1].Button->OnClicked.AddDynamic(this, &ThisClass::TabStage1);
	Buttons[TabButtonStart + 2].Button->OnClicked.AddDynamic(this, &ThisClass::TabStage2);
	Buttons[TabButtonStart + 3].Button->OnClicked.AddDynamic(this, &ThisClass::TabStage3);
	HeaderRow = WidgetTree->ConstructWidget<UHorizontalBox>(UHorizontalBox::StaticClass(), TEXT("SpeedrunHeader"));
	Place(HeaderRow, Panel, FVector2D(24.f, 136.f), FVector2D(1128.f, 30.f));
	AddRule(Panel, TEXT("SpeedrunTableRule"), 170.f);
	Rows = WidgetTree->ConstructWidget<UScrollBox>(UScrollBox::StaticClass(), TEXT("SpeedrunRows"));
	Place(Rows, Panel, FVector2D(24.f, 178.f), FVector2D(1128.f, 352.f));
	EmptyText = AddLabel(Panel, TEXT("SpeedrunEmpty"), NSLOCTEXT("CatrunSpeedrun", "NoRecords", "아직 기록이 없습니다."),
		FVector2D(24.f, 320.f), FVector2D(1128.f, 40.f), 22, Muted);
	AddRule(Panel, TEXT("SpeedrunFooterRule"), 541.f);
	BackButton = Buttons.Num();
	AddTextButton(Panel, TEXT("SpeedrunBack"), NSLOCTEXT("CatrunSpeedrun", "Back", "뒤로"), FVector2D(24.f, 553.f), FVector2D(106.f, 42.f), 26, false);
	FullButton = Buttons.Num();
	AddTextButton(Panel, TEXT("SpeedrunStartFull"), NSLOCTEXT("CatrunSpeedrun", "StartFull", "처음부터 도전하기"),
		FVector2D(420.f, 553.f), FVector2D(340.f, 42.f));
	StagesButton = Buttons.Num();
	AddTextButton(Panel, TEXT("SpeedrunStages"), NSLOCTEXT("CatrunSpeedrun", "StartStages", "스테이지마다 도전해보기"),
		FVector2D(772.f, 553.f), FVector2D(380.f, 42.f));
	Status = AddLabel(Panel, TEXT("SpeedrunStatus"), FText::GetEmpty(), FVector2D(24.f, 602.f), FVector2D(1128.f, 32.f), 20, Muted);
	Buttons[BackButton].Button->OnClicked.AddDynamic(this, &ThisClass::BackClicked);
	Buttons[FullButton].Button->OnClicked.AddDynamic(this, &ThisClass::StartFull);
	Buttons[StagesButton].Button->OnClicked.AddDynamic(this, &ThisClass::OpenStages);
	SelectTab(0);
}

void UCatrunSpeedrunPanelWidget::TabFull() { SelectTab(0); }
void UCatrunSpeedrunPanelWidget::TabStage1() { SelectTab(1); }
void UCatrunSpeedrunPanelWidget::TabStage2() { SelectTab(2); }
void UCatrunSpeedrunPanelWidget::TabStage3() { SelectTab(3); }

void UCatrunSpeedrunPanelWidget::SelectTab(int32 Tab)
{
	SelectedTab = FMath::Clamp(Tab, 0, 3);
	for (int32 Index = 0; Index < 4; ++Index)
	{
		auto& Entry = Buttons[TabButtonStart + Index];
		Entry.bSelected = Index == SelectedTab;
		Entry.Label->SetColorAndOpacity(FSlateColor(Entry.bSelected ? Ivory : Muted));
	}
	RefreshRecords();
}

void UCatrunSpeedrunPanelWidget::RefreshRecords()
{
	auto* Speedrun = UCatrunSpeedrunSubsystem::Get(this);
	if (!Speedrun || !Rows || !HeaderRow) return;
	const auto* Save = Speedrun->GetRecords();
	const bool bFull = SelectedTab == 0;
	const TArray<float> Widths = bFull ? TArray<float>{90.f, 200.f, 180.f, 180.f, 180.f, 298.f} : TArray<float>{90.f, 240.f, 400.f, 398.f};
	auto AddCells = [&](UHorizontalBox* Row, const TArray<FText>& Cells, int32 Size, FLinearColor Color, bool bHeader)
	{
		for (int32 Index = 0; Index < Cells.Num() && Index < Widths.Num(); ++Index)
		{
			auto* Cell = WidgetTree->ConstructWidget<USizeBox>();
			Cell->SetWidthOverride(Widths[Index]);
			Cell->SetHeightOverride(bHeader ? 30.f : 36.f);
			auto* Label = CatrunSpeedrunStyle::Text(*WidgetTree, NAME_None, Cells[Index], Size, Color,
				Index == 0 ? ETextJustify::Center : ETextJustify::Left);
			Cell->AddChild(Label);
			Row->AddChildToHorizontalBox(Cell)->SetVerticalAlignment(VAlign_Center);
		}
	};
	HeaderRow->ClearChildren();
	if (bFull)
		AddCells(HeaderRow, {NSLOCTEXT("CatrunSpeedrun", "ColRank", "순위"), NSLOCTEXT("CatrunSpeedrun", "ColTotal", "전체 기록"),
			StageName(0), StageName(1), StageName(2), NSLOCTEXT("CatrunSpeedrun", "ColDate", "날짜")}, 19, Muted, true);
	else
		AddCells(HeaderRow, {NSLOCTEXT("CatrunSpeedrun", "ColRank", "순위"), NSLOCTEXT("CatrunSpeedrun", "ColTime", "기록"),
			NSLOCTEXT("CatrunSpeedrun", "ColSource", "도전 방식"), NSLOCTEXT("CatrunSpeedrun", "ColDate", "날짜")}, 19, Muted, true);
	Rows->ClearChildren();
	int32 Count = 0;
	if (bFull)
	{
		for (const auto& Run : Save->FullRuns)
		{
			auto* Row = WidgetTree->ConstructWidget<UHorizontalBox>();
			TArray<FText> Cells = {FText::AsNumber(Count + 1), Seconds(Run.TotalMs)};
			for (int32 Index = 0; Index < 3; ++Index) Cells.Add(Run.SegmentMs.IsValidIndex(Index) ? Seconds(Run.SegmentMs[Index]) : FText::GetEmpty());
			Cells.Add(Date(Run.DateUtc));
			AddCells(Row, Cells, 22, Count == 0 ? Gold : Ivory, false);
			Rows->AddChild(Row);
			++Count;
		}
	}
	else if (Save->Stages.IsValidIndex(SelectedTab - 1))
	{
		for (const auto& Record : Save->Stages[SelectedTab - 1].Records)
		{
			auto* Row = WidgetTree->ConstructWidget<UHorizontalBox>();
			AddCells(Row, {FText::AsNumber(Count + 1), Seconds(Record.Ms), Record.bFromFullRun
				? NSLOCTEXT("CatrunSpeedrun", "FromFull", "전체 도전 중") : NSLOCTEXT("CatrunSpeedrun", "FromStage", "스테이지 도전"),
				Date(Record.DateUtc)}, 22, Count == 0 ? Gold : Ivory, false);
			Rows->AddChild(Row);
			++Count;
		}
	}
	EmptyText->SetVisibility(Count ? ESlateVisibility::Collapsed : ESlateVisibility::HitTestInvisible);
}

void UCatrunSpeedrunPanelWidget::StartFull()
{
	auto* Speedrun = UCatrunSpeedrunSubsystem::Get(this);
	if (!Speedrun || !Speedrun->StartFullRun(this))
		Status->SetText(NSLOCTEXT("CatrunSpeedrun", "StartFailed", "지금은 시작할 수 없습니다. 잠시 후 다시 시도하세요."));
}

void UCatrunSpeedrunPanelWidget::OpenStages()
{
	UCatrunChapterSelectWidget::OpenSpeedrunSelection(GetOwningPlayer(), this, Buttons[StagesButton].Button);
}

void UCatrunSpeedrunPanelWidget::BackClicked() { Close(); }

void UCatrunSpeedrunPanelWidget::RestoreMenu()
{
	if (bRestored) return;
	bRestored = true;
	if (auto* Source = Menu.Get())
	{
		Source->SetVisibility(MenuVisibility);
		Source->SetIsEnabled(bMenuEnabled);
		if (auto* Button = Source->GetWidgetFromName(TEXT("SpeedrunButton")); Button && GetOwningPlayer())
			Button->SetUserFocus(GetOwningPlayer());
	}
}

void UCatrunSpeedrunPanelWidget::Close()
{
	RestoreMenu();
	RemoveFromParent();
}

void UCatrunSpeedrunPanelWidget::NativeDestruct()
{
	RestoreMenu();
	Super::NativeDestruct();
}

// ---------------------------------------------------------------- Result

UCatrunSpeedrunResultWidget* UCatrunSpeedrunResultWidget::Open(APlayerController* PC, bool bOnMenu)
{
	if (!PC || !PC->IsLocalController()) return nullptr;
	auto* Result = CreateWidget<UCatrunSpeedrunResultWidget>(PC, StaticClass());
	if (!Result) return nullptr;
	Result->bOnMenu = bOnMenu;
	if (bOnMenu)
	{
		// One modal at a time: the records panel waits behind the result.
		TArray<UUserWidget*> Panels;
		UWidgetBlueprintLibrary::GetAllWidgetsOfClass(PC, Panels, UCatrunSpeedrunPanelWidget::StaticClass(), true);
		for (UUserWidget* Panel : Panels) Panel->SetVisibility(ESlateVisibility::Hidden);
	}
	// In a stage the result covers the goal cutscene and its letterbox (1000); Settings (2000) stays above.
	Result->AddToViewport(bOnMenu ? 125 : 1500);
	FInputModeUIOnly Mode;
	Mode.SetWidgetToFocus(Result->TakeWidget());
	Mode.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);
	PC->SetInputMode(Mode);
	PC->SetShowMouseCursor(true);
	if (Result->Buttons.Num()) Result->FocusWidget(Result->Buttons[0].Button);
	return Result;
}

void UCatrunSpeedrunResultWidget::BuildContent(UCanvasPanel& Panel)
{
	Heading->SetText(NSLOCTEXT("CatrunSpeedrun", "ResultHeading", "클리어하셨습니다!"));
	const auto* Speedrun = UCatrunSpeedrunSubsystem::Get(this);
	const FCatrunSpeedrunResult Result = Speedrun ? Speedrun->GetLastResult() : FCatrunSpeedrunResult();
	const bool bFull = Result.Mode == ECatrunSpeedrunMode::FullRun;
	float Y = 96.f;
	AddLabel(Panel, TEXT("ResultTime"), FText::Format(NSLOCTEXT("CatrunSpeedrun", "ResultTime", "도전 시간은 {0}입니다."), Korean(Result.TotalMs)),
		FVector2D(24.f, Y), FVector2D(1128.f, 48.f), 34, Ivory);
	Y += 58.f;
	auto DeltaLine = [&](int32 Previous, int32 Ms) -> TPair<FText, FLinearColor>
	{
		if (Previous <= 0) return {NSLOCTEXT("CatrunSpeedrun", "FirstRecord", "첫 기록입니다."), Muted};
		return {FText::FromString(UCatrunSpeedrunSubsystem::FormatDelta((Ms - Previous) / 1000.)), DeltaColor(Ms - Previous)};
	};
	{
		const auto Line = DeltaLine(Result.PreviousBestTotalMs, Result.TotalMs);
		const FText Text = Result.PreviousBestTotalMs > 0
			? FText::Format(NSLOCTEXT("CatrunSpeedrun", "ResultDelta", "최고 기록 대비 {0}"), Line.Key) : Line.Key;
		AddLabel(Panel, TEXT("ResultDelta"), Text, FVector2D(24.f, Y), FVector2D(1128.f, 36.f), 24, Line.Value);
		Y += 42.f;
	}
	if (Result.bNewBest && Result.PreviousBestTotalMs > 0)
	{
		AddLabel(Panel, TEXT("ResultBest"), bFull ? NSLOCTEXT("CatrunSpeedrun", "NewFullBest", "전체 도전 최고 기록을 갱신했습니다!")
			: NSLOCTEXT("CatrunSpeedrun", "NewStageBest", "스테이지 최단 기록을 갱신했습니다!"),
			FVector2D(24.f, Y), FVector2D(1128.f, 36.f), 24, Gold);
		Y += 42.f;
	}
	if (bFull)
	{
		Y += 12.f;
		AddRule(Panel, TEXT("ResultSplitRule"), Y);
		Y += 14.f;
		for (int32 Index = 0; Index < 3; ++Index)
		{
			const int32 Ms = Result.SegmentMs[Index];
			AddLabel(Panel, NAME_None, StageName(Index), FVector2D(180.f, Y), FVector2D(220.f, 36.f), 24, Ivory, false);
			AddLabel(Panel, NAME_None, Seconds(Ms), FVector2D(400.f, Y), FVector2D(200.f, 36.f), 24, Ivory, false);
			const auto Line = DeltaLine(Result.PreviousBestStageMs[Index], Ms);
			AddLabel(Panel, NAME_None, Result.PreviousBestStageMs[Index] > 0 ? Line.Key : FText::FromString(TEXT("-")),
				FVector2D(600.f, Y), FVector2D(160.f, 36.f), 22, Line.Value, false);
			if (Result.bNewStageBest[Index])
				AddLabel(Panel, NAME_None, NSLOCTEXT("CatrunSpeedrun", "StageBestMark", "스테이지 최단 기록 갱신!"),
					FVector2D(760.f, Y), FVector2D(300.f, 36.f), 22, Gold, false);
			Y += 42.f;
		}
	}
	if (Result.Rank != INDEX_NONE)
		AddLabel(Panel, TEXT("ResultRank"), FText::Format(NSLOCTEXT("CatrunSpeedrun", "ResultRank", "기록표 {0}위"), FText::AsNumber(Result.Rank + 1)),
			FVector2D(24.f, 490.f), FVector2D(1128.f, 34.f), 21, Muted);
	AddRule(Panel, TEXT("ResultFooterRule"), 541.f);
	AddTextButton(Panel, TEXT("ResultRetry"), NSLOCTEXT("CatrunSpeedrun", "Retry", "다시하기"), FVector2D(300.f, 553.f), FVector2D(240.f, 42.f));
	AddTextButton(Panel, TEXT("ResultMenu"), NSLOCTEXT("CatrunSpeedrun", "BackToMenu", "메뉴로 돌아가기"), FVector2D(636.f, 553.f), FVector2D(240.f, 42.f));
	Buttons[0].Button->OnClicked.AddDynamic(this, &ThisClass::Retry);
	Buttons[1].Button->OnClicked.AddDynamic(this, &ThisClass::BackToMenu);
}

void UCatrunSpeedrunResultWidget::NativeDestruct()
{
	// However the result goes away on the menu, the records panel comes back.
	if (bOnMenu)
	{
		TArray<UUserWidget*> Panels;
		UWidgetBlueprintLibrary::GetAllWidgetsOfClass(this, Panels, UCatrunSpeedrunPanelWidget::StaticClass(), true);
		for (UUserWidget* Panel : Panels) Panel->SetVisibility(ESlateVisibility::Visible);
	}
	Super::NativeDestruct();
}

void UCatrunSpeedrunResultWidget::Retry()
{
	auto* Speedrun = UCatrunSpeedrunSubsystem::Get(this);
	if (!Speedrun || bLeaving) return;
	const FCatrunSpeedrunResult& Result = Speedrun->GetLastResult();
	const bool bStarted = Result.Mode == ECatrunSpeedrunMode::FullRun ? Speedrun->StartFullRun(this) : Speedrun->StartStage(this, Result.StageIndex);
	bLeaving = bStarted;
}

void UCatrunSpeedrunResultWidget::BackToMenu()
{
	if (bLeaving) return;
	if (bOnMenu)
	{
		// The speedrun panel is right below; it takes focus again.
		RemoveFromParent();
		TArray<UUserWidget*> Panels;
		UWidgetBlueprintLibrary::GetAllWidgetsOfClass(this, Panels, UCatrunSpeedrunPanelWidget::StaticClass(), true);
		for (UUserWidget* Widget : Panels)
			if (auto* Panel = Cast<UCatrunSpeedrunPanelWidget>(Widget))
			{
				Panel->SetVisibility(ESlateVisibility::Visible);
				Panel->RefreshRecords();
				if (auto* PC = GetOwningPlayer())
				{
					FInputModeUIOnly Mode;
					Mode.SetWidgetToFocus(Panel->TakeWidget());
					PC->SetInputMode(Mode);
					if (auto* Focus = Panel->GetDefaultFocus()) Focus->SetUserFocus(PC);
				}
			}
		return;
	}
	auto* Speedrun = UCatrunSpeedrunSubsystem::Get(this);
	bLeaving = Speedrun && Speedrun->ReturnToSpeedrunMenu(this);
}
