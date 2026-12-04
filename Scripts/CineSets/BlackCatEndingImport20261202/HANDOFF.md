# BlackCat Ending: isolated UE import preparation

2026-12-03 00:35 update: root explicitly authorized new corrected source outputs at
`D:/CatrunCandidates/BlackCatEnding/Run_20261202_Author03`. The importer now admits only
immediate `Run_*` children of this exact base or the original project source base.
This is not a migration of originals and changes no preservation, visual, matrix,
hash or seal gate. The full updated synthetic suite passes **31/31**, including the
original28 and three candidate-root tests; evidence `codex_importer_fixtures_05.json`
SHA256 `a1af196a6ff41c4bb278bb7aa9d07e49f82ae3997f2f60eae15ad2e6502c7d2f`.
Report04 retains one new fixture-only mock argument error, fixed in05 without a
production threshold change. No actual source acceptance, seal or import exists.
Separate T003 flow work has now run a read-only UE saved-asset audit and native
build/tests; the earlier no-UE statement below describes the importer review pass.

Reviewed 2026-12-03 KST by `codex_review` under the explicit renewed TEAM.md / CODEX_UNREAL.md authorization. Code and pure-Python validation are complete for this review pass. No UE/Blender process, import, asset save or map edit was performed by Codex. Claude alone owns Blender; Codex owns Unreal through the shared runner after source gates pass. Root owns runner changes. The previous Esc-era pause and root-only execution prose are superseded by the current task cards.

`test_fixtures.py` executed 28 synthetic tests with 0 failures / 0 errors. Evidence: `Saved/AgentCollaboration/20261202/cccc/codex_importer_fixtures_03.json`. These test contract rejection, all78/all46 reflection/scale/deformation, conditional exact100 hypothesis, leaf-bone seam failure, and the actual importer failure path with test doubles (zero saves and cvar restoration). They are not native UE API or asset validation. Earlier fixture reports01/02 are retained; report01 exposed two fixture expectation errors, corrected without changing production thresholds.

## Current blockers before execution

1. `Run_20261202_Author02` passes source numeric/reload/FBX gates but was explicitly REJECTED by Claude visual QA on2026-12-03: forearm twist and chest folding from~f17 through hold. Do not seal/import Author02. Await fresh Author03 under verified Fable5.2 and repeat all source/visual gates. Author01 failed source QA and also must not be imported.
2. Exact `scale_matches_idle_with_exact_original_blink_exception` is required, plus source/work provenance, original Idle/Sleep frame1, exactly32 Lid bones, fixed f16–22 weights, positive finite envelopes and measured scale errors <=1e-4. All other source checks must literally be true. Roundtrip must explicitly measure every frame/bone and fps_base1. No generic scale/blink gate can substitute.
3. Python fixtures passed; actual UE execution is still pending. Native calls were reviewed against local UE5.8 headers/source. In particular, source timing reads `data_model_interface`, not the deprecated `data_model` upgrade pointer. The new combination remains runtime-unverified. At initial live check, existing interactive UnrealEditor PID18264 occupied the project; preserve it and coordinate before a runner launch.
4. Full matrix equivalence may expose existing skeleton/source basis or nonuniform-scale issues. Such failure must remain a failure. Do not increase tolerances or apply actor/component compensation to force success.

## Scope and gates

Only `AN_BlackCat_Ending_EarPerkLookBack` and `AN_BlackCat_Ending_HeldGazeTail`, 46 samples each, are imported. The 91-sample `LookBackGaze` action is required source evidence but is not imported.

`prepare.py` is pure Python and checks author preservation, source numeric QA, all three FBX roundtrips, reload preservation, exact source/work/FBX/QA hashes, original11/new3 action sets, and full78 matrices. It additionally requires a Codex acceptance JSON written only AFTER independently reading Claude's actual visual report, artifacts and four native exit0 logs. Schema2 seals embed that decision and evidence hashes, exact delivery fingerprints, and hashes of every current importer Python module. Empty/partial importer inventories fail. Editing importer/source/evidence after sealing invalidates the seal. A valid schema is not itself an art judgment.

