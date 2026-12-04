# BlackCat Final78 ending clips — design + run brief (2026-12-02, Claude)

Reference: `C:/Users/whghk/Catrun/Saved/AgentCollaboration/20261202/blackcat_final78_source_brief.md` (source/hash/schema/FBX contract). Requirement: `Docs/Design/OpeningEnding.md` E1 (line 80: 4–5.5 s ears perk + look back; line 85: 16.5–18 s held gaze on Maou, slow tail; line 149: preserve look/mesh/78 bones).

## Scope
- **Source:** `C:/Users/whghk/Desktop/CastleKit/BlackCat/Final/SK_BlackCat_Final.blend`
  - SHA256 `07a220d70764ff0cda34e77da3344797847b77547de8df7aa88a5eb6df8c3327`
  - `ARM_BlackCat_Final` / `SK_BlackCat_Final`, 78 bones, 7,485 vertices, 14,910 triangles, 7 material slots, **no shape keys (recorded explicitly as 'absent')**
  - exactly the 11 original actions (an exact name set, no prefix exceptions)
- **UE witnesses (read-only hash before/after):**
  - `Content/Characters/BlackCat/Final/Meshes/SK_BlackCat_Final.uasset` `9b5b3cf9…`
  - `Skeletons/SKEL_BlackCat_Final.uasset` `d3e475cd…`
- **Not used:**
  - Refine108/Compact clips (`AN_PortalCine_StartleLookBack`)
  - The elevator Production01 `author.py` is never imported or run. Only needed functions were **copied** into `ecat_common.py`. Its ground/ring/platform QA is **not** reused: these clips have their own gates.
- **Not changed:** character mesh/rig/weights/UV/materials, scenes/LevelSequences, Stage3 map, H5, E2, undecided design items, paid generation.

## Files (this folder only)
| File | Role |
|---|---|
| `ecat_common.py` | Copied helpers + armature-space `rotate_about`/`delta_rotation`, `ease_out_back`, `bump`, the strengthened `signature()`, UE hash witnesses |
| `author.py` | Opens the source, bakes 3 new actions, saves a work blend into a NEW folder (refuses if the path exists) |
| `qa_export.py` | Per-frame gates for the new clips only; animation-only FBX export only if every gate passes; never saves |
| `reimport.py` | Fresh Blender: reimports each FBX, compares every frame |
| `verify_preservation.py` | Fresh Blender: source vs saved work blend after reload; UE witnesses |
| `render_review.py` | EEVEE full-clip 30 fps silent MP4 from 2 angles + stills; in-memory camera/light/world, original materials, never saved |

## Actions (30 fps; root fixed at Idle f1; four paws planted on Idle f1 footprints; never returns to front Idle)
| Action | Frames | Use |
|---|---|---|
| `AN_BlackCat_Ending_LookBackGaze` | f1–91 (91 samples, exactly 3.0 s) | Continuous working action: turn f1–46 + hold f46–91, **f46 shared** |
| `AN_BlackCat_Ending_EarPerkLookBack` | f1–46 (1.5 s) | = continuous f1–46, for the E1 4–5.5 s shot |
| `AN_BlackCat_Ending_HeldGazeTail` | f1–46 (1.5 s), loopable | = continuous f46–91, for the E1 16.5–18 s shot (f46 == f1) |

### Turn f1–46 (cartoon timing)
| Frames | Action | Intent |
|---|---|---|
| 1–4 | Idle stance, breathing | stillness before the sound |
| 5–10 | **Ears PERK: rotate toward vertical/medial 14° + swivel the opening outward/back toward the sound 55°**, small overshoot | ears lead; never flattened (QA gate) |
| 6–20 | Tail reaction flick (≤7° at the tip, no scale puff) | small alert |
| 9–15 | Counter-anticipation, head/neck 6° the other way | wind-up |
| 13–27 | Successive breaking: lumbar/spine/chest from f13, neck f14, head f15; ease-out-back ~15% overshoot, settled ~f31 | the body shares the turn, so the neck alone does not twist |
| 16–22 | Blink (lids blend to the Sleep closed-lid pose and back) | classic head-turn blink |
| 16–32 / 22–36 | Look up 9° / curious tilt 7° | looking at a taller Maou |
| 18–32 | Ears come round from the sound (55°) to the subject (12°) | attention passes to the eyes |
| 30–46 | Tail and breath blend into the hold loop's phase 0 | f46 is the very same pose object as hold f1 |

**Proposed turn (recorded in the manifest):** about 118° toward the cat's left (`--side left`, +X/ear_L) = lumbar 6 + spine 12 + chest 20 + neck 38 + head 42. Neck + head = 80°. This is a first proposal from the rest skeleton, **not** the Refine 120° figure. It must be confirmed against the source joint range and silhouette in `render_review.py`, and adjusted if needed.

### Hold f46–91
- The held look-back pose: pitch 9°, tilt 7°, ears erect 14° and swivel 12°.
- One breath cycle per 45 frames. The `breath_*` bones interpolate between Idle f1 and the Idle frame where they move most.
- Slow sideways tail S-wave travelling base→tip (6° at the base, rising toward the tip), plus a 2.5° tip curl.
- One small ear-tip twitch.
- Whole periods, so f91 == f46 and the hold loops.

### Side
`--side left` turns toward the cat's +X/ear_L side. The play mesh uses component yaw −90 and the FBX axis conversion, so the side that reads correctly in Stage3 `CAM_E1_03_CatFaceCU` must be checked by root on the real framing. If wrong, rerun with `--side right` into a new folder.

