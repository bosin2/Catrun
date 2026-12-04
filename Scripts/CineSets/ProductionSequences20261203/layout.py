"""OpeningEnding editorial layout. All ranges are 30 fps, start inclusive, end exclusive."""

FIELD = "/Game/Maps/Cinematic/Cine_Field"
HALL = "/Game/Maps/Stage3"
PLAYER = "CatrunEndingPlayer"
DEST = "/Game/Cinematics/OpeningEnding/ProductionSequences20261203"
CAT = "/Game/Characters/BlackCat/Final/Animations/"
A04 = "/Game/Cinematics/BlackCatEnding/Run_20261203_Author04UE01/Animations/"
MAOU = "/Game/Characters/Maou/CodexCandidate_20261202_animationscale01/Animations/"
MAOU_REPORT = "Saved/AgentCollaboration/20261202/maou_import/maou_animationscale_verify01/maou_animation_candidate_report.json"

# Windows marked 'fit' traverse the nonloop action exactly once. 'native' retains
# source speed for the fixed LookBack/StepTurn seams and true looping actions.
SPECS = {
    "field": ("LS_Opening_Field", FIELD, 300, [
        (0, 150, "CAM_O_C03_CatEyeCU"), (150, 180, "CAM_O_C04_LanternSweep"),
        (180, 300, "CAM_O_C05_SideMedium")], [
        ("cat", 0, 150, "CrouchTremble", "native"), ("cat", 150, 180, "Alert", "fit"),
        ("cat", 180, 225, "HissSwat", "fit"), ("cat", 225, 285, "HeldInArms", "fit"),
        ("cat", 285, 300, "HeldInArms", "end_pose"),
        ("maou", 150, 180, "LanternWalk", "native"), ("maou", 180, 225, "KneelReach", "fit"),
        ("maou", 225, 285, "KneelHug", "fit"), ("maou", 285, 300, "KneelHug", "end_pose")]),
    "e1": ("LS_Ending_MaouArrive", HALL, 600, [
        (0, 60, "CAM_E1_01_CatOTS_Low"), (60, 120, "CAM_E1_02_SlowDolly_Start"),
        (120, 165, "CAM_E1_03_CatFaceCU"), (165, 255, "CAM_E1_04_HallWide"),
        (255, 345, "CAM_E1_05_MaouMedium"), (345, 435, "CAM_E1_06_KneelSide"),
        (435, 495, "CAM_E1_07_MaouFaceCU"), (495, 540, "CAM_E1_08_CatReverseCU"),
        (540, 600, "CAM_E2_QuarterView_Fixed")], [
        ("cat", 0, 60, "Idle", "native"), ("cat", 60, 120, "Walk", "native"),
        ("cat", 120, 165, "LookBack", "native"), ("cat", 165, 208, "StepTurn", "native"),
        ("cat", 208, 599, "HeldGaze", "native"),
        ("maou", 0, 165, "MaouIdle", "native"), ("maou", 165, 213, "Run", "native"),
        ("maou", 213, 255, "SuddenStop", "fit"), ("maou", 255, 345, "CatchBreath", "fit"),
        ("maou", 345, 435, "EndingKneelReach", "fit"), ("maou", 435, 600, "ReachIdleE1", "native")]),
    "a": ("LS_Ending_A_Leave", HALL, 225, [
        (0, 30, "CAM_E3A_01_PawThreshold"), (30, 120, "CAM_E3A_02_MaouFaceCU"),
        (120, 225, "CAM_E3A_03_OverMaouToLight")], [
        ("cat", 0, 225, "Walk", "native"), ("maou", 0, 30, "ReachIdleA", "native"),
        ("maou", 30, 120, "EndingWithdrawNod", "fit"), ("maou", 120, 225, "WatchLeave", "native")]),
    "b": ("LS_Ending_B_Stay", HALL, 210, [
        (0, 120, "CAM_E3B_01_HugMedium"), (120, 210, "CAM_E3B_02_CheekRubCU")], [
        ("cat", 0, 30, "TouchHand", "fit"), ("cat", 30, 120, "Lifted", "fit"),
        ("cat", 120, 210, "Purr", "native"), ("maou", 0, 30, "ReachTouch", "native"),
        ("maou", 30, 120, "LiftHugCat", "native"), ("maou", 120, 210, "HugNuzzleCat", "native")]),
    "day": ("LS_Ending_A_FieldDay", FIELD, 75, [(0, 75, "CAM_EA_FieldDay_CatByRock")], [
        ("cat", 0, 75, "FieldStand", "native")]),
}