Acceptance fields: `reviewer="codex_review"`, `visual_reviewer="claude_blender"`, `status="accepted_for_isolated_import"`, exact `source_fingerprints`, `process_exit_codes` for reload/qa/reimport/review all integer0, `full_motion_reviewed=true`, `review_method` either `realtime_playback` or `all_temporal_samples` (report the actual method), `unresolved_blockers=[]`, and nonempty `evidence_fingerprints` containing the reviewed Claude report, media and process evidence. No real acceptance JSON has been created in this review pass.

Import uses the pinned existing Final78 mesh/skeleton/Idle, not a duplicate mesh. Only the two animations are saved to `/Game/Cinematics/BlackCatEnding/<Run_label>/Animations`. The whole run folder must not exist on disk or in AssetRegistry. Legacy FBX is selected with an explicit `FbxFactory` and recorded/restored Interchange CVar. Animation uniform import scale is100, scene/unit conversion enabled, custom30fps; no mesh/material/texture/physics import, no reference-pose updates, retargeting, root extraction, or root locking.

All78 existing reference joints and parent names verify `C=[100x,-100y,100z]` cm. All46 samples then compare component joint positions and complete deformation matrices:

```
D_expected = C * Pose_source * inverse(Rest_source) * inverse(C)
D_UE       = Pose_UE * inverse(Rest_UE)
```

The handedness reflection is kept as a matrix, never converted directly into a quaternion. Component scale2 used by the game is not baked into the animations. It is applied only when reporting/comparing paw metrics in source game centimeters.

SOURCE and requested COMPRESSED each inspect46×78 bones, finite transforms, source positions, all9 linear deformation components, deformation translation, rotation discrepancy, root T/Q/S against Idle, paws/heading, and both clip seams. A COMPRESSED API request is not proof that an editor process used a cooked codec; reports keep `strict_platform_codec_path_proven=false`.

All bones retain measured Idle local scales outside the exact blink exception. Only the original32 Lid bones in EarPerkLookBack f16–22 may follow the validated original-source blink; HeldGazeTail has no exception. Complete source deformation matrices constrain all bones on every frame, including anisotropic eyelid stretch.

If and only if all46 roots are unit scale, the measured reference root is100, and an exact100 hypothetical root conversion passes **every full78 source gate**, the importer edits only new root translation×100 / root scale copied from Idle. Root quaternions are retained, nonroot local poses must remain exactly identical, and full checks repeat after the edit. A zero root translation cannot alone authorize conversion. No C06 exception, generic scale guess, or actor correction is present.

Fixed pre-execution bounds are recorded in reports: joint and deformation translation0.01 component cm, deformation linear components0.001, rotation0.05deg, non-blink local scale0.001, root translation0.001cm, paw source0.02 game cm, paw footprint/step0.05 game cm and paw rotation0.5deg. Seam poses use0.001cm/0.01deg/0.001scale. Revised seam velocity checks inspect **each of78 bones**, both linear and shortest-arc angular velocity, with source QA's local quadratic boundary estimate / capped adjacent jerk budget (linear floor0.0001 cap0.05 game cm/frame; angular floor0.002 cap0.5 deg/frame). A moving unrelated bone cannot widen another bone's allowance.

Save occurs only after both animations pass SOURCE, requested COMPRESSED, seams, unchanged in-memory reference/Idle, exact registry inventory, and source/protected-file hashes. Save is two individual packages, not transactional; if saving the second package fails, the report records the partial new output and no existing asset is touched. No automatic deletion is attempted.

Fresh verifier is a separate process and performs no importer/controller/save calls. It verifies the exact import report SHA, saved file SHA, source seal, protected originals, all pose gates, and unchanged file bytes. Final status still requires runtime/visual review; no map binding or source appearance approval is claimed.

Protected SHA coverage: all packages under original `Characters/BlackCat/Final`, all project `.umap` files, and existing cinematic `AN_*`/`A_*` animation packages. Mesh/skeleton/Idle additionally have reviewed fixed hashes. The report does not claim hashing every unrelated Content asset.

