#include "Speedrun/CatrunSpeedrunWorldSubsystem.h"
#include "Speedrun/CatrunSpeedrunSubsystem.h"
#include "Speedrun/CatrunSpeedrunWidgets.h"
#include "LevelFlow/CatrunCinematicFlowComponent.h"
#include "LevelFlow/CatrunElevatorTransition.h"
#include "LevelFlow/CatrunEndingDirector.h"
#include "LevelFlow/CatrunEndingSequenceComponent.h"
#include "LevelFlow/CatrunExitTransitionComponent.h"
#include "LevelFlow/CatrunLevelFlow.h"
#include "Monster/CatrunCapturePresentationComponent.h"
#include "Monster/CatrunRestartSubsystem.h"
#include "Sound/CatrunNotice.h"
#include "UI/CatrunChapterSelectWidget.h"
#include "UI/CatrunEpilogueWidget.h"
#include "UI/CatrunOpeningPlayerWidget.h"
#include "Blueprint/UserWidget.h"
#include "Blueprint/WidgetBlueprintLibrary.h"
#include "Blueprint/WidgetTree.h"
#include "Components/Button.h"
#include "Components/CanvasPanel.h"
#include "Components/CanvasPanelSlot.h"
#include "Components/PanelWidget.h"
#include "Components/TextBlock.h"
#include "EngineUtils.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "Kismet/GameplayStatics.h"
#include "LevelSequenceActor.h"
#include "LevelSequencePlayer.h"
#include "UObject/UnrealType.h"

DEFINE_LOG_CATEGORY_STATIC(LogCatrunSpeedrunWorld, Log, All);

namespace
{
	const TCHAR* MainMenuClassPath = TEXT("/Game/UI/WBP_MainMenu.WBP_MainMenu_C");
	const FName SpeedrunButtonName(TEXT("SpeedrunButton"));

	bool IsSkippablePlayer(const ALevelSequenceActor* Actor, ULevelSequencePlayer*& Out)
	{
		ULevelSequencePlayer* Player = Actor ? Actor->GetSequencePlayer() : nullptr;
		if (!Player || !Player->IsPlaying() || Actor->PlaybackSettings.LoopCount.Value != 0) return false;
		Out = Player;
		return true;
	}

	/** Jump to the last frame while still evaluating as playback, so event tracks fire and the player finishes on its own. */
	void SeekToEnd(ULevelSequencePlayer& Player)
	{
		const FQualifiedFrameTime End = Player.GetEndTime();
		FMovieSceneSequencePlaybackParams Params(FFrameTime(End.Time.FrameNumber - 1), EUpdatePositionMethod::Play);
		Player.SetPlaybackPosition(Params);
	}

	void DumpWidget(const UWidget* Widget, int32 Depth)
	{
		if (!Widget) return;
		FString SlotInfo;
		if (const auto* Canvas = Cast<UCanvasPanelSlot>(Widget->Slot))
		{
			const FAnchors Anchors = Canvas->GetAnchors();
			SlotInfo = FString::Printf(TEXT(" canvas pos=(%.1f,%.1f) size=(%.1f,%.1f) anchors=(%.2f,%.2f,%.2f,%.2f) z=%d"),
				Canvas->GetPosition().X, Canvas->GetPosition().Y, Canvas->GetSize().X, Canvas->GetSize().Y,
				Anchors.Minimum.X, Anchors.Minimum.Y, Anchors.Maximum.X, Anchors.Maximum.Y, Canvas->GetZOrder());
		}
		else if (Widget->Slot) SlotInfo = FString::Printf(TEXT(" slot=%s"), *Widget->Slot->GetClass()->GetName());
		FString Extra;
		if (const auto* Text = Cast<UTextBlock>(Widget)) Extra = FString::Printf(TEXT(" text=\"%s\""), *Text->GetText().ToString());
		UE_LOG(LogCatrunSpeedrunWorld, Display, TEXT("%s%s [%s] vis=%d enabled=%d%s%s"), *FString::ChrN(Depth * 2, TEXT(' ')),
			*Widget->GetName(), *Widget->GetClass()->GetName(), static_cast<int32>(Widget->GetVisibility()), Widget->GetIsEnabled(), *SlotInfo, *Extra);
		if (const auto* Panel = Cast<UPanelWidget>(Widget))
			for (int32 Index = 0; Index < Panel->GetChildrenCount(); ++Index) DumpWidget(Panel->GetChildAt(Index), Depth + 1);
	}

	bool IsAncestorOf(const UWidget* Ancestor, const UWidget* Widget)
	{
		for (const UWidget* It = Widget; It; It = It->GetParent()) if (It == Ancestor) return true;
		return false;
	}

	template <class T>
	T* FindDescendant(UWidget* Root, TFunctionRef<bool(T&)> Match)
	{
		if (auto* Typed = Cast<T>(Root); Typed && Match(*Typed)) return Typed;
		if (auto* Panel = Cast<UPanelWidget>(Root))
			for (int32 Index = 0; Index < Panel->GetChildrenCount(); ++Index)
				if (T* Found = FindDescendant<T>(Panel->GetChildAt(Index), Match)) return Found;
		return nullptr;
	}

