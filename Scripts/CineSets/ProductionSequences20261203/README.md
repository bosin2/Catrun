# Production sequence authoring

The five active layouts follow `Docs/Design/OpeningEnding.md`, the 2026-12-03 opening correction, and the E1 StepTurn/live-player decisions. Time ranges are half-open at 30 fps with a 24,000 Hz tick resolution. Each asset starts at local frame zero.

| Key | Asset | Source world | Frames | Delivery |
|---|---|---|---:|---|
| field | LS_Opening_Field | Cine_Field | 300 | Opening 0–10 s, night, ends on the kneeling hug, MRQ |
| e1 | LS_Ending_MaouArrive | Stage3 | 600 | Live arrival |
| a | LS_Ending_A_Leave | Stage3 | 225 | Live threshold through whiteout |
| b | LS_Ending_B_Stay | Stage3 | 210 | Live hand contact through cheek rub |
| day | LS_Ending_A_FieldDay | Cine_Field | 75 | Prerendered daylight insert, outcome A 7.5–10 s |

**Opening first.** Use the existing Cine_Field. The latest user direction ends the 3D opening with Maou **remaining on her knees and hugging the cat**. No standing up, carried walk, hall entrance, blanket wrapping or cloak-peeking follows it. `hall` is removed from the active plan; historical source assets and the existing Stage3 level are preserved. The field requires reviewed `KneelHug` and `HeldInArms` inputs. Claude's actual pose inspection found the old `LiftHug` misses the cat at pickup and lacks room for it at the final hug, so that ending clip is not silently reused. Frames 225–284 perform the hug and 285–299 hold its final pose, keeping the previous ten-second 3D envelope. The side-medium view continues through the final hug instead of the old standing/crane shot. Actual hand contact and kneeling continuity still require runtime visual evidence.

The media owner appends the matched OP_00 paint transition after field frame 299 and handles the 2 s B transition after its seven live seconds. OP_00 must match the final kneeling hug in Cine_Field, not the superseded C06 hall capture. Stage3 plays the daylight insert as media. The rendering owner applies the established N3/D1 settings in the render world and verifies actual output size. This tool authors the field lightning peak at frame 126, an opening black hold/fade and the A whiteout, with audio fades disabled.

## Read the plan

From the main checkout, the following commands print JSON to stdout. They perform no writes and use no editor.

```powershell
python -B Scripts/CineSets/ProductionSequences20261203/author.py
python -B Scripts/CineSets/ProductionSequences20261203/author.py --template e1
python -B Scripts/CineSets/ProductionSequences20261203/author.py --check $reviewedGuardPath
```

The plan lists every cut, motion window, existing clip path, required movement range, missing action and pending visual check. The template pins the actual saved map and existing base cat packages. Null values request real inputs from the corresponding owner. Separate editorial action names may use the same reviewed source clip if its motion is appropriate. The disk-only check lists missing or changed inputs together and exits 2 if the guard is incomplete.

## Author one candidate

Use the existing serialized runner from a local PowerShell after the engine owner takes the slot. Supply a fresh label; the guard's `runner_label` must match. Write the reviewed guard under the collaboration run directory, outside Content. The runner creates the output receipt under `Saved/CineSets20261202/<label>/production_sequence.json`.

```powershell
$guardFile = (Resolve-Path $reviewedGuardPath).Path
$job = Get-Content -Raw -LiteralPath $guardFile | ConvertFrom-Json
$env:CATRUN_SEQUENCE_MODE = $job.mode
$env:CATRUN_SEQUENCE_GUARD = $guardFile
$env:CATRUN_SEQUENCE_GUARD_SHA256 = (Get-FileHash -LiteralPath $guardFile -Algorithm SHA256).Hash
try {
    & ./Scripts/CineSets/run.ps1 -Mode cmd -Script ProductionSequences20261203/author.py -Label $job.runner_label -BackupStage3:($job.mode -eq 'place')
} finally {
    Remove-Item Env:CATRUN_SEQUENCE_MODE,Env:CATRUN_SEQUENCE_GUARD,Env:CATRUN_SEQUENCE_GUARD_SHA256 -ErrorAction SilentlyContinue
}
```