## Commands for Codex AFTER accepting Claude delivery and coordinating the shared lock

Run from `C:/Users/whghk/Catrun`. These import commands have not been executed. Choose fresh source/run/report names rather than replacing an earlier output. Check live process and lock ownership with Claude; never delete another owner's lock or terminate an unrelated editor.

```powershell
python -B Scripts/CineSets/BlackCatEndingImport20261202/prepare.py --source SourceArt/Cinematics/BlackCatEnding/Run_20261202_Author03 --run Run_20261202_Import01 --acceptance Saved/AgentCollaboration/20261202/cccc/codex_delivery_acceptance.json --output Scripts/CineSets/BlackCatEndingImport20261202/handoffs/Run_20261202_Import01.json
```

After review of the newly created seal and its hashes:

```powershell
$env:BLACKCAT_ENDING_SEAL = 'C:/Users/whghk/Catrun/Scripts/CineSets/BlackCatEndingImport20261202/handoffs/Run_20261202_Import01.json'
$env:BLACKCAT_ENDING_SEAL_SHA256 = (Get-FileHash -LiteralPath $env:BLACKCAT_ENDING_SEAL -Algorithm SHA256).Hash.ToLowerInvariant()
& Scripts/CineSets/run.ps1 -Mode cmd -Script BlackCatEndingImport20261202/import_candidate.py -Label blackcat_ending_import01
```

Require native process exit0 **and** `blackcat_import_report.json` status `saved_requires_fresh_readback`, save count2, all preservation flags true. After that process exits/releases the shared lock:

```powershell
$env:BLACKCAT_ENDING_IMPORT_REPORT = 'C:/Users/whghk/Catrun/Saved/CineSets20261202/blackcat_ending_import01/blackcat_import_report.json'
$env:BLACKCAT_ENDING_IMPORT_REPORT_SHA256 = (Get-FileHash -LiteralPath $env:BLACKCAT_ENDING_IMPORT_REPORT -Algorithm SHA256).Hash.ToLowerInvariant()
& Scripts/CineSets/run.ps1 -Mode cmd -Script BlackCatEndingImport20261202/verify_candidate.py -Label blackcat_ending_verify01
```

Require separate native exit0 and verifier `passed_requires_runtime_visual_review`, with all preservation flags true. Codex executes Unreal only, Claude executes Blender only, serialized by `Saved/ClaudeParallel/editor.lock`. The importer checks that the lock token belongs to the exact commandlet run label. Final D3D12 runtime/visual checks remain separate; no Stage3 sequence binding is authorized here.

## Local API evidence

- `Scripts/ElevatorTransition/import_assets.py:231-350`: executed Final78 animation-only uniform100 / custom30 import and root controller path, SOURCE/COMPRESSED pose APIs, frame/key APIs. No whole module imported or invoked.
- `Scripts/CineSets/maou_import.py:34-76`: explicit FbxFactory task, saveFalse, reference update guards; earlier actual isolated imports executed by root.
- `Scripts/CineSets/MaouImport20261202/maou_pose_checks.py:34-76`: component/reference pose reflection calls, previously executed by root.
- `Engine/Source/Editor/AnimationBlueprintLibrary/Public/AnimPose.h:37-78`: Source vs Raw vs Compressed enum and evaluation options. WORLD means component space, not an actor's game-world transform.
- `Engine/Source/Editor/AnimationBlueprintLibrary/Public/AnimationBlueprintLibrary.h:77-81`: reflected key/track APIs.
- `Engine/Source/Runtime/Engine/Classes/Kismet/KismetSystemLibrary.h:613-640`: reflected console-variable getters.
- New source point mapping independently confirmed by cat explorer's current native uasset rest parser:78 joints/hierarchy, max0.0000509715cm, root identity quaternion/scale100. Runtime reference gates repeat that comparison; this fact alone does not prove animated rotations/deformation.
# Natural78 update, 2026-12-03 01:45 KST

