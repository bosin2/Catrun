#include "CatrunOpeningDirector.h"
#include "CatrunLevelFlow.h"
#include "UI/CatrunOpeningPlayerWidget.h"
#include "Blueprint/WidgetBlueprintLibrary.h"
#include "Blueprint/WidgetTree.h"
#include "Components/Button.h"
#include "Components/CanvasPanel.h"
#include "Components/CanvasPanelSlot.h"
#include "Components/TextBlock.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "TimerManager.h"
#include "UObject/ConstructorHelpers.h"

TSharedRef<SWidget> UCatrunOpeningReplayWidget::RebuildWidget()
{
    if (WidgetTree && !WidgetTree->RootWidget)
    {
        auto* Canvas=WidgetTree->ConstructWidget<UCanvasPanel>(UCanvasPanel::StaticClass(),TEXT("ReplayCanvas"));
        WidgetTree->RootWidget=Canvas;
        ReplayButton=WidgetTree->ConstructWidget<UButton>(UButton::StaticClass(),TEXT("ReplayOpening"));
        ReplayButton->SetCursor(EMouseCursor::Hand);
        ReplayButton->SetBackgroundColor(FLinearColor(.08f,.09f,.12f,.55f));
        auto* Label=WidgetTree->ConstructWidget<UTextBlock>(UTextBlock::StaticClass(),TEXT("ReplayLabel"));
        Label->SetText(NSLOCTEXT("CatrunOpening","Replay","오프닝 다시 보기"));
        FSlateFontInfo Font=Label->GetFont();Font.Size=16;Label->SetFont(Font);
        Label->SetColorAndOpacity(FSlateColor(FLinearColor(.92f,.94f,.96f,1.f)));
        Label->SetJustification(ETextJustify::Center);ReplayButton->AddChild(Label);
        auto* CanvasSlot=Canvas->AddChildToCanvas(ReplayButton);
        CanvasSlot->SetAnchors(FAnchors(1.f,1.f));CanvasSlot->SetAlignment(FVector2D(1.f,1.f));
        CanvasSlot->SetPosition(FVector2D(-24.f,-24.f));CanvasSlot->SetSize(FVector2D(180.f,38.f));
    }
    SetVisibility(ESlateVisibility::SelfHitTestInvisible);
    return Super::RebuildWidget();
}