	void CollectNamed(UWidget* Root, const FString& Prefix, TArray<UWidget*>& Out)
	{
		if (!Root) return;
		if (Root->GetName().StartsWith(Prefix)) Out.Add(Root);
		if (auto* Panel = Cast<UPanelWidget>(Root))
			for (int32 Index = 0; Index < Panel->GetChildrenCount(); ++Index) CollectNamed(Panel->GetChildAt(Index), Prefix, Out);
	}
}

#if !UE_BUILD_SHIPPING
static FAutoConsoleCommandWithWorld CmdSpeedrunDumpUI(TEXT("catrun.Speedrun.DumpUI"),
	TEXT("Development only: log the widget trees in the viewport."),
	FConsoleCommandWithWorldDelegate::CreateStatic(&UCatrunSpeedrunWorldSubsystem::DumpViewportWidgets));
static FAutoConsoleCommandWithWorld CmdSpeedrunSkip(TEXT("catrun.Speedrun.DebugSkip"),
	TEXT("Development only: press the cutscene skip control."),
	FConsoleCommandWithWorldDelegate::CreateLambda([](UWorld* World)
	{
		if (auto* Subsystem = World ? World->GetSubsystem<UCatrunSpeedrunWorldSubsystem>() : nullptr)
			UE_LOG(LogCatrunSpeedrunWorld, Display, TEXT("Skip kind %d, performed %d"), static_cast<int32>(Subsystem->FindSkippable()), Subsystem->PerformSkip());
	}));
static FAutoConsoleCommandWithWorldAndArgs CmdSpeedrunPanel(TEXT("catrun.Speedrun.DebugOpenPanel"),
	TEXT("Development only: press the main menu's speedrun entry ('stages' also opens the stage selection)."),
	FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
	{
		APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
		UUserWidget* Menu = nullptr;
		if (UClass* MenuClass = FSoftClassPath(MainMenuClassPath).ResolveClass(); PC && MenuClass)
		{
			TArray<UUserWidget*> Found;
			UWidgetBlueprintLibrary::GetAllWidgetsOfClass(PC, Found, MenuClass, true);
			if (Found.Num()) Menu = Found[0];
		}
		UCatrunSpeedrunPanelWidget* Panel = UCatrunSpeedrunPanelWidget::Open(PC, Menu);
		if (Panel && Args.Contains(TEXT("stages"))) UCatrunChapterSelectWidget::OpenSpeedrunSelection(PC, Panel, nullptr);
	}));
static FAutoConsoleCommandWithWorldAndArgs CmdSpeedrunStart(TEXT("catrun.Speedrun.DebugStart"),
	TEXT("Development only: start an attempt. 0 = full run, 1-3 = that stage alone."),
	FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
	{
		auto* Speedrun = UCatrunSpeedrunSubsystem::Get(World);
		const int32 Which = Args.Num() ? FCString::Atoi(*Args[0]) : 0;
		const bool bStarted = Speedrun && (Which == 0 ? Speedrun->StartFullRun(World) : Speedrun->StartStage(World, Which - 1));
		UE_LOG(LogCatrunSpeedrunWorld, Display, TEXT("Speedrun debug start %d: %d"), Which, bStarted);
	}));
static FAutoConsoleCommandWithWorld CmdSpeedrunComplete(TEXT("catrun.Speedrun.DebugComplete"),
	TEXT("Development only: complete the current stage through the level flow (goal + travel)."),
	FConsoleCommandWithWorldDelegate::CreateLambda([](UWorld* World)
	{
		if (auto* Flow = UCatrunLevelFlowSubsystem::Get(World))
			UE_LOG(LogCatrunSpeedrunWorld, Display, TEXT("Speedrun debug complete: %d"), Flow->CompleteStage());
	}));
static FAutoConsoleCommandWithWorldAndArgs CmdSpeedrunUiCleanup(TEXT("catrun.Speedrun.DebugCloseOverlays"),
	TEXT("Development only: cancel a playing opening; with 'result', also close speedrun results."),
	FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
	{
		TArray<UUserWidget*> Found;
		UWidgetBlueprintLibrary::GetAllWidgetsOfClass(World, Found, UCatrunOpeningPlayerWidget::StaticClass(), false);
		for (UUserWidget* Widget : Found)
			if (auto* Opening = Cast<UCatrunOpeningPlayerWidget>(Widget); Opening->GetPhase() != ECatrunOpeningPhase::Idle) Opening->CancelOpening();
		Found.Reset();
		if (!Args.Contains(TEXT("result"))) return;
		UWidgetBlueprintLibrary::GetAllWidgetsOfClass(World, Found, UCatrunSpeedrunResultWidget::StaticClass(), false);
		for (UUserWidget* Widget : Found) Widget->RemoveFromParent();
	}));
