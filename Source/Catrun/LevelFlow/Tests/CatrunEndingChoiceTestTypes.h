#pragma once

#include "CoreMinimal.h"
#include "LevelFlow/CatrunEndingChoiceComponent.h"
#include "CatrunEndingChoiceTestTypes.generated.h"

/** Reflected receiver for the same multicast events exposed to an authored E2 Blueprint. */
UCLASS(Transient)
class UCatrunEndingChoiceTestObserver : public UObject
{
    GENERATED_BODY()
public:
    int32 Choices = 0;
    int32 OtherListenerOverlaps = 0;
    ECatrunEnding LastEnding = ECatrunEnding::None;
    TFunction<void()> DuringChoice;

    UFUNCTION() void Chosen(ECatrunEnding Ending)
    {
        ++Choices;
        LastEnding = Ending;
        if (DuringChoice) DuringChoice();
    }

    UFUNCTION() void OtherOverlap(UPrimitiveComponent* Component, AActor* Actor, UPrimitiveComponent* OtherComponent,
        int32 BodyIndex, bool bFromSweep, const FHitResult& SweepResult)
    {
        ++OtherListenerOverlaps;
    }
};