Each `author` call creates only `/Game/Cinematics/OpeningEnding/ProductionSequences20261203/Run_<label>/<asset>`. A receipt records actual binding GUIDs, placed actor object paths, cut ranges, package SHA256s, map hash and outstanding scene checks. A different process must reload and evaluate the new sequence. If a run fails after saving, retain its package and receipt for diagnosis. Retries use a fresh label.

### Guard inputs

- `staging_evidence` and each `review` are objects with an absolute evidence file `path` and its `sha256`. Identify the selected staging, endpoints, facing and source/UE clip disposition in that evidence. Package SHA256s refer to the actual `.uasset` bytes.
- `maou_actor` names an actual placed cinematic skeletal actor in the selected world. `maou_mesh` pins its package path and SHA256. Stage3’s two hidden Maou staging markers and the field mannequins are reference coordinates. The placement owner supplies a real Maou at the chosen blocking before this tool creates possessables. The 17 accepted structural clips come from the animation-scale readback, which did not approve materials or expressions.
- The field binds its original-scale-corrected `SCALE_Cat_PlayMesh` and checks the Final BlackCat skeletal mesh. `HeldInArms` is a required reviewed clip input; do not substitute cloak-peeking or carried-walk motion. The scene/attachment owner must connect the actual hand/arm contact supplied by Claude and keep Maou kneeling. The ending always binds the placed playable `S3_Player` and runtime possession override described below.
- `paths` maps exactly the keys shown by the plan to rows `[displayFrame,x,y,z,roll,pitch,yaw]` in centimetres/degrees. Each list includes the specified first and last picture. Supply additional keys for held poses, acceleration, contact and turns. The author uses linear interpolation between keys and preserves scale. Field cast, lantern and moving camera paths are in world coordinates and target unparented movable roots; the scene owner must resolve the new held-cat contact/attachment before authoring. There are no opening gate or hall-entry paths. E1's final camera key matches the placed quarter camera transform. Runtime player displacement starts with six zero values and is relative to its live entry state in parent axes. Scene owners must resolve the entry-dependent walk, contact and camera framing before claiming runtime coverage. The saved cat marker 550 cm from gate centre is outside the 400 cm trigger disk.
- `clip_inputs` pins the full package path, SHA256 and review evidence for each unassigned action. `base_cat_sha256` pins the shipped Walk/Idle when used. Both immutable Author04 packages are checked against their recorded hashes. Exported clips must share the actual actor's skeleton and RateScale 1. Motion tracks skip notifiers so they do not emit gameplay/perception events. Any missing clip, actor, mesh, required curve or hash stops the command before creating the asset.
- E1 has **zero pawn transform tracks**. The native owner supplies a pinned JSON `prewalk_contract` with `owner="native"`, `swept_from_live_entry=true`, `sequencer_pawn_transform=false`, `forward_frames=[60,120]` and a pinned `implementation` file. The native consumer owns the pivot transfer and the initial walk from the actual approach position and heading. A/B alone accept `player_delta` curves. Verify the actual sweep, start position, facing, camera composition and E2 control across representative live entries.
- The E1 `stepturn_contract` identifies the exact reviewed UE package. It has `asset`, `sha256`, `source_action="AN_BlackCat_Ending_StepTurnToMaou"`, `source_reviewed=true`, `ue_fresh_readback=true`, `source_keys=44`, `consume_frame=208` and `rate_fps=30`. Each of `source_blend`, `source_fbx`, `source_review`, `ue_readback` and `consumer_implementation` pins the corresponding actual file. Include the transformed source pivot/endpoint and native token contract with that evidence. StepTurn must retain its embedded root with automatic root-motion extraction and force-root-lock disabled. Opus rejected the StepTurn01 source for foreleg folds and stiff turning. The guard rejects those blend bytes. Runtime single-consume, contact and gaze checks remain open.

