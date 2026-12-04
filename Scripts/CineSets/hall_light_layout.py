"""H4 white-light card candidate; staging/intensity need D3D12 review, not final art.

Based on saved Stage3 gate bounds and the verified OutsideGround component.
Does not load a world or change any asset. Preview shots are a review contract,
not Sequencer wiring or permission to open/move the existing gameplay gate.
"""

OWNER_TAG = 'CineHallLightCandidate20261202'
ASSET_ROOT = '/Game/Cinematics/Sets/HallLightCandidates'
FOLDER = 'Cinematics/OpeningEnding/HallLightCandidates'
PLANE_MESH = '/Engine/BasicShapes/Plane'

# Provisional screen background, 400 cm beyond the gate centre. Its lower edge
# sits above OutsideGround (-190 cm) and below the threshold, without collision.
CARD_CENTER = (-250., -4950., 600.)
CARD_WIDTH = 1200.
CARD_HEIGHT = 1400.
CARD_ROLL = 90.
COLOR = (1., 1., 1.)
EMISSIVE_MULTIPLIER = 8.  # candidate linear material multiplier, not lumens

PREVIEW_SHOTS = (
    'CAM_E1_01_CatOTS_Low',
    'CAM_E1_02_SlowDolly_Start',
    'CAM_E3A_03_OverMaouToLight',
)

# Cached world facts are checked against the freshly loaded map before any write.
GATE_XY = (-250., -4550.)
GATE_LABELS = ('S3_FinalGate_LowerFrame', 'S3_FinalGate_UpperFrame')
PRESENTER_LABEL = 'S3_Polish_Presenter'
OUTSIDE_COMPONENT = 'OutsideGround'