static FAutoConsoleCommandWithWorld CmdSpeedrunNotice(TEXT("catrun.Speedrun.DebugUnlockNotice"),
	TEXT("Development only: show the unlock notice again (the saved 'shown' flag is reset)."),
	FConsoleCommandWithWorldDelegate::CreateLambda([](UWorld* World)
	{
		if (auto* Speedrun = UCatrunSpeedrunSubsystem::Get(World)) Speedrun->GetRecords()->bUnlockNoticeShown = false;
	}));
static FAutoConsoleCommandWithWorld CmdSpeedrunCaught(TEXT("catrun.Speedrun.DebugCaught"),
	TEXT("Development only: restart the stage the way an armor catch does (with the catch notice)."),
	FConsoleCommandWithWorldDelegate::CreateLambda([](UWorld* World)
	{
		auto* Speedrun = UCatrunSpeedrunSubsystem::Get(World);
		auto* Restart = UCatrunRestartSubsystem::Get(World);
		if (!Speedrun || !Restart) return;
		Speedrun->NoteCatch();
		UE_LOG(LogCatrunSpeedrunWorld, Display, TEXT("Speedrun debug caught: %d"), Restart->RestartLevel(.5f, {}, true));
	}));
static FAutoConsoleCommandWithWorld CmdSpeedrunMenu(TEXT("catrun.Speedrun.DebugMenu"),
	TEXT("Development only: leave for the speedrun menu."),
	FConsoleCommandWithWorldDelegate::CreateLambda([](UWorld* World)
	{
		if (auto* Speedrun = UCatrunSpeedrunSubsystem::Get(World))
			UE_LOG(LogCatrunSpeedrunWorld, Display, TEXT("Speedrun debug menu: %d"), Speedrun->ReturnToSpeedrunMenu(World));
	}));
#endif

bool UCatrunSpeedrunWorldSubsystem::ShouldCreateSubsystem(UObject* Outer) const
{
	const auto* World = Cast<UWorld>(Outer);
	return World && (World->WorldType == EWorldType::Game || World->WorldType == EWorldType::PIE) && Super::ShouldCreateSubsystem(Outer);
}

TStatId UCatrunSpeedrunWorldSubsystem::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UCatrunSpeedrunWorldSubsystem, STATGROUP_Tickables);
}

void UCatrunSpeedrunWorldSubsystem::OnWorldBeginPlay(UWorld& InWorld)
{
	Super::OnWorldBeginPlay(InWorld);
	if (auto* Speedrun = UCatrunSpeedrunSubsystem::Get(&InWorld))
	{
		Speedrun->OnWorldArrived(InWorld);
		bShowCaughtNotice = Speedrun->ConsumeCaughtNotice() && UCatrunSpeedrunSubsystem::IsSpeedrunWorld(&InWorld);
		bPanelRequested = Speedrun->ConsumeOpenPanelOnMenu();
	}
}

void UCatrunSpeedrunWorldSubsystem::Tick(float DeltaSeconds)
{
	UWorld* World = GetWorld();
	APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
	if (!PC || !PC->IsLocalController()) return;
	const auto* Flow = UCatrunLevelFlowSubsystem::Get(World);
	if (Flow && Flow->IsMainMenuWorld()) TickMenu(*PC);
	else
	{
		TickStage(*PC, DeltaSeconds);
		TickSkip(*PC);
	}
}

// ---------------------------------------------------------------- Stage

void UCatrunSpeedrunWorldSubsystem::TickStage(APlayerController& PC, float DeltaSeconds)
{
	auto* Speedrun = UCatrunSpeedrunSubsystem::Get(this);
	if (!Speedrun || !UCatrunSpeedrunSubsystem::IsSpeedrunWorld(this))
	{
		if (Timer) Timer->SetVisibility(ESlateVisibility::Collapsed);
		return;
	}
	// The clock stops for the catch animation and its fade as well; the stage restarts after it.
	const auto* Flow = UCatrunLevelFlowSubsystem::Get(this);
	const auto* Restart = UCatrunRestartSubsystem::Get(this);
	Speedrun->WorldTick(*GetWorld(), DeltaSeconds, Flow && Flow->IsGameplayTimeAdvancing() && !(Restart && Restart->IsCatching()));

	// A catch restarts this stage; the notice is shown after the reload.
	const bool bCatching = Restart && Restart->IsCatching() && Cast<UCatrunCapturePresentationComponent>(Restart->GetCatchOwner());
	if (bCatching && !bWasCatching) Speedrun->NoteCatch();
	bWasCatching = bCatching;
	if (bShowCaughtNotice)
		if (auto* Notice = UCatrunNoticeSubsystem::Get(this))
		{
			Notice->ShowNotice(NSLOCTEXT("CatrunSpeedrun", "CaughtRestart", "갑옷에게 잡혔습니다.. 이 스테이지 처음부터 다시 시작합니다."),
				4.f, ECatrunNoticePolicy::DeferredGameplay);
			bShowCaughtNotice = false;
		}

	if (!Timer)
	{
		Timer = CreateWidget<UCatrunSpeedrunTimerWidget>(&PC, UCatrunSpeedrunTimerWidget::StaticClass());
		if (Timer) Timer->AddToViewport(1005); // above cutscene letterboxes (1000), below Settings (2000)
	}
	if (Timer) Timer->SetVisibility(Speedrun->IsFinished() ? ESlateVisibility::Collapsed : ESlateVisibility::HitTestInvisible);

	// A single-stage challenge ends at its goal presentation: the result sits over the paused scene.
	if (Speedrun->IsFinished() && Speedrun->GetMode() == ECatrunSpeedrunMode::SingleStage && !Result)
	{
		Result = UCatrunSpeedrunResultWidget::Open(&PC, false);
		if (Result) UGameplayStatics::SetGamePaused(this, true);
	}
}