## Place and bind the live endings

`place` only accepts all three individually authored receipts against the current Stage3 hash. The engine owner invokes the same runner with `-BackupStage3`. The guard is `{"schema":1,"mode":"place","runner_label":"<fresh label>","map_sha256":"<current hash>","receipts":{"e1":{"path":"...","sha256":"..."},"a":{"path":"...","sha256":"..."},"b":{"path":"...","sha256":"..."}}}`. The author checks the current backup, unique labels and tags, clip and sequence bytes and existing actor transforms, and rechecks the map and lock immediately before saving. Placement never updates an existing actor. If staging changes, regenerate the affected candidate against the saved scene and coordinate the next integration with the map owner.

| Native field | Level actor label | Level actor tag |
|---|---|---|
| Arrival | CINE_Ending_E1 | CatrunEndingE1 |
| LeaveOutcome | CINE_Ending_A | CatrunEndingA |
| StayOutcome | CINE_Ending_B | CatrunEndingB |

All three actors disable autoplay, random start, hide player/HUD, camera-cut suppression and input suppression. They use loop count 0, start 0, play rate 1 and pause at end. Supply these actor references, the real choice boxes and validated epilogue consumer to `UCatrunEndingSequenceComponent`. `FirstCamera` is `CAM_E1_01_CatOTS_Low`, `QuarterView` is `CAM_E2_QuarterView_Fixed`, and `PresentationCameras` is the union of the cameras returned by the three receipts. The sequences have no spawnables or nested shots.

The root binding tag is **CatrunEndingPlayer**. There is precisely one per live sequence. The native bridge must verify `FindNamedBindings(TEXT("CatrunEndingPlayer"))` returns one root ID, call `SetBindingByTag(TEXT("CatrunEndingPlayer"), {PossessedCharacter}, false)` before evaluation and check `GetSequencePlayer()->GetBoundObjects(Id)` resolves exclusively to the local possessed character. The GUID is allocated by the engine and recorded per asset. The actor-level animation track resolves its sole skeletal component, `CharacterMesh0`. The bridge must also validate each camera binding and preserve unrelated overrides on disarm.

E1 LookBack occupies [120,165), StepTurn [165,208), and unchanged HeldGaze [208,599). At 208, the consumer must transfer the pivot-aware endpoint once into the actual actor in the same evaluation as HeldGaze starts. StepTurn f44 and HeldGaze f1 represent the shared boundary. The source duration is 43 intervals. Do not add root displacement to the actor during StepTurn or key a second yaw after it. On frame 599 only the live-player animation has relinquished control. Maou and quarter camera evaluate through [599,600). The native bridge pauses E1 at its natural end, checks restoration of the original gameplay animation instance for E2, retains Maou/camera for the successor and restores owned preanimated state in reverse order on abort/teardown.

## Current evidence and remaining checks

The saved camera inventories are `Saved/CineSets20261202/stage3_axes01/stage3_axes.json` and `field03/field_report.json`. The field close camera moved in `field_frame_codex01/field_camera_report.json`. HallWide's pitch became −10° in `hall_pitch01/hall_pitch_report.json`; original axes reports predate that save. Historical map hashes are Stage3 `eea813ac50bad5a31ba89a7c7f793aa4fd8e7d3141505c5fd869243282865813` and field `4f0ab4da9dbb55333638b32fac52db37bb29fdbf02aa63ae6217ed5966ec5664`. The command uses the current reviewed map hash in its guard.

For each candidate, test the actual map, camera, animation and media paths. Check the field horizon and depth in the chosen shots, C03/C08 crop, the full HallWide turn, pre/post root and paw continuity, handshake/lift contact, horizontal and vertical gaze to the final animated Maou face, the facial pose under the veil, E2 WASD, both branch triggers, abort restoration and the matched epilogue frame. Keep the actual head/eye and foot samples alongside full-frame motion reviews. A valid package readback establishes authored data. The visual, control and media checks need runtime evidence.
