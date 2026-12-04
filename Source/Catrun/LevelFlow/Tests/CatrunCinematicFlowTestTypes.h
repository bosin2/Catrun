#pragma once
#include "CoreMinimal.h"
#include "LevelFlow/CatrunCinematicFlowComponent.h"
#include "Interaction/CatrunPuzzleRevealComponent.h"
#include "CatrunCinematicFlowTestTypes.generated.h"

UCLASS(Transient)
class UCatrunCinematicFlowTestObserver : public UObject
{
    GENERATED_BODY()
public:
    int32 OutcomeCount = 0;
    int32 IdleCount = 0;
    int32 EpilogueCount = 0;
    int32 SequenceFailureCount = 0;
    UFUNCTION() void EpilogueRequested(int32 Id, ECatrunEnding Ending) { ++EpilogueCount; }
    UFUNCTION() void SequenceFailed(FText Reason) { ++SequenceFailureCount; }
    TFunction<void(ECatrunCinematicPhase)> DuringPhase;
    TFunction<void(ECatrunPuzzleRevealPhase)> DuringReveal;
    UFUNCTION() void RevealChanged(FName Puzzle, ECatrunPuzzleRevealPhase Phase, int32 Session)
    {
        if (DuringReveal) DuringReveal(Phase);
    }
    UFUNCTION() void PhaseChanged(ECatrunCinematicPhase Phase, int32 Id, ECatrunEnding Ending)
    {
        if (Phase == ECatrunCinematicPhase::Outcome) ++OutcomeCount;
        if (Phase == ECatrunCinematicPhase::Idle) ++IdleCount;
        if (DuringPhase) DuringPhase(Phase);
    }
};