## Preservation contract (`ecat_common.signature`, compared before/after in author and again after reload)
- **Geometry:** vertices, edges, faces, face material index/smooth, every UV layer, every non-internal mesh attribute (name, domain, type, data hash).
- **Skinning:** vertex groups and all weights.
- **Shape keys:** full data if present; explicitly `{'absent': True}` for this source.
- **Modifiers:** all RNA settings (pointers by name), or explicitly `'absent'`.
- **Constraints:** object and pose-bone constraints.
- **Materials:** diffuse colour, node RNA settings, input defaults, **node links**, and **image bytes** (packed data SHA, or file SHA + existence).
- **Rig:** 78-bone name/parent/rest matrix/head/tail/deform/inherit/connect.
- **Objects:** transforms, parents and parent inverses.
- **Actions:** every key, handle, handle type and easing of the exact 11 original actions.
- **Files:** source file SHA pre/post (author and verify); UE mesh/skeleton `.uasset` SHA pre/post.

## Run order (root only, own lock, background Blender 5.2; each step must print its OK marker and exit 0)
Pick a NEW folder, e.g. `C:/Users/whghk/Catrun/SourceArt/Cinematics/BlackCatEnding/Run_<yyyymmdd_HHMMSS>_<uuid8>`.
```
set S=C:\Users\whghk\Catrun\Scripts\CineSets\BlackCatEnding20261202
set B="C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
%B% --background --factory-startup --disable-autoexec "C:\Users\whghk\Desktop\CastleKit\BlackCat\Final\SK_BlackCat_Final.blend" --python-exit-code 1 --python %S%\author.py -- --out <OUT>
%B% --background --factory-startup --disable-autoexec "<OUT>\SK_BlackCat_EndingE1.blend" --python-exit-code 1 --python %S%\qa_export.py -- --out <OUT>
%B% --background --factory-startup --disable-autoexec --python-exit-code 1 --python %S%\reimport.py -- --out <OUT>
%B% --background --factory-startup --disable-autoexec --python-exit-code 1 --python %S%\verify_preservation.py -- --out <OUT>
%B% --background --factory-startup --disable-autoexec "<OUT>\SK_BlackCat_EndingE1.blend" --python-exit-code 1 --python %S%\render_review.py -- --out <OUT>
```
Markers: `ECAT_AUTHOR_OK`, `ECAT_QA_EXPORT_OK`, `ECAT_REIMPORT_OK`, `ECAT_PRESERVATION_OK`, `ECAT_REVIEW_OK`.

## Gates (game cm = native m × 200; worst frame + bone recorded for every metric)
**qa_export** (all frames of all 3 actions; FBX export happens only if every gate passes):
- all bone matrices finite
- root loc/rot == Idle f1 (≤ 1e-4)
- every bone's pose scale == Idle f1 (≤ 1e-6)
- each paw **world** position ≤ 0.05 cm and world rotation ≤ 0.5° from its Idle f1 footprint; per-frame paw drift ≤ 0.05 cm
- lowest mesh point ≥ Idle − 0.3 cm
- ears never flatten (head-local tip height ≥ rest − 0.15 cm, splay ≤ rest + 0.15 cm)
- turn end |heading| ≥ 100°; head-vs-chest twist ≤ 95°

**Seams:**
- continuous f46 == turn f46 == hold f1
- continuous f1–46 == turn and f46–91 == hold (≤ 1e-5)
- hold loop position f46 == f1 (≤ 1e-5)
- velocity jump at the hold loop and at turn→hold ≤ 1.5 × the largest frame-to-frame velocity change inside the hold

**reimport** (fresh process, all frames):
- 78-bone hierarchy equal, 1 action, exact range, 30 fps, armature scale 1
- joint and rest joint error < 0.001 game cm
- skinning component error < 1e-4
- no non-finite values

**verify_preservation:**
- signature equal (source vs reloaded work blend)
- source SHA as expected
- UE witnesses unchanged
- counts 78 / 7,485 / 14,910 / 7
- source has exactly the 11 actions; work blend has the 11 + exactly the 3 new actions

## Unreal import note (not done here)
- Animation-only onto `/Game/Characters/BlackCat/Final/Skeletons/SKEL_BlackCat_Final`, into a NEW folder.
- Settings: no mesh, no skeleton or reference-pose update, `import_uniform_scale=1`, `convert_scene=True`, `convert_scene_unit=True`, `force_front_x_axis=False` (brief section 6).
- The actor/component offsets (0,0,−24), yaw −90 and scale 2 are not baked into the clips.

## Limits / honest status
- **Not run.** No Blender in this session; only Python syntax was checked. Rotation signs (left turn, ear perk/swivel, look up) were reasoned from rest coordinates (−Y forward, +Z up, ear_L at +X). The QA gates and `render_review.py` must confirm them. All angles are first-pass values to tune after the review video.
- **Front paws:** chest yaw moves the shoulders; the paws are re-planted with the copied 2-bone FABRIK. If `paws_planted_world` fails, lower chest yaw to about 15° and give the difference to spine.
- **Skin:** the source already shows small skin self-intersections in some poses (elevator `skin_intersections.json`). New-pose neck/body penetration and tail flips are **not** gated numerically here. They must be judged on the review video, and no "zero intersection" claim is made.
- **Expression:** with no shape keys, expression comes from ears, head, eyelids and tail only. There's no slow "trust blink" in the hold loop because it would repeat every 1.5 s; a separate clip can be proposed.
- **Not claimed:** user art approval, Stage3 camera framing, Unreal import/playback, full UE mesh roundtrip.
