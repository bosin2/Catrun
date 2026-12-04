# Cutscene media preparation

Root owns this directory; Claude owns Blender, and the managed Codex actor owns Unreal consumers and sequences.

`prepare_illustrations.py` reads the eleven existing papyrus PNGs and prepares individual motion clips. It does not edit originals or import game assets. The vertical caught-cat image pans down, the wide command image pans right, and the bell-response cut has a short zoom punch. These movement choices follow `Docs/Design/CutsceneIllustrations.md`; small zoom amplitudes are editable implementation values.

Inventory only (safe during an engine/build run):

    python Scripts/CineSets/CutsceneMedia20261203/prepare_illustrations.py --run Run_inventory01

Encode after coordinating the shared heavy slot:

    python Scripts/CineSets/CutsceneMedia20261203/prepare_illustrations.py --run Run_motion01 --render

Output stays in a new `D:/CatrunCandidates/CutsceneMedia/Run_*` directory. The encoder takes the main editor lock, uses two CPU encoder threads, and checks actual frame count, dimensions, FPS, pixel format, duration, source preservation, and output hashes. It never overwrites a run.

These are **motion parts, not a completed cinematic**. No generic dissolve is labelled a watercolor wipe. The actual shared wipe, sound mix, actual 3D footage and four capture-matched paintings remain required before final assembly. All eleven source images are below 4K; scaling a video does not change that fact.

Timing arithmetic: the six independent opening illustrations total 12 seconds. With the documented 1-second I6 hold and 11-second 3D/OP00 lead, media is 24 seconds before the documented 2-second menu reveal. The optional one-second shortening of OP_03 remains undecided. Keep it an explicit assembly choice; do not silently change the design to 25 seconds. OP_04a → OP_04b remains a hard cut at the bell sound. Source durations are 30fps integers to avoid cumulative rounding drift.