# Required review-supplied world-space paths. Only these placed actors may receive
# transform tracks. The live gameplay pawn never gets an absolute transform track.
# Each path covers exactly its declared range, inclusive first and last picture.
PATHS = {
    "field": {"maou": (150, 299), "cat": (225, 299),
              "Lantern_Light_Placeholder": (150, 299), "Lantern_Prop_Placeholder": (150, 299),
              "CAM_O_C05_SideMedium": (180, 299)},
    "e1": {"maou": (0, 599), **{label:(0,599) for _,_,label in SPECS['e1'][3]}},
    "a": {"maou": (0, 224)}, "b": {"maou": (0,209)}, "day": {},
}

# Native owns every E1 pawn transform from actual gate entry through E2.
# A/B use reviewed displacements from the player's actual branch entry.
PLAYER_PATH = {"a": (0, 224), "b": (0, 209)}

MARKERS = {FIELD: ["Field_Rock_CatSpot", "SCALE_Mannequin_Kneel_C05", "SCALE_Mannequin_170cm"],
           HALL: ["CINE_MQ_Cat_Spot", "CINE_MQ_Maou_RunStart_Standing", "CINE_MQ_Maou_KneelSpot"]}
ACTORS = {"e1": ("CINE_Ending_E1", "CatrunEndingE1"),
          "a": ("CINE_Ending_A", "CatrunEndingA"), "b": ("CINE_Ending_B", "CatrunEndingB")}

def known_clip(role, action):
    if role == "maou" and action in ("EndingKneelReach", "ReachIdleE1", "ReachIdleA", "EndingWithdrawNod", "WatchLeave", "ReachTouch", "LiftHugCat", "HugNuzzleCat"):
        return None  # Pinned isolated ending cast with cold readback and facial curves.
    if role == "maou" and action == "KneelHug":
        return None  # New opening motion: require its actual reviewed import in clip_inputs.
    if role == "maou":
        return MAOU + "A_Maou_" + ("Idle" if action == "MaouIdle" else action)
    if action in ("Walk", "Idle"):
        return CAT + "AN_BlackCat_" + action
    return {"LookBack": A04 + "AN_BlackCat_Ending_EarPerkLookBack",
            "HeldGaze": A04 + "AN_BlackCat_Ending_HeldGazeTail"}.get(action)


PENDING = {
    "field": ["N3 set/lighting and rainfall in MRQ", "lightning and lantern exposure",
              "Maou stays kneeling while hugging; cat/arm contact and visible cat",
              "wet crouch, response and swat contact", "final kneeling hug frame for OP_00 paint transition"],
    "e1": ["live cat blocking from actual gate approach; branch-control handoff",
           "corrected C03/C08 and readable full StepTurn in HallWide", "single root consume at frame 208",
           "animated head/face horizontal and vertical eyeline, feet, endpoint and loop",
           "Maou visible mouth/veil, breath, reach and actual scene appearance"],
    "a": ["runtime threshold entry and continuous paw travel to light",
          "sad-to-smile facial pose", "whiteout to daylight video continuity"],
    "b": ["runtime hand contact, lift trajectory, paw/cloth contact and cheek rub",
          "mouth smile under opaque veil", "open gate light and matched first epilogue frame"],
    "day": ["D1 field preset, same rock, stance and final-frame EP_A1 overlay"],
}
