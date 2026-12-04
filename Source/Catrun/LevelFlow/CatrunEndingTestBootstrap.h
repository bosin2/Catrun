#pragma once
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "CatrunEndingTestBootstrap.generated.h"

/** Explicit development-map setup; never participates in the production Stage3 world. */
UCLASS()
class CATRUN_API ACatrunEndingTestBootstrap : public AActor
{
    GENERATED_BODY()
public:
    ACatrunEndingTestBootstrap();
    UPROPERTY(EditInstanceOnly, BlueprintReadWrite, Category="Ending Test") bool bEnableTestSetup = false;
    UPROPERTY(VisibleInstanceOnly, BlueprintReadOnly, Category="Ending Test") bool bReady = false;
    UPROPERTY(VisibleInstanceOnly, BlueprintReadOnly, Category="Ending Test") FString SetupFailure;
    static bool IsEndingTestWorld(const UWorld* World);
private:
    virtual void BeginPlay() override;
    virtual void EndPlay(const EEndPlayReason::Type Reason) override;
    void Prepare();
    void Fail(const FString& Reason);
    FTimerHandle PrepareTimer;
    double StartedAt = 0.;
};