Root explicitly replaced the former100degree agent heuristic with `BLACKCAT_NATURAL78_CONTRACT_v1`, SHA34a74974c58e0fa70878e112be9fa4286ff65a0f9074a7260dc26d0f74aece8b. `natural78.py` validates exact contract/config/definitions, all91frame values and each side's drag/intersection limits. The fresh independent report must be separate from the author measurement and bound in `numeric_qa.contract_measure` with report, report_sha256, schema and work_blend_sha256. `natural78_contract` replaces only the old numeric check; all other prior gates remain. Actual source/mesh measurements and Opus full-motion review remain external prerequisites; report flags do not establish them automatically.

Contract/decision/author measurement/independent measurement bytes join seal fingerprints. Natural78 acceptance explicitly names contract_sha256. UE seam checks use Natural78 only with the validated explicit contract; legacy fixtures retain their prior heading rule. Report07 passes40/40(original31 preserved+9targeted cases), SHA ED68EC80BF1AE04691FDE65C80AF5F7E7B3DD4C80C29DF8549E3B51122EA1627. No actual acceptance/seal/import exists. The independent QA producer has not yet delivered its final report schema; check that result before treating the loader as natively exercised.

Saved Stage3 axes audit proves the unchanged proposed Maou marker is behind the gate-facing cat. The78degree source hold leaves about102degrees nominal horizontal mismatch. Correct scene-side/eyeline/approach and animation-to-choice continuity are explicit adoption gates; a camera cut cannot satisfy them.


## Continuation 02:04 KST

Report08:41/41, original28 retained; SHA4CCDBBDEF7A758FD9AA19186C707E10A30C7006835A39741201A2C4F54E706FD. Explicit independent saved-blend QA schema adapted, all3 action angle inventories and91 raw master deformation samples checked. Real Author04 load_delivery passed in author04_delivery_gate01.json. Opus full source-motion ACCEPT report read; separate hash-bound metadata correction preserves prior evidence. No actual seal/import yet.

Source-matrix projection author04_world_eyeline01.json derives anatomical head-local direction and source/UE reflection. HeldGaze worldyaw-168.000022; hind-pivot yaw UE-103.982441/source+Z103.982441deg. Root recorded BLACKCAT_STEPTURN_ADDENDUM_v1 for NEW action only. Existing3 clips remain immutable. Saved HallWide head/paws fall below frame; authorized pitch-only candidate around-10deg and actual world optical gaze/no-pop remain scene gates.

## Executed isolated import and cold readback, 02:21 KST

The following supersedes the older pending-seal/import statements. Author04 source acceptance is hash-bound in acceptance_author04.json (73a55c247466814f3e897a9f800f2ec3132192d05489bdbb88ca1c2cbb3d4592), seal_author04.json (644c8e9e0e33182daaac6962c4acfcc2d624c44f1f3c79356d631559b2ad8ba7).

blackcat_ending_import01 native0 saved exactly EarPerkLookBack and HeldGazeTail under /Game/Cinematics/BlackCatEnding/Run_20261203_Author04UE01/Animations after all full-frame gates. Import report SHA3d466a01ddb1dd4454ca3995f16e95f9d795d7b1d1fa30c82d23b98a23f4551c. Separate blackcat_ending_verify01 native0 reports passed_requires_runtime_visual_review; SHA1b4965d5b730de1a662964b4d01bad5e15895a57459270fd0ef8e580c64ac3b6. Source/protected/candidate hashes unchanged. No importer code changes or repeated fixture run were needed.

New assets: EarPerkLookBack SHAab9e0b4cd0ef94bc44ecec648fdf2df33c272432d9e555b0c22f287220a62aba; HeldGazeTail SHA9ad78da449f3a88aae38dfdade2a767a7056222a4f0151227d3eb51f706a0f68. Actual UE rendered deformation, runtime cooked codec and production scene binding remain unverified. New StepTurn addendum v2 supersedes the single-hind-step contact schedule; it does not modify these accepted clips or approve scene adoption.
