# Claude opening delivery adapter

Creative owner: Claude. This script only assembles explicit delivered media and selected local sounds. It does not design cameras, movement, lighting, cuts, or cue timings, generate audio, access providers, launch Unreal, replace current assets, or change gameplay hearing.

Default execution prepares a validated command plan. Prior exports are retained in `export01` and `export02`; the currently adopted frame manifest is `final_delivery02.json`. A final frame delivery and event anchors are required even for a successful plan; an incomplete template intentionally fails early.

```powershell
python -B Scripts/CatAudioDirector/ClaudeOpening20261203/assemble_delivery.py --template D:/Catrun/Saved/CatAudioDirector/ClaudeOpening20261203/delivery_template.json
python -B Scripts/CatAudioDirector/ClaudeOpening20261203/assemble_delivery.py --manifest D:/path/to/claude_final_delivery.json --run plan01
# Only after final delivery: use a NEW run name to execute the same validated plan.
python -B Scripts/CatAudioDirector/ClaudeOpening20261203/assemble_delivery.py --manifest D:/path/to/claude_final_delivery.json --run export01 --execute
```

## Required input contract

- `schema`: `claude-opening-delivery/1`; `creative_owner`: `claude_blender`; `final_frames`: true; nonempty `delivery_reference` identifying Claude's actual final delivery.
- `fps`: 30. Other FPS is rejected; the adapter does not infer retiming.
- `lead.directory`: absolute directory; `pattern`: e.g. `f%04d.png`; `first_index`; positive `count`.
- `lead.frames`: one ordered record per actual frame, each with `index`, absolute `path`, `sha256`. No gaps, duplicates, truncated tail or inferred 3D duration. Every PNG is hash checked, verified readable, and must be 1920×1080.
- `illustrations`: `reuse_current_exact` by default. The eight existing motion MP4s from `opening_assembly_parallel02` are reused with frame counts 30, 72, 66, 72, 36, 42, 72, 30 (14 seconds total). Thus final length is **delivered 3D length + 14 seconds**; the adapter does not interpret “36 seconds” as total versus lead length. The supplied lead count settles this.
- Optional replacement `illustrations` list must retain the eight IDs/order and supply each explicit `path`, `sha256`, `frames`, `incoming_wipe_frames` (0, 9 or 30). Replacement media must already match its requested length; no invented trimming/stretching/motion.
- `anchors`: named **absolute output frame** positions, including end-exclusive cue endpoints. Valid range is 0 through total frames. There are no inferred offsets from the old 24/28-second versions.
- `audio.mix_gain_db`: explicit finite nonpositive master gain. No automatic normalization.
- Each `audio.cues` entry: unique safe `id`, selected `source_id`, `start_anchor`, `end_anchor`, `trim_seconds`, `gain_db`, `fade_in_seconds`, `fade_out_seconds`, explicit boolean `loop`. The source path/hash comes only from current `selection_final.json` + `manifest.json`. Nonloop cues cannot exceed available input; only sources marked loopable can repeat.
- Every previously agreed opening source must be used or explicitly listed in `audio.omitted` with Claude's reason: rain_loop, thunder_distant, cat_meow_small, lightning, footsteps_grass, cat_hiss, cloak_swish, armor_clank, wildcat_meow_distant. This is a completeness check, not a requirement to restore abandoned actions.
- `audio.deferred.bell_small` remains explicit. Bell is unselected; touch/hug are not selected source IDs and fail validation. A real selected cloth source can be attached to Claude's actual contact/clothing anchor, but no impact is invented. No BGM is requested or supplied by this adapter.

The default illustration joins copy the current pipeline: 30-frame incoming watercolor on OP00; nine-frame incoming watercolor on later illustrations except OP04b, which is a hard cut. Outgoing final frame is frozen over the incoming mask, so joins do not shorten the timeline. The masks are the actual shared HLSL probe exports in `opening_mask02/cover30_*` and `cover9_*`; the red channel is Cover. This preserves the existing mask behavior, not a generic dissolve.

## Preservation and evidence

All output lives in a fresh `Saved/CatAudioDirector/ClaudeOpening20261203/<run>` directory. FFmpeg uses `-n`. Existing `Opening_parallel02.mp4`, all inputs, selected audio, masks and shared material are hash pinned. Execution rechecks inputs and output frame count/audio length, writes `assembly.json`, and never updates a consumer or map. Encoding is H.264 CRF18 with AAC192k stereo 48kHz, matching the prior assembly settings. Source channels are mapped to stereo for the mix; cue and master gains remain explicit.

The existing OP00/OP06 artwork is not a verified capture-matched paintover. Reusing it is technical continuity, not new art approval. Numeric/file checks are not listening approval. Source audio provenance and historical choices: `Saved/CatAudioDirector/OpeningClaudeInventory20261203/inventory.json`. Historical rejected gate/hall/standing events are never restored automatically.

## Authored hiss and touch frame replacements

`replace_delivery_frames.py` prepares the next delivery from the hash-pinned adopted02 manifest. Claude rejected open09 (`0318310a`) for hiss framing and floating touch. Await the accepted open10 delivery; its interval is explicitly **[660,878)**, end-exclusive: frames **660–877**, 218 frames including the hiss lead-in. The other 945 lead frames remain byte-identical, including the adopted open08 opening range. This supersedes the earlier two-subrange plan. Lead length stays 1163 frames; final movie stays 1583 frames at30fps. Audio cues, anchors, gains, illustrations and watercolor joins remain unchanged.

The current input template is `Saved/CatAudioDirector/ClaudeOpening20261203/replacement_template_open10.json`. It intentionally has `final_frames:false`, an empty source folder and no invented hashes. Claude's actual handoff must fill ordered source frame records, source rendering receipt path/hash and `delivery_reference`. One or more ordered, nonoverlapping source subranges may cover exactly [660,878); every subrange has its own successful, hash-pinned rendering receipt. Current combined preparation retains open10 frames660–667 and731–877 (155 frames), while awaiting a corrected hiss delivery668–730 (63 frames). Open10 alone is not adopted because its hiss is occluded. Local source indexing can start at zero or the global frame number through explicit `source_first_index`. Earlier templates are historical preparation; no open09 assembly was produced.

```powershell
# After the actual final frame handoff only:
python -B Scripts/CatAudioDirector/ClaudeOpening20261203/replace_delivery_frames.py --manifest D:/Catrun/Saved/CatAudioDirector/ClaudeOpening20261203/replacement_delivery03.json --run adopted_frames03 --execute
python -B Scripts/CatAudioDirector/ClaudeOpening20261203/assemble_delivery.py --manifest D:/Catrun/Saved/CatAudioDirector/ClaudeOpening20261203/adopted_frames03/delivery.json --run export03 --execute
```

The replacement helper creates new hardlinks and never writes image contents. Treat these links as read-only; do not edit linked PNGs. It rejects gaps, overlaps, changed prior frames, changed timing/audio, failed rendering receipts or unexpected ranges before creating output. A successful preparation writes `replacement.json` with 218 replacement/945 preserved frames and input hashes. Final export remains a separate operation. Compare the new `selected_sfx.wav` hash to `export02/selected_sfx.wav` to confirm the unchanged audio mix after export.
