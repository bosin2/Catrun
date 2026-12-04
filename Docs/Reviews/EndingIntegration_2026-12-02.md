# Ending integration audit — 2026-12-02

21:26 update: the additive `OnFinalGateOpening` event described below is implemented and accepted after build09/tests07 (210 actual Catrun passes, including three new event/lifetime/ownership tests). The integration boundaries remain pending.

Scope: confirmed `Docs/Design/OpeningEnding.md` E1/E2/E3 requirements. This audit does not choose hidden ending C, final marker coordinates, guard placement, or final art/timing approval. Existing tutorial and Stage3 gate presentation stay intact until an explicit replacement/handoff contract is implemented and tested.

## Current reusable implementation

| Requirement | Existing contract | Important limit |
|---|---|---|
| First A/B overlap wins | `UCatrunEndingChoiceComponent::BeginChoice`, `OnChoiceSelected`, `AbortChoice` | Explicit local pawn and two assigned boxes; rejects activation while already inside; selection is not ending completion. Ten native tests pass in tests05. |
| Previously seen / skip policy | FlowSession `CanSkipOpening/CanSkipEnding`, `MarkOpeningSeen/MarkEndingSeen` | Return from mark is request acceptance; checkpoint state indicates durable result. Metadata survives New Game and process restart. |
| AI/time/presentation suspension | `UCatrunPuzzleSuspension`, `ReserveStagePresentation`, `ShouldHideGameplayPresentation` | Single-owner leases; native-only suspension acquisition; HUD follows existing common policy and preserves user settings. |
| Exit cinematic ownership | `UCatrunExitTransitionComponent::AcquireExitLease`, `RememberOwnedViewTarget`, `ReleaseExitLease` | Bundles input, movement, suspension, flow reservation and camera restoration. Release(false) does not mean input-only release. |
| Gate presentation phases | `FinalReveal.OnPhaseChanged`, puzzle id `S3_FinalGate` | Disabled, contended or cancelled reveal paths can still open the gate without an Opening phase. It is not a universal gate event. |
| E2 camera and set | `Scripts/CineSets/author_stage3.py` and current Stage3 camera actors | Framing has current screenshot evidence; positions remain proposals and no final sequence bindings are claimed. |

## Concrete missing event

`ACatrunStage3Objectives::bFinalGateOpen` currently means that the **opening procedure has started**, not that the mesh has finished moving. Existing timing includes an unlatch delay of0.35 seconds and3.45 seconds total. A BP multicast `OnFinalGateOpening` is being added to the normal and reveal-fallback paths so BP can subscribe without per-frame polling. It must fire exactly once after coherent state is committed, preserve current timings and tolerate callbacks that re-enter or end the actor. This is an additive notification, not a change to gate cinematics.

## Integration boundaries still requiring implementation

1. FinalReveal owns input and suspension when opening starts. Immediately taking an ExitLease or presentation reservation is rejected. The ending director needs a deliberate completion/handoff contract that preserves existing fallback and cancellation behavior; merely binding Opening and acquiring a second owner is incorrect.
2. At E1 completion, the player must regain control while retaining E2's fixed quarter-view. Existing ExitLease releases the whole bundle. An ending-specific lease should separate player control from presentation lifetime and restore only state it still owns. AI/time behavior after selection and cancellation recovery need a documented contract before implementing those transitions.
3. The legacy FinalExit calls `CompleteCurrentStage` and shows the existing final completion card. That is a separate path from gate opening and could collide with E3-A if both remain active. Current saved BP/instance behavior needs direct inspection before replacement.
4. Final gate-card visibility, H1 upper-wall group visibility, sequence playback, media/epilogue/credits, and exact seen-state completion boundaries are not yet wired. Existing prototype cameras and hidden markers do not establish a working ending.

Code evidence: `Source/Catrun/Interaction/CatrunStage3Objectives.h/.cpp`, `CatrunPuzzleRevealComponent.h/.cpp`, `CatrunPuzzleSuspension.h/.cpp`; `Source/Catrun/LevelFlow/CatrunLevelFlow.h/.cpp`, `CatrunExitTransitionComponent.h/.cpp`, `CatrunPlayHUD.cpp`, `CatrunEndingChoiceComponent.h/.cpp`; `Scripts/Stage3/build_map.py`. Independent read-only audit by check_local_collab; implementation and runtime evidence are recorded separately in `CodexClaude_Collaboration_2026-12-02.md`.
# 2026-12-02 21:56 E2 deferred-exit correction

The previous initial-overlap guard could reject a player who had already moved outside both choices while `FScopedMovementUpdate` still retained an old positive overlap cache. `AlreadyInside` now always uses the existing exact current-pose Chaos query, removing only the stale-cache early return. No tick, timer, lease, map position or ending policy changed.

`DeferredExitUsesCurrentGeometry` verifies both a moved player and a moved box: stale positive cache demonstrably remains, activation succeeds, no selection is inferred, deferred exit clears the cache, and the next real B entry emits exactly one choice. Existing geometry/lifecycle tests remain intact.

build10 passed; `tests08_ending_choice` passed **11 actual tests, zero warnings/failures/skips**. Latest DLL SHA `7845C9E9B48323582DFB9A36B76E26F3147E02C3689AD3DA3EE6FF3DB9BE7A67`. Actual Claude independently reviewed the source/test and found no blocking regression (`claude_e2_overlap_review.md`). The full tests07 suite is historical evidence from the previous DLL; this batch used the focused affected suite.

Residual integration constraint: moving outside, activating, and re-entering the same volume within one deferred scope may produce no fresh BeginOverlap because the cached pair never ended. A future director must activate after its placement settles; this patch does not invent deferred-event polling or E1→E2 ownership policy. Real Stage3 E2 volumes/director remain unwired.