ACatrunOpeningDirector::ACatrunOpeningDirector()
{
    PrimaryActorTick.bCanEverTick=false;
    static ConstructorHelpers::FClassFinder<UUserWidget> Menu(TEXT("/Game/UI/WBP_MainMenu"));
    MainMenuClass=Menu.Class;
}
void ACatrunOpeningDirector::BeginPlay()
{
    Super::BeginPlay();
    auto* Flow=UCatrunLevelFlowSubsystem::Get(this);
    if (!GetWorld() || !GetWorld()->IsGameWorld() || !Flow || !Flow->IsMainMenuWorld())return;
    if (!OpeningClass || !MainMenuClass)
    {UE_LOG(LogTemp,Warning,TEXT("CatrunOpeningDirector missing configured opening/menu class"));return;}
    GetWorldTimerManager().SetTimer(MenuTimer,this,&ThisClass::PollMenu,.25f,true);
    PollMenu();
}
void ACatrunOpeningDirector::PollMenu()
{
    auto* Flow=UCatrunLevelFlowSubsystem::Get(this);
    auto* PC=UGameplayStatics::GetPlayerController(this,0);
    if (!Flow || !Flow->IsMainMenuWorld() || !GetWorld() || GetWorld()->bIsTearingDown)
    {GetWorldTimerManager().ClearTimer(MenuTimer);return;}
    if (!ExistingMenu.IsValid() || !ExistingMenu->IsInViewport())
    {
        ExistingMenu.Reset();WaitingSeconds+=.25f;
        if (ReplayControl)ReplayControl->SetVisibility(ESlateVisibility::Collapsed);
        if (PC && PC->IsLocalController())
        {
            TArray<UUserWidget*> Menus;
            UWidgetBlueprintLibrary::GetAllWidgetsOfClass(this,Menus,MainMenuClass,true);
            for (auto* Menu:Menus)
                if (IsValid(Menu) && Menu->IsInViewport() && Menu->GetOwningPlayer()==PC
                    && Menu->IsVisible() && Menu->GetIsEnabled()) {ExistingMenu=Menu;break;}
        }
        if (!ExistingMenu.IsValid())
        {
            if (WaitingSeconds>=30.f)
            {UE_LOG(LogTemp,Warning,TEXT("CatrunOpeningDirector timed out waiting for the existing MainMenu widget"));GetWorldTimerManager().ClearTimer(MenuTimer);}
            return;
        }
        WaitingSeconds=0;
    }
    if (!PC || !PC->IsLocalController())return;
    if (!ReplayControl && bShowReplayButton)
    {
        ReplayControl=CreateWidget<UCatrunOpeningReplayWidget>(PC);
        if (ReplayControl)
        {
            ReplayControl->AddToViewport(50);
            ReplayControl->TakeWidget();
            if (auto* Button=ReplayControl->GetReplayButton())Button->OnClicked.AddUniqueDynamic(this,&ThisClass::ReplayOpening);
        }
    }
    if (!bAttemptedAutomatic)
    {
        bAttemptedAutomatic=true;
        if (bAutoStart)StartPresentation(false);
    }
    const bool Playing=Opening && Opening->GetPhase()!=ECatrunOpeningPhase::Idle;
    const bool MenuReady=ExistingMenu.IsValid() && ExistingMenu->IsInViewport() && ExistingMenu->IsVisible()
        && ExistingMenu->GetIsEnabled() && !Flow->IsTransitioning();
    if (ReplayControl)ReplayControl->SetVisibility(!Playing && MenuReady?ESlateVisibility::SelfHitTestInvisible:ESlateVisibility::Collapsed);
    // Replay is available even on a fresh save. Join the menu's keyboard/gamepad
    // focus order explicitly: the control lives in a separate viewport widget.
    if (ReplayControl && !Playing && MenuReady)
    {
        auto* ReplayButton=ReplayControl->GetReplayButton();
        auto* Last=ExistingMenu->GetWidgetFromName(TEXT("EndButton"));
        auto* First=ExistingMenu->GetWidgetFromName(TEXT("ContinueButton"));
        if (!First || !First->GetIsEnabled() || !First->IsVisible())
            First=ExistingMenu->GetWidgetFromName(TEXT("StartButton"));
        if (ReplayButton && Last && First)
        {
            Last->SetNavigationRuleExplicit(EUINavigation::Next,ReplayButton);
            Last->SetNavigationRuleExplicit(EUINavigation::Down,ReplayButton);
            ReplayButton->SetNavigationRuleExplicit(EUINavigation::Previous,Last);
            ReplayButton->SetNavigationRuleExplicit(EUINavigation::Up,Last);
            ReplayButton->SetNavigationRuleExplicit(EUINavigation::Next,First);
            ReplayButton->SetNavigationRuleExplicit(EUINavigation::Down,First);
            First->SetNavigationRuleExplicit(EUINavigation::Previous,ReplayButton);
        }
    }
}
bool ACatrunOpeningDirector::StartPresentation(bool bReplay)
{
    if (!ExistingMenu.IsValid() || !ExistingMenu->IsInViewport() || !OpeningClass)return false;
    if (Opening && Opening->GetPhase()!=ECatrunOpeningPhase::Idle)return false;
    if (!Opening)
    {
        Opening=CreateWidget<UCatrunOpeningPlayerWidget>(ExistingMenu->GetOwningPlayer(),OpeningClass);
        if (!Opening)return false;
        Opening->OnOpeningFinished.AddUniqueDynamic(this,&ThisClass::OpeningFinished);
    }
    if (!Opening->IsInViewport())Opening->AddToViewport(1000);
    Opening->SetVisibility(ESlateVisibility::Visible);
    FText Failure;
    const bool Started=Opening->StartOpening(ExistingMenu.Get(),bReplay,Failure);
    if (!Started)
    {
        Opening->SetVisibility(ESlateVisibility::Collapsed);
        if (!Failure.IsEmpty())UE_LOG(LogTemp,Warning,TEXT("CatrunOpeningDirector playback refused: %s"),*Failure.ToString());
    }
    else if (ReplayControl)ReplayControl->SetVisibility(ESlateVisibility::Collapsed);
    return Started;
}
void ACatrunOpeningDirector::ReplayOpening(){StartPresentation(true);}
void ACatrunOpeningDirector::OpeningFinished(bool bCompletedPlayback,FText Failure)
{
    UE_LOG(LogTemp,Display,TEXT("CatrunOpeningDirector finished natural=%d failure=%s"),bCompletedPlayback,*Failure.ToString());
    PollMenu();
}
void ACatrunOpeningDirector::EndPlay(const EEndPlayReason::Type Reason)
{
    GetWorldTimerManager().ClearTimer(MenuTimer);
    if (Opening)
    {
        Opening->OnOpeningFinished.RemoveDynamic(this,&ThisClass::OpeningFinished);
        Opening->CancelOpening();Opening->RemoveFromParent();Opening=nullptr;
    }
    if (ReplayControl)
    {
        if (auto* Button=ReplayControl->GetReplayButton())Button->OnClicked.RemoveDynamic(this,&ThisClass::ReplayOpening);
        ReplayControl->RemoveFromParent();ReplayControl=nullptr;
    }
    ExistingMenu.Reset();Super::EndPlay(Reason);
}