// ---------------------------------------------------------------- Skip

UCatrunSpeedrunWorldSubsystem::ESkipKind UCatrunSpeedrunWorldSubsystem::FindSkippable(ULevelSequencePlayer** OutSequence) const
{
	UWorld* World = GetWorld();
	if (!World || World->IsPaused()) return ESkipKind::None;
	const auto* Flow = UCatrunLevelFlowSubsystem::Get(World);
	if (!Flow || Flow->IsMainMenuWorld()) return ESkipKind::None;
	// Speedrun: always. Story: only for a player who has seen an ending (everything has been seen once).
	auto* Session = UCatrunLevelFlowLibrary::GetFlowSession(World);
	if (!UCatrunSpeedrunSubsystem::IsSpeedrunWorld(World) && !(Session && Session->HasSeenAnyEnding())) return ESkipKind::None;
	if (Result && Result->IsInViewport()) return ESkipKind::None;

	ULevelSequencePlayer* Sequence = nullptr;
	for (TActorIterator<ACatrunEndingDirector> It(World); It; ++It)
	{
		const UCatrunCinematicFlowComponent* Ending = It->Flow;
		if (!Ending) continue;
		switch (Ending->GetPhase())
		{
		case ECatrunCinematicPhase::Arrival:
			if (It->Sequences && IsSkippablePlayer(It->Sequences->Arrival, Sequence))
			{
				if (OutSequence) *OutSequence = Sequence;
				return ESkipKind::Sequence;
			}
			return ESkipKind::None;
		case ECatrunCinematicPhase::Outcome:
		case ECatrunCinematicPhase::Epilogue:
			if (!Ending->CanSkipSelectedEnding() || Ending->IsReturnPending()) return ESkipKind::None;
			return Ending->GetPhase() == ECatrunCinematicPhase::Epilogue ? ESkipKind::Epilogue : ESkipKind::EndingOutcome;
		case ECatrunCinematicPhase::Choice:
		case ECatrunCinematicPhase::Complete:
			return ESkipKind::None;
		default:
			break;
		}
	}
	for (TActorIterator<ACatrunElevatorTransition> It(World); It; ++It)
	{
		const ECatrunElevatorState State = It->GetTransitionState();
		if (It->ExitTransition && It->ExitTransition->HasExitLease() && State != ECatrunElevatorState::Waiting
			&& State != ECatrunElevatorState::Finished && State != ECatrunElevatorState::Travelling && State != ECatrunElevatorState::ArrivalBlend)
			return ESkipKind::Elevator;
	}
	// Any other authored cutscene (the Stage1 portal) while the player has no control.
	if (Flow->IsGameplayTimeAdvancing()) return ESkipKind::None;
	if (const auto* Restart = UCatrunRestartSubsystem::Get(World); Restart && Restart->IsCatching()) return ESkipKind::None;
	for (TActorIterator<ALevelSequenceActor> It(World); It; ++It)
		if (IsSkippablePlayer(*It, Sequence))
		{
			if (OutSequence) *OutSequence = Sequence;
			return ESkipKind::Sequence;
		}
	return ESkipKind::None;
}

bool UCatrunSpeedrunWorldSubsystem::PerformSkip()
{
	ULevelSequencePlayer* Sequence = nullptr;
	const ESkipKind Kind = FindSkippable(&Sequence);
	UWorld* World = GetWorld();
	switch (Kind)
	{
	case ESkipKind::Elevator:
		for (TActorIterator<ACatrunElevatorTransition> It(World); It; ++It)
			if (It->ExitTransition && It->ExitTransition->HasExitLease()) return It->SkipTransition();
		return false;
	case ESkipKind::Epilogue:
	{
		TArray<UUserWidget*> Found;
		UWidgetBlueprintLibrary::GetAllWidgetsOfClass(World, Found, UCatrunEpilogueWidget::StaticClass(), false);
		for (UUserWidget* Widget : Found)
			if (Widget->GetWorld() == World && Cast<UCatrunEpilogueWidget>(Widget)->RequestSkip()) return true;
	}
	// No epilogue widget took it: same as during the outcome.
	[[fallthrough]];
	case ESkipKind::EndingOutcome:
		for (TActorIterator<ACatrunEndingDirector> It(World); It; ++It)
			if (UCatrunCinematicFlowComponent* Ending = It->Flow)
			{
				const int32 Id = Ending->GetPlaybackId();
				if (Ending->SkipPreviouslySeenEnding(Id)) return Ending->ReturnToMenuAfterEnding(Id);
			}
		return false;
	case ESkipKind::Sequence:
		if (!Sequence) return false;
		SeekToEnd(*Sequence);
		return true;
	default:
		return false;
	}
}

