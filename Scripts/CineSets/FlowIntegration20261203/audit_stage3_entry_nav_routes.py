"""Read-only saved Stage3 NavMesh routes to the final-gate trigger region.

Queries the saved S3_Player location to twelve explicit destinations 350 cm
from the final-gate center. This characterizes saved NavMesh connectivity and
route approach directions only; it is not live player input, CharacterMovement,
post-puzzle entry distribution, or production staging proof. Saves no package.
"""
import hashlib
import json
import math
import os
from pathlib import Path
import traceback
import unreal as u

ROOT = Path(u.Paths.project_dir()).resolve()
RUN = Path(os.environ['CINESET_RUN']).resolve()
OUT = RUN / 'stage3_entry_nav_routes.json'
REPORT = {
    'schema': 'stage3_saved_nav_route_samples_v1',
    'status': 'saved-map NavMesh query; not live entry or CharacterMovement proof',
    'map': '/Game/Maps/Stage3',
    'packages_saved': 0,
    'live_entry_evidence': False,
    'character_movement_simulated': False,
    'checks': [],
    'ok': False,
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def vec(value):
    return [float(x) for x in value.to_tuple()]


def main():
    assert not OUT.exists(), 'Choose a fresh run label; preserve prior evidence.'
    map_path = ROOT / 'Content/Maps/Stage3.umap'
    protected = [map_path] + list((ROOT / 'Config').glob('*.ini'))
    before = {str(p): sha(p) for p in sorted(set(protected)) if p.is_file()}
    try:
        level = u.get_editor_subsystem(u.LevelEditorSubsystem)
        assert level.load_level('/Game/Maps/Stage3'), 'Stage3 failed to load.'
        world = u.get_editor_subsystem(u.UnrealEditorSubsystem).get_editor_world()
        actors = u.get_editor_subsystem(u.EditorActorSubsystem).get_all_level_actors()
        by_label = {a.get_actor_label(): a for a in actors}
        cat = by_label['S3_Player']
        left, right = by_label['S3_FinalGate_Leaf_L'], by_label['S3_FinalGate_Leaf_R']
        gate = (left.get_actor_location() + right.get_actor_location()) * 0.5
        nav = u.NavigationSystemV1.get_navigation_system(world)
        assert nav, 'No UNavigationSystemV1 in saved Stage3 editor world.'
        REPORT.update({
            'gate_center_cm': vec(gate),
            'source_actor': cat.get_actor_label(),
            'source_location_cm': vec(cat.get_actor_location()),
            'source_class': cat.get_class().get_path_name(),
            'navigation_system': nav.get_class().get_path_name(),
            'nav_building': bool(u.NavigationSystemV1.is_navigation_being_built(world)),
            'sample_definition': {
                'target_radius_from_gate_cm': 350.0,
                'target_count': 11,
                'angles_deg': list(range(15, 180, 15)),
                'note': 'Front-side radial destinations are samples, not measured gameplay entries.'
            }
        })
        for angle in range(15, 180, 15):
            theta = math.radians(angle)
            target = u.Vector(gate.x + 350.0 * math.cos(theta),
                              gate.y + 350.0 * math.sin(theta), gate.z + 26.2)
            path = u.NavigationSystemV1.find_path_to_location_synchronously(
                world, cat.get_actor_location(), target, cat)
            if not path:
                REPORT['checks'].append({'angle_deg': angle, 'target_cm': vec(target),
                                         'path_object': False, 'valid': False})
                continue
            points = path.get_editor_property('path_points')
            point_rows = [vec(p) for p in points]
            length = float(path.get_path_length()) if path.is_valid() else None
            approach_yaw = None
            if len(point_rows) >= 2:
                dx = point_rows[-1][0] - point_rows[-2][0]
                dy = point_rows[-1][1] - point_rows[-2][1]
                approach_yaw = math.degrees(math.atan2(dy, dx))
            REPORT['checks'].append({
                'angle_deg': angle,
                'target_cm': vec(target),
                'valid': bool(path.is_valid()),
                'partial': bool(path.is_partial()),
                'path_length_cm': length,
                'last_segment_yaw_deg': approach_yaw,
                'path_points_cm': point_rows,
            })
        REPORT['nav_reachable_count'] = sum(1 for row in REPORT['checks']
            if row.get('valid') and not row.get('partial'))
        REPORT['sample_count'] = len(REPORT['checks'])
        REPORT['ok'] = len(REPORT['checks']) == 11 and bool(REPORT['navigation_system'])
    except Exception:
        REPORT['error'] = traceback.format_exc()
    finally:
        REPORT['protected_before'] = before
        REPORT['protected_unchanged'] = all(Path(p).is_file() and sha(Path(p)) == h
                                             for p, h in before.items())
        REPORT['ok'] = bool(REPORT['ok'] and REPORT['protected_unchanged'])
        REPORT['limits'] = [
            'Destinations are synthetic radial samples; saved S3_Player is not the actual post-puzzle pawn state.',
            'NavMesh paths do not simulate keyboard input, CharacterMovement, dynamic final-gate collision, or animation foot contact.',
            'Route directions and reachability are diagnostic only; production entry/camera/gaze gates remain pending.',
            'No actor or package is changed or saved.'
        ]
        OUT.write_text(json.dumps(REPORT, indent=2), encoding='utf-8')
        print('CINESET_STAGE3_NAV_ROUTES', REPORT['ok'])
    if not REPORT['ok']:
        raise RuntimeError(REPORT.get('error', 'Saved-map NavMesh route probe failed.'))


main()
