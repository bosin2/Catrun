SUPERSEDED: Latest user chose attached style and new compositions; see ../20261204_Opening_v9_ReferenceComposition/HANDOFF.md.

# Opening v8: original game model + sparse doodle ink
This supersedes generated-cat v7. The user explicitly requires actual game-model geometry, not reference-image regeneration, plus simpler doodle treatment.

Use Opening/ eight PNGs as one set. Cat is NOT generated: same original SK_BlackCat_Final.blend (snapshot OriginalGameCat.blend) is rendered for every shot. Existing rig actions and cameras vary; OP02 uses a rotation-only carried pose on original bones. No vertex/remesh/rest-bone or bone-scale edits. Geometry hash before/after and all eight shots matches; source file hash unchanged. Material-only deterministic ink preserves projected regions; uniformly fit to layout with a foreground-hand occlusion in OP00. Bell/collar hidden via material/line filtering before OP04a. See model_proof.json and composite_proof.json.

Backgrounds ONLY use built-in imagegen, simplified sparse brown doodles, no cats. CatInk and CatRenders preserve reproducible intermediate layers. Final composite is never fed back to imagegen. Reproduce through render_model.py (Blender 5.2) and composite_ink.py (Pillow/Numpy/Scipy). Source script provenance: Scripts/CineSets/OpeningInk20261204.
Freestyle API reference used for render-only face filtering: https://docs.blender.org/manual/sl/5.3/render/freestyle/view_layer/line_set.html

Claude owns integration. Update eight opening inputs together, including OP06 end image and MenuMatchedImage together; preserve newer 3D/motion/audio. No movie, Unreal or source-game integration performed. Final transition alignment is not verified here. This file is a handoff, not confirmed CCCC delivery.