void UCatrunSpeedrunWorldSubsystem::SkipClicked() { PerformSkip(); }

void UCatrunSpeedrunWorldSubsystem::TickSkip(APlayerController& PC)
{
	const ESkipKind Kind = FindSkippable();
	const bool bShow = Kind != ESkipKind::None;
	if (bShow && !Skip)
	{
		Skip = CreateWidget<UCatrunCutsceneSkipWidget>(&PC, UCatrunCutsceneSkipWidget::StaticClass());
		if (Skip)
		{
			Skip->AddToViewport(1010);
			if (UButton* Button = Skip->GetSkipButton()) Button->OnClicked.AddDynamic(this, &ThisClass::SkipClicked);
		}
	}
	if (Skip) Skip->SetVisibility(bShow ? ESlateVisibility::SelfHitTestInvisible : ESlateVisibility::Collapsed);

	// The button takes mouse clicks only with a cursor and UI input; the epilogue manages its own input.
	const bool bWantCursor = bShow && Kind != ESkipKind::Epilogue;
	if (bWantCursor && !bCursorOwned)
	{
		bCursorBefore = PC.ShouldShowMouseCursor();
		FInputModeGameAndUI Mode;
		Mode.SetHideCursorDuringCapture(false);
		Mode.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);
		PC.SetInputMode(Mode);
		PC.SetShowMouseCursor(true);
		bCursorOwned = true;
	}
	else if (!bWantCursor && bCursorOwned)
	{
		bCursorOwned = false;
		if (!(Result && Result->IsInViewport()))
		{
			PC.SetShowMouseCursor(bCursorBefore);
			PC.SetInputMode(FInputModeGameOnly());
		}
	}
	// The elevator already listens for Space itself.
	if (bShow && Kind != ESkipKind::Elevator && PC.WasInputKeyJustPressed(EKeys::SpaceBar)) PerformSkip();
}

// ---------------------------------------------------------------- Main menu

UUserWidget* UCatrunSpeedrunWorldSubsystem::FindMainMenu(APlayerController& PC) const
{
	UClass* MenuClass = FSoftClassPath(MainMenuClassPath).ResolveClass();
	if (!MenuClass) return nullptr;
	TArray<UUserWidget*> Found;
	UWidgetBlueprintLibrary::GetAllWidgetsOfClass(&PC, Found, MenuClass, true);
	for (UUserWidget* Widget : Found)
		if (Widget->GetWorld() == GetWorld() && Widget->IsInViewport()) return Widget;
	return nullptr;
}

void UCatrunSpeedrunWorldSubsystem::TickMenu(APlayerController& PC)
{
	auto* Speedrun = UCatrunSpeedrunSubsystem::Get(this);
	UUserWidget* Menu = Speedrun ? FindMainMenu(PC) : nullptr;
	if (!Menu) return;
	if (MainMenu.Get() != Menu)
	{
		MainMenu = Menu;
		MenuButton.Reset();
		MenuLines.Reset();
		PendingLayoutRows.Reset();
		ShiftedItems.Reset();
		bMenuInjectTried = false;
	}
	const bool bUnlocked = Speedrun->IsUnlocked();
	if (bUnlocked && !bMenuInjectTried)
	{
		bMenuInjectTried = true;
		if (!InjectMenuButton(*Menu)) UE_LOG(LogCatrunSpeedrunWorld, Warning, TEXT("The speedrun menu entry could not be added."));
	}
	RefreshMenuButton(PC);

	bool bOpening = false;
	TArray<UUserWidget*> Openings;
	UWidgetBlueprintLibrary::GetAllWidgetsOfClass(&PC, Openings, UCatrunOpeningPlayerWidget::StaticClass(), false);
	for (UUserWidget* Widget : Openings)
		if (Widget->IsInViewport() && Cast<UCatrunOpeningPlayerWidget>(Widget)->GetPhase() != ECatrunOpeningPhase::Idle) bOpening = true;
	const auto* Flow = UCatrunLevelFlowSubsystem::Get(this);
	const bool bReady = !bOpening && Menu->IsVisible() && Menu->GetIsEnabled() && !(Flow && Flow->IsTransitioning());
	MenuReadySeconds = bReady ? MenuReadySeconds + GetWorld()->GetDeltaSeconds() : 0.f;
	if (!bReady || !bUnlocked) return;

	if (bPanelRequested)
	{
		bPanelRequested = false;
		UCatrunSpeedrunPanelWidget::Open(&PC, Menu);
		if (Speedrun->HasPendingMenuResult())
		{
			Speedrun->ClearPendingMenuResult();
			UCatrunSpeedrunResultWidget::Open(&PC, true);
		}
		return;
	}
	// The notice waits until the menu has been on screen for a moment.
	if (MenuReadySeconds >= 1.f && Speedrun->ShouldShowUnlockNotice())
	{
		if (!Toast)
		{
			Toast = CreateWidget<UCatrunSpeedrunToastWidget>(&PC, UCatrunSpeedrunToastWidget::StaticClass());
			if (Toast) Toast->AddToViewport(130);
		}
		if (Toast) Toast->Show(NSLOCTEXT("CatrunSpeedrun", "Unlocked", "스피드런 도전 모드가 해제되었습니다."), 5.f);
		Speedrun->MarkUnlockNoticeShown();
		UE_LOG(LogCatrunSpeedrunWorld, Log, TEXT("Speedrun unlock notice shown."));
	}
}

