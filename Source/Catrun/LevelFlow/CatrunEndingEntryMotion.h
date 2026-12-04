#pragma once

#include "CoreMinimal.h"

class ACharacter;

/** E1 capsule motion only. Sequencer keeps the embedded turn until frame 208;
 * then its root-to-held transform is transferred once through the actual mesh
 * relative basis. No staging-marker teleport and no automatic root extraction.
 */
class CATRUN_API FCatrunEndingEntryMotion
{
public:
    bool Begin(ACharacter* InPlayer, double InWalkCm, const FTransform& StepRoot,
        const FTransform& HeldRoot, FText& Failure);
    bool Advance(double DisplayFrame, FText& Failure);
    void Reset();
    bool HasConsumedEndpoint() const { return bConsumed; }
    static bool MakeActorDelta(const FTransform& MeshRelative, const FTransform& StepRoot,
        const FTransform& HeldRoot, FTransform& OutDelta);

private:
    bool MoveSupported(const FTransform& Target, FText& Failure);
    TWeakObjectPtr<ACharacter> Player;
    FTransform Entry, LastOwned, ActorDelta;
    double WalkCm = 0, WalkApplied = 0, PreviousFrame = 0;
    bool bConsumed = false;
};
