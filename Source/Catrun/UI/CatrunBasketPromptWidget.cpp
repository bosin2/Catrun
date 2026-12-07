#include "CatrunBasketPromptWidget.h"
#include "Components/TextBlock.h"
#include "Components/Image.h"
#include "Components/Border.h"
#include "Blueprint/WidgetTree.h"
#include "Settings/CatrunInputBindings.h"
#include "Interaction/CatrunBasketInteractionComponent.h"
#include "GameFramework/Pawn.h"

FText UCatrunBasketPromptWidget::GetPromptText() const
{
	// Key only: no wording, and nothing is shown while hidden inside the basket.
	return UCatrunInputBindings::GetEffectiveKeyLabel(ECatrunInputSlot::Interact);
}

void UCatrunBasketPromptWidget::NativeConstruct()
{
	Super::NativeConstruct();
	SetIsFocusable(false);
	// Letter only: the authored underline/plate images are never shown.
	if (WidgetTree)
		WidgetTree->ForEachWidget([](UWidget* Widget)
		{
			if (Widget && Widget->IsA<UImage>()) Widget->SetVisibility(ESlateVisibility::Collapsed);
			if (auto* Border = Cast<UBorder>(Widget)) Border->SetBrushColor(FLinearColor::Transparent);
		});
	SetPromptActive(false);
}

void UCatrunBasketPromptWidget::SetPromptActive(bool bActive)
{
	const auto* Pawn=GetOwningPlayerPawn();
	const auto* Actions=Pawn ? Pawn->FindComponentByClass<UCatrunBasketInteractionComponent>() : nullptr;
	if (Actions && Actions->BasketPhase!=ECatrunBasketPhase::Outside) bActive=false;
	if (bActive && PromptText) PromptText->SetText(GetPromptText());
	SetVisibility(bActive ? ESlateVisibility::HitTestInvisible : ESlateVisibility::Collapsed);
}