void UCatrunSpeedrunWorldSubsystem::OpenPanelFromMenu()
{
	APlayerController* PC = GetWorld() ? GetWorld()->GetFirstPlayerController() : nullptr;
	if (PC && MainMenu.IsValid()) UCatrunSpeedrunPanelWidget::Open(PC, MainMenu.Get());
}

void UCatrunSpeedrunWorldSubsystem::RefreshMenuButton(APlayerController& PC)
{
	UButton* Button = MenuButton.Get();
	if (!Button) return;
	if (PendingLayoutRows.Num() && Button->GetDesiredSize().Y > 0.f)
	{
		// The authored box has a fixed canvas height: grow it by the new row and move what sits below it (the stage hint).
		float Step = 0.f;
		UPanelWidget* Box = nullptr;
		for (const TWeakObjectPtr<UWidget>& Weak : PendingLayoutRows)
			if (UWidget* Row = Weak.Get())
			{
				Box = Row->GetParent();
				FMargin Padding;
				if (const FProperty* Property = Row->Slot ? Row->Slot->GetClass()->FindPropertyByName(TEXT("Padding")) : nullptr)
					Property->GetValue_InContainer(Row->Slot, &Padding);
				Step += Row->GetDesiredSize().Y + Padding.Top + Padding.Bottom;
			}
		PendingLayoutRows.Reset();
		auto* BoxSlot = Box ? Cast<UCanvasPanelSlot>(Box->Slot) : nullptr;
		auto* Canvas = Box ? Cast<UCanvasPanel>(Box->GetParent()) : nullptr;
		UE_LOG(LogCatrunSpeedrunWorld, Log, TEXT("Menu entry layout: step %.1f, box %s, canvas slot %d, canvas %d, auto size %d"), Step,
			Box ? *Box->GetName() : TEXT("-"), BoxSlot != nullptr, Canvas != nullptr, BoxSlot && BoxSlot->GetAutoSize());
		if (BoxSlot && Canvas && Step > 0.f)
		{
			// An auto-sized box already grew with the new row; a fixed one is made taller. Everything placed
			// below the box's top (the stage hint under the list) moves down with the list.
			const float Top = BoxSlot->GetPosition().Y;
			if (!BoxSlot->GetAutoSize()) BoxSlot->SetSize(BoxSlot->GetSize() + FVector2D(0.f, Step));
			MenuRowStep = Step;
			for (int32 Index = 0; Index < Canvas->GetChildrenCount(); ++Index)
				if (UWidget* Child = Canvas->GetChildAt(Index); Child && Child != Box)
					if (auto* Slot = Cast<UCanvasPanelSlot>(Child->Slot); Slot && Slot->GetAnchors().Minimum.Y == Slot->GetAnchors().Maximum.Y
						&& Slot->GetPosition().Y > Top)
					{
						UE_LOG(LogCatrunSpeedrunWorld, Log, TEXT("Menu item %s moves down by %.1f"), *Child->GetName(), Step);
						ShiftedItems.Emplace(Child, TNumericLimits<float>::Lowest());
					}
		}
	}
	for (auto& Item : ShiftedItems)
		if (UWidget* Child = Item.Key.Get())
			if (auto* Slot = Cast<UCanvasPanelSlot>(Child->Slot); Slot && FMath::Abs(Slot->GetPosition().Y - Item.Value) > .5f)
			{
				// First pass, or the Blueprint placed it again at its authored spot.
				Item.Value = Slot->GetPosition().Y + MenuRowStep;
				Slot->SetPosition(FVector2D(Slot->GetPosition().X, Item.Value));
			}
	const bool bActive = Button->IsHovered() || Button->HasUserFocus(&PC);
	for (const TWeakObjectPtr<UWidget>& Line : MenuLines)
		if (UWidget* Widget = Line.Get())
		{
			const ESlateVisibility Wanted = bActive ? ESlateVisibility::HitTestInvisible : ESlateVisibility::Hidden;
			if (Widget->GetVisibility() != Wanted) Widget->SetVisibility(Wanted);
		}
}

