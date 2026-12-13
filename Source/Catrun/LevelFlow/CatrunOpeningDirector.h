#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Blueprint/UserWidget.h"
#include "CatrunOpeningDirector.generated.h"

class UCatrunOpeningPlayerWidget;
class UButton;

/** Small native control owned exclusively by the opening director. */
UCLASS()
class CATRUN_API UCatrunOpeningReplayWidget : public UUserWidget
{
    GENERATED_BODY()
public:
    UButton* GetReplayButton() const { return ReplayButton; }
protected:
    virtual TSharedRef<SWidget> RebuildWidget() override;
private:
    UPROPERTY(Transient) TObjectPtr<UButton> ReplayButton;
};

/** Opt-in MainMenu integration. Keeps the existing menu and owns only its presentation widgets. */
UCLASS(Blueprintable)
class CATRUN_API ACatrunOpeningDirector : public AActor
{
    GENERATED_BODY()
public:
    ACatrunOpeningDirector();
    UPROPERTY(EditAnywhere,BlueprintReadWrite,Category="Opening") bool bAutoStart=true;
    /** 2026-12-13 user: the MainMenu "replay opening" button is removed. Kept as a switch, off. */
    UPROPERTY(EditAnywhere,BlueprintReadWrite,Category="Opening") bool bShowReplayButton=false;
    UPROPERTY(EditAnywhere,BlueprintReadOnly,Category="Opening") TSubclassOf<UCatrunOpeningPlayerWidget> OpeningClass;
    UPROPERTY(EditAnywhere,BlueprintReadOnly,Category="Opening") TSubclassOf<UUserWidget> MainMenuClass;
    UFUNCTION(BlueprintCallable,Category="Opening") void ReplayOpening();
protected:
    virtual void BeginPlay() override;
    virtual void EndPlay(const EEndPlayReason::Type Reason) override;
private:
    void PollMenu();
    bool StartPresentation(bool bReplay);
    UFUNCTION() void OpeningFinished(bool bCompletedPlayback,FText Failure);
    FTimerHandle MenuTimer;
    float WaitingSeconds=0;
    bool bAttemptedAutomatic=false;
    UPROPERTY(Transient) TObjectPtr<UCatrunOpeningPlayerWidget> Opening;
    UPROPERTY(Transient) TObjectPtr<UCatrunOpeningReplayWidget> ReplayControl;
    TWeakObjectPtr<UUserWidget> ExistingMenu;
};
