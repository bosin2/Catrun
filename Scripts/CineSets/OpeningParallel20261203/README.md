# Opening parallel integration, 2026-12-03

Fresh content only; existing Cine_Field and Desktop opening packages are preserved.

- Author: `author_opening.py`; saved run `opening_parallel02` imports KneelHug07's opening KneelReach/Hug/Held and CatFront05 CrouchTremble/Alert/HissSwat78. Sequence is 450 frames at 30 fps. Carrier placement and cat initial rotation use KneelHug07. Three sequence material overrides select the existing morph-capable ending clones. The early C05 position moves to a front three-quarter view.
- Sequence: `/Game/Cinematics/OpeningEnding/OpeningParallel20261203/Run_opening_parallel02/LS_Opening_Field`.
- Capture: `film_opening.py`, run `opening_parallel_film02`. All 450 saved sequence frames captured through D3D12 in a hidden game process. This is frame-by-frame evaluation, not a natural-playback performance benchmark or MRQ supersampling.
- Mask: `export_mask.py`, run `opening_mask02`, uses the actual shared watercolor HLSL surface probe twin. Its red channel is Cover, with the same default look values and smoothstep progression as the native UI wipe. 30-frame and 9-frame masks are rendered, not generic dissolves. Slate/UI-path validation remains separate.
- Assembly: `assemble_opening.py` uses the first 420 field frames, one-second OP00 watercolor transition, the published illustration durations (2.4, 2.2, 2.4, 1.2, 1.4, 2.4 seconds) and one-second OP06. Total 840 frames/28 seconds. OP04a to OP04b is a hard cut. The longer field section preserves the authored animation timing. Last 30 field frames' fade-to-black is replaced in the edit by OP00.
- Consumer: `author_consumer.py` creates a new Widget Blueprint derived from the existing native OpeningPlayer, actual FileMediaSource, UI movie material and OP06 image; it does not alter MainMenu startup. Root owns final automatic-start/replay wiring. `film_consumer.py` exercises actual movie natural completion and repeat skip on the real menu, with isolated profile saves.

Known content limits: OP00/OP06 are existing scene-description illustrations rather than capture-matched paintovers. No artist approval is implied. The new optional OpeningHugHold02 source was received after the full render and intentionally does not replace this integrated candidate mid-run.

Every run has a new label. Use `run_parallel.ps1`, `-FreshPackageRoot /Game/Cinematics/OpeningEnding/OpeningParallel20261203/Run_<label>` for commandlet authoring. Native builds must wait for all live Unreal run owners to exit.

## Integrated correction after the complete first pass

`opening_consumer_runtime01/opening_runtime.json` passed all 17 actual-movie checks: natural 28-second decoding, first-view skip refusal, shared watercolor reveal, menu restoration, isolated seen-save acceptance and explicit replay skip. These tests manually instantiated the consumer; root subsequently saved native automatic/replay wiring into MainMenu.

The full first-pass sheet exposed an unreadable green foreground in C03/C04. `correct_close_cameras.py` creates a fresh sequence/material only (`Run_opening_parallel03`), moves those two cameras above the nearby grass, points them at the cat and sets f/11 with measured focus distance. Every grass actor stays present. The same new sequence masks only `Collar_Red`, `Bell_Gold`, `Bell_Clapper` for the pre-gift 3D story section; source meshes and existing maps stay unchanged.

The corrected all-frame render is `opening_parallel_film03`; assembly revision02 creates a separate `Opening_parallel02.mp4`. Selected existing rain is provided by `Scripts/CatAudioDirector/OpeningParallel20261203/prepare_selected_rain.py`, with source provenance and hash preservation in `Saved/CatAudioDirector/OpeningParallel20261203_02/rain_mux.json`. Rain plays 0–15 seconds, fades over 13.5–15 seconds, and the remaining 15–28 seconds are exact PCM silence. No provider, BGM generation, outdated gate sound, or gameplay sound event is involved. Measured WAV peak is -7.94 dBFS; listening was not performed.

Final consumer saved successfully in `Run_opening_consumer02` (native exit 0, protected files unchanged). Exact class: `/Game/Cinematics/OpeningEnding/OpeningParallel20261203/Run_opening_consumer02/WBP_OpeningPlayer.WBP_OpeningPlayer_C`. Its `MS_Opening` points to `Content/Movies/CatrunOpening20261203/Opening_parallel02.mp4`, SHA256 `ee64b50aa6d8fa5030b0810d039a4f35f3c0504cf282e65f505ab0bdc5caccc7`. FFprobe confirms 840 H.264 frames, 1920×1080 at 30 fps, 28 seconds, and 48 kHz stereo AAC lasting 28 seconds. Root owns the final saved MainMenu class replacement and automatic-start test.

The completed movie's 2-second interval sheet is `Saved/CineSets20261202/opening_assembly_parallel02/complete_movie_sheet.png`. The first two samples are black by the published storyboard: 0–3 seconds black with rain, then 3–5 seconds fade-in. This is intentional, not a failed camera capture. Corrected C03/C04 now show the cat's eyes and body while all existing grass remains present.