void UCatrunSpeedrunWorldSubsystem::CopySlot(const UPanelSlot* From, UPanelSlot* To)
{
	if (!From || !To || From->GetClass() != To->GetClass()) return;
	for (TFieldIterator<FProperty> It(From->GetClass()); It; ++It)
	{
		FProperty* Property = *It;
		if (Property->GetOwnerClass() == UPanelSlot::StaticClass() || Property->HasAnyPropertyFlags(CPF_Transient)) continue;
		Property->CopyCompleteValue_InContainer(To, From);
	}
	To->SynchronizeProperties();
}

UWidget* UCatrunSpeedrunWorldSubsystem::CloneWidget(UWidget& Source, UWidgetTree& Tree)
{
	const FName Name = Source.GetFName() == TEXT("ContinueButton") ? SpeedrunButtonName
		: MakeUniqueObjectName(&Tree, Source.GetClass(), FName(*(Source.GetName() + TEXT("_Speedrun"))));
	UWidget* Clone = Tree.ConstructWidget<UWidget>(Source.GetClass(), Name);
	if (!Clone) return nullptr;
	static const TSet<FName> Skipped = {TEXT("Slot"), TEXT("Slots"), TEXT("Navigation"), TEXT("WidgetTree")};
	for (TFieldIterator<FProperty> It(Source.GetClass()); It; ++It)
	{
		FProperty* Property = *It;
		if (!Property->HasAnyPropertyFlags(CPF_Edit) || Property->HasAnyPropertyFlags(CPF_Transient | CPF_InstancedReference | CPF_ContainsInstancedReference)
			|| Skipped.Contains(Property->GetFName()) || Property->IsA<FMulticastDelegateProperty>() || Property->IsA<FDelegateProperty>()) continue;
		Property->CopyCompleteValue_InContainer(Clone, &Source);
	}
	// A nested user widget builds its own tree; only authored panels are cloned child by child.
	if (!Source.IsA<UUserWidget>())
		if (const auto* SourcePanel = Cast<UPanelWidget>(&Source))
			if (auto* ClonePanel = Cast<UPanelWidget>(Clone))
				for (int32 Index = 0; Index < SourcePanel->GetChildrenCount(); ++Index)
					if (UWidget* Child = SourcePanel->GetChildAt(Index))
						if (UWidget* ChildClone = CloneWidget(*Child, Tree))
							CopySlot(Child->Slot, ClonePanel->AddChild(ChildClone));
	Clone->SynchronizeProperties();
	return Clone;
}

