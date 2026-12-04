#pragma once

#include "CoreMinimal.h"
#include "Interaction/CatrunPuzzleRevealComponent.h"
#include "CatrunStage3ObjectivesTestTypes.generated.h"

/** Reflected receiver exercises the same opening multicast exposed to Blueprint. */
UCLASS(Transient)
class UCatrunStage3ObjectivesTestObserver : public UObject
{
    GENERATED_BODY()
public:
    int32 Openings = 0;
    TFunction<void()> DuringOpening;
    TFunction<void(ECatrunPuzzleRevealPhase)> DuringRevealPhase;

    UFUNCTION() void Opening()
    {
        ++Openings;
        if (DuringOpening) DuringOpening();
    }

    UFUNCTION() void RevealPhase(FName PuzzleId, ECatrunPuzzleRevealPhase Phase, int32 SessionId)
    {
        if (DuringRevealPhase) DuringRevealPhase(Phase);
    }
};
