"""Shot-only upper wall plan from hall_probe01; no Unreal calls or asset creation."""

OWNER_TAG = 'CineHallFill20261202'
FOLDER = 'Cinematics/OpeningEnding/HallFill'
SHOT_TAGS = {
    'CAM_O_C06_GateFromHall': 'CineHallFill_C06',
    'CAM_E1_04_HallWide': 'CineHallFill_E1_04',
}
WALL_200 = '/Game/Environment/Stage3/FinalGuard/Meshes/SM_S3_Wall_200'
WALL_100 = '/Game/Environment/Stage3/FinalGuard/Closures/SM_S3_Wall_200_Cut_100x30'


def tiles():
    """Use native 200/100 cm widths and 300 cm heights without stretching stonework.

    C06: back the visible gate-arch gaps, 5 cm behind the gate frame's rear plane.
    E1_04: continue the existing north wall above z=300, including over its opening.
    No ceiling spans the hall. These are filming extents, not gameplay boundaries.
    """
    groups = (
        ('C06', 'CAM_O_C06_GateFromHall', 'S3_Wall_0036', -4635., 3),
        ('E1_04', 'CAM_E1_04_HallWide', 'S3_Wall_0030', -2930., 2),
    )
    for group, shot, material_source, y, rows in groups:
        for row in range(rows):
            for column in range(8):
                width = 200 if column < 7 else 100
                yield {'label': f'CINE_HallFill_{group}_R{row}_C{column}',
                       'shot': shot, 'shot_tag': SHOT_TAGS[shot],
                       'material_source': material_source,
                       'mesh': WALL_200 if width == 200 else WALL_100,
                       'location': (-1000. + column * 200., y, 300. + row * 300.),
                       'scale': (1., -1., 1.), 'width': width}