bool UCatrunSpeedrunWorldSubsystem::InjectMenuButton(UUserWidget& Menu)
{
	UWidgetTree* Tree = Menu.WidgetTree;
	UWidget* Continue = Menu.GetWidgetFromName(TEXT("ContinueButton"));
	UWidget* Next = Menu.GetWidgetFromName(TEXT("OptionButton"));
	if (!Tree || !Continue || !Next || Menu.GetWidgetFromName(SpeedrunButtonName)) return false;

	// The row is the ancestor of 이어하기 that sits beside the ancestor of 설정 in their shared container.
	UWidget* Row = Continue;
	while (Row->GetParent() && !IsAncestorOf(Row->GetParent(), Next)) Row = Row->GetParent();
	UPanelWidget* Container = Row->GetParent();
	if (!Container) return false;
	UWidget* NextRow = Next;
	while (NextRow->GetParent() && NextRow->GetParent() != Container) NextRow = NextRow->GetParent();

	UWidget* Clone = CloneWidget(*Row, *Tree);
	if (!Clone) return false;
	UButton* Button = Cast<UButton>(Clone->GetFName() == SpeedrunButtonName ? Clone : FindDescendant<UButton>(Clone, [](UButton& Candidate)
		{ return Candidate.GetFName() == SpeedrunButtonName; }));
	if (!Button) return false;
	Button->SetIsEnabled(true);
	Button->SetVisibility(ESlateVisibility::Visible);
	if (UTextBlock* Label = FindDescendant<UTextBlock>(Clone, [](UTextBlock&) { return true; }))
		Label->SetText(NSLOCTEXT("CatrunSpeedrun", "MenuEntry", "스피드런 도전"));
	else UE_LOG(LogCatrunSpeedrunWorld, Warning, TEXT("The 이어하기 row has no text block; the speedrun entry keeps its look."));

	// Hover decorations (underline, paw) that the menu Blueprint shows for its own buttons.
	TArray<UWidget*> Lines;
	CollectNamed(Clone, TEXT("MenuLine"), Lines);
	CollectNamed(Clone, TEXT("Continue_CatJelly"), Lines);
	if (auto* Canvas = Cast<UCanvasPanel>(Container))
	{
		auto* RowSlot = Cast<UCanvasPanelSlot>(Row->Slot);
		auto* NextSlot = Cast<UCanvasPanelSlot>(NextRow->Slot);
		if (!RowSlot || !NextSlot) return false;
		float Step = NextSlot->GetPosition().Y - RowSlot->GetPosition().Y;
		if (Step <= 1.f) Step = RowSlot->GetSize().Y + 8.f;
		const float Below = NextSlot->GetPosition().Y - 1.f;
		const FAnchors Anchors = RowSlot->GetAnchors();
		// Everything of the menu column from 설정 down moves one row lower.
		UWidget* ContinueLine = nullptr;
		float ContinueLineDistance = TNumericLimits<float>::Max();
		for (int32 Index = 0; Index < Canvas->GetChildrenCount(); ++Index)
		{
			UWidget* Child = Canvas->GetChildAt(Index);
			auto* Slot = Child ? Cast<UCanvasPanelSlot>(Child->Slot) : nullptr;
			if (!Slot || Child == Row || !(Slot->GetAnchors().Minimum == Anchors.Minimum && Slot->GetAnchors().Maximum == Anchors.Maximum)) continue;
			if (Child->GetName().StartsWith(TEXT("MenuLine")))
			{
				const float Distance = FMath::Abs(Slot->GetPosition().Y - RowSlot->GetPosition().Y);
				if (Distance < ContinueLineDistance) { ContinueLineDistance = Distance; ContinueLine = Child; }
			}
			if (Slot->GetPosition().Y >= Below && Slot->GetSize().Y < RowSlot->GetSize().Y * 4.f)
				Slot->SetPosition(Slot->GetPosition() + FVector2D(0.f, Step));
		}
		CopySlot(RowSlot, Canvas->AddChild(Clone));
		if (auto* CloneSlot = Cast<UCanvasPanelSlot>(Clone->Slot)) CloneSlot->SetPosition(RowSlot->GetPosition() + FVector2D(0.f, Step));
		if (ContinueLine && ContinueLineDistance < Step)
			if (UWidget* LineClone = CloneWidget(*ContinueLine, *Tree))
			{
				auto* LineSource = Cast<UCanvasPanelSlot>(ContinueLine->Slot);
				CopySlot(LineSource, Canvas->AddChild(LineClone));
				if (auto* LineSlot = Cast<UCanvasPanelSlot>(LineClone->Slot)) LineSlot->SetPosition(LineSource->GetPosition() + FVector2D(0.f, Step));
				Lines.Add(LineClone);
			}
	}
	else
	{
		// Boxes: the authored hover line under 이어하기 belongs to its row. Re-add the later children so the
		// live Slate box picks up the new row in order.
		const int32 RowIndex = Container->GetChildIndex(Row);
		UWidget* RowLine = Container->GetChildAt(RowIndex + 1);
		if (RowLine && !RowLine->GetName().StartsWith(TEXT("MenuLine"))) RowLine = nullptr;
		const int32 InsertAfter = RowLine ? RowIndex + 1 : RowIndex;
		TArray<TPair<UWidget*, UPanelSlot*>> Later;
		while (Container->GetChildrenCount() > InsertAfter + 1)
		{
			UWidget* Child = Container->GetChildAt(InsertAfter + 1);
			Later.Emplace(Child, Child->Slot);
			Container->RemoveChildAt(InsertAfter + 1);
		}
		CopySlot(Row->Slot, Container->AddChild(Clone));
		PendingLayoutRows.Add(Clone);
		if (RowLine)
			if (UWidget* LineClone = CloneWidget(*RowLine, *Tree))
			{
				CopySlot(RowLine->Slot, Container->AddChild(LineClone));
				Lines.Add(LineClone);
				PendingLayoutRows.Add(LineClone);
			}
		for (const auto& Entry : Later) CopySlot(Entry.Value, Container->AddChild(Entry.Key));
	}
	for (UWidget* Line : Lines)
	{
		Line->SetVisibility(ESlateVisibility::Hidden);
		MenuLines.Add(Line);
	}
	Continue->SetNavigationRuleExplicit(EUINavigation::Down, Button);
	Button->SetNavigationRuleExplicit(EUINavigation::Up, Continue);
	Button->SetNavigationRuleExplicit(EUINavigation::Down, Next);
	Next->SetNavigationRuleExplicit(EUINavigation::Up, Button);
	Button->OnClicked.AddDynamic(this, &ThisClass::OpenPanelFromMenu);
	MenuButton = Button;
	UE_LOG(LogCatrunSpeedrunWorld, Log, TEXT("Speedrun menu entry added under %s (%s)."), *Container->GetName(), *Container->GetClass()->GetName());
	return true;
}

void UCatrunSpeedrunWorldSubsystem::DumpViewportWidgets(UWorld* World)
{
	if (!World) return;
	TArray<UUserWidget*> Found;
	UWidgetBlueprintLibrary::GetAllWidgetsOfClass(World, Found, UUserWidget::StaticClass(), true);
	for (UUserWidget* Widget : Found)
	{
		if (!Widget->IsInViewport()) continue;
		UE_LOG(LogCatrunSpeedrunWorld, Display, TEXT("== %s [%s] vis=%d"), *Widget->GetName(), *Widget->GetClass()->GetName(), static_cast<int32>(Widget->GetVisibility()));
		if (Widget->WidgetTree) DumpWidget(Widget->WidgetTree->RootWidget, 1);
	}
}
