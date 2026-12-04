"""PNG-first, source-preserving Final78 review. Root launches Blender 5.2 in background.

Load <OUT>/SK_BlackCat_EndingE1.blend with --disable-autoexec, then run this script
with -- --out <direct Run_* child of SourceArt/Cinematics/BlackCatEnding>.
The shared editor.lock must be held throughout. No blend or original asset is saved.
Each of two fixed orthographic views renders f1..91 once at 960 square / EEVEE16.
External FFmpeg makes 135-frame silent review: f1..45 + f46..90 + f46..90.
The closing duplicate f91 is rendered for inspection but excluded from the video.
"""
import argparse
from fractions import Fraction
import json
import math
import pathlib
import shutil
import struct
import subprocess
import sys
import traceback

import bpy
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import ecat_common as C  # noqa: E402

ROOT = pathlib.Path(r'C:/Users/whghk/Catrun').resolve()
AUTHORIZED_OUTPUT = ROOT / 'SourceArt/Cinematics/BlackCatEnding'
LOCK = ROOT / 'Saved/ClaudeParallel/editor.lock'
ACTION = C.NEW_PREFIX + 'LookBackGaze'
NEW_ACTIONS = [ACTION, C.NEW_PREFIX + 'EarPerkLookBack', C.NEW_PREFIX + 'HeldGazeTail']
STILLS = (1, 13, 22, 30, 46, 68, 91)
RENDER_FRAMES = tuple(range(1, 92))
VIDEO_SOURCE_FRAMES = tuple(range(1, 46)) + tuple(range(46, 91)) * 2
SIZE, FPS, SAMPLES, MARGIN = 960, 30, 16, 0.05
FILTER = ('[0:v]split=3[t0][h0][h1];'
          '[t0]trim=start_frame=0:end_frame=45,setpts=PTS-STARTPTS[t];'
          '[h0]trim=start_frame=45:end_frame=90,setpts=PTS-STARTPTS[a];'
          '[h1]trim=start_frame=45:end_frame=90,setpts=PTS-STARTPTS[b];'
          '[t][a][b]concat=n=3:v=1:a=0[v]')


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True)
    parser.add_argument('--ffmpeg', default=shutil.which('ffmpeg'))
    parser.add_argument('--ffprobe', default=shutil.which('ffprobe'))
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    return parser.parse_args(argv)


def lock_witness():
    owner = LOCK / 'owner.txt'
    require(LOCK.is_dir() and owner.is_file(), 'Root must hold shared editor.lock with owner.txt')
    value = owner.read_bytes()
    require(bool(value.strip()), 'Shared lock owner.txt must not be empty')
    return value


def check_lock(expected):
    require(lock_witness() == expected, 'Shared editor lock owner changed during review')


def executable(value, name):
    require(bool(value), name + ' executable is not installed/on PATH')
    path = pathlib.Path(value).resolve(strict=True)
    require(path.is_file(), name + ' executable must be a file')
    return str(path)


def color_settings(sc):
    result = {'view': C._rna(sc.view_settings), 'display': C._rna(sc.display_settings)}
    if hasattr(sc, 'sequencer_colorspace_settings'):
        result['sequencer'] = C._rna(sc.sequencer_colorspace_settings)
    return result


def fixture_guard(sc, arm, mesh):
    require(len(bpy.data.scenes) == 1, 'Only the isolated candidate scene may be loaded')
    require(set(bpy.data.objects) == {arm, mesh}, 'Candidate must contain only original armature and mesh')
    require(not bpy.data.cameras and not bpy.data.lights, 'Existing cameras/lights are not allowed')
    require(sc.camera is None, 'Candidate already has an assigned camera')
    require(not mesh.hide_render and not arm.hide_render, 'Original cat must be render-visible')
    require(not any(layer.material_override for layer in sc.view_layers), 'Material override is forbidden')
    # The original source owns an empty sequence editor; reject actual strips.
    if sc.sequence_editor is not None:
        strips = getattr(sc.sequence_editor, 'strips_all', None)
        if strips is None:
            strips = getattr(sc.sequence_editor, 'sequences_all', None)
        require(strips is not None, 'Cannot inspect existing sequencer strips')
        require(len(strips) == 0, 'Existing sequencer strips are forbidden')
    require(not sc.render.use_multiview, 'Multiview is forbidden')
    require(not sc.render.use_border and not sc.render.use_crop_to_border, 'Render border/crop is forbidden')
    require(getattr(sc, 'compositing_node_group', None) is None, 'Existing compositor is forbidden')
    # Original source can retain use_nodes=True without any compositor tree.
    # configure_render disables compositing; a real active tree remains forbidden.
    require(not getattr(sc, 'use_nodes', False) or getattr(sc, 'node_tree', None) is None,
            'Legacy scene compositor is forbidden')
    trees = list(bpy.data.node_groups)
    legacy = getattr(sc, 'node_tree', None)
    if legacy:
        trees.append(legacy)
    for tree in trees:
        require(tree.bl_idname != 'CompositorNodeTree', 'Existing compositor node group is forbidden')
        require(not any(n.type == 'OUTPUT_FILE' or n.bl_idname == 'CompositorNodeOutputFile'
                        for n in tree.nodes), 'Existing File Output node is forbidden')
    require(not arm.animation_data or not arm.animation_data.nla_tracks, 'Existing armature NLA tracks are forbidden')
    require(len(arm.data.bones) == 78, 'Expected Final78 armature')
    require(sorted(a.name for a in bpy.data.actions) == sorted(C.ORIGINAL_ACTIONS + NEW_ACTIONS),
            'Expected exactly 11 originals and 3 ending actions')
    require(tuple(bpy.data.actions[ACTION].frame_range) == (1.0, 91.0), 'Working action must be f1..91')


def files_witness(work):
    result = {'source': C.sha(C.SOURCE), 'work': C.sha(work), **C.ue_hashes()}
    require(result['source'] == C.SOURCE_SHA256, 'Original blend hash differs from approved source')
    for key, (_, expected) in C.UE_FILES.items():
        require(result[key] == expected, 'Original UE asset hash differs: ' + key)
    return result


def preflight(args):
    out = pathlib.Path(args.out).resolve(strict=True)
    require(out.parent == AUTHORIZED_OUTPUT.resolve() and out.name.startswith('Run_'),
            'OUT must be a direct Run_* child of SourceArt/Cinematics/BlackCatEnding')
    work = out / 'SK_BlackCat_EndingE1.blend'
    require(work.is_file() and work.resolve() == work, 'Saved work blend must be a regular in-run path')
    require(pathlib.Path(bpy.data.filepath).resolve() == work, 'Load the saved work blend before running review')
    require(bpy.app.background and bpy.app.version[:2] == (5, 2), 'Requires background Blender 5.2')
    launch = sys.argv[:sys.argv.index('--')] if '--' in sys.argv else sys.argv
    require('--disable-autoexec' in launch, 'Launch Blender with --disable-autoexec')
    require('--enable-autoexec' not in launch and '-y' not in launch, 'Autoexec enable flags are forbidden')
    require(not bpy.context.preferences.filepaths.use_scripts_auto_execute, 'Automatic script execution must be disabled')
    qa = out / 'QA'
    require(qa.is_dir() and qa.resolve() == qa, 'QA must be an existing real directory inside this run')
    review = qa / 'Review'
    require(not review.exists() and not review.is_symlink(), 'Review output already exists; refusing overwrite')
    manifest = json.loads((out / 'manifest.json').read_text(encoding='utf-8-sig'))
    side = manifest.get('turn_side')
    require(side in ('left', 'right') and manifest.get('fps') == FPS, 'Unexpected side/FPS manifest')
    require(C.FPS == FPS and len(VIDEO_SOURCE_FRAMES) == 135, 'Unexpected review timing')
    sc = bpy.context.scene
    arm, mesh = C.objects()
    fixture_guard(sc, arm, mesh)
    return {'out': out, 'work': work, 'review': review, 'side': side, 'scene': sc, 'arm': arm, 'mesh': mesh,
            'lock': lock_witness(), 'files': files_witness(work), 'signature': C.signature(),
            'all_actions_signature': C.signature(action_names=C.ORIGINAL_ACTIONS + NEW_ACTIONS),
            'color': color_settings(sc), 'ffmpeg': executable(args.ffmpeg, 'ffmpeg'),
            'ffprobe': executable(args.ffprobe, 'ffprobe')}


def configure_render(sc):
    sc.render.engine = 'BLENDER_EEVEE'
    sc.eevee.taa_render_samples = SAMPLES
    sc.render.resolution_x = sc.render.resolution_y = SIZE
    sc.render.resolution_percentage = 100
    sc.render.pixel_aspect_x = sc.render.pixel_aspect_y = 1.0
    sc.render.fps, sc.render.fps_base = FPS, 1.0
    sc.frame_start, sc.frame_end, sc.frame_step = 1, 91, 1
    sc.render.use_compositing = sc.render.use_sequencer = False
    sc.render.use_overwrite = False
    sc.render.use_placeholder = False
    sc.render.use_file_extension = True
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGB'
    sc.render.image_settings.color_depth = '8'
    if hasattr(sc.render.image_settings, 'color_management'):
        sc.render.image_settings.color_management = 'FOLLOW_SCENE'
    # Disable output motion blur for frame-exact inspection, without changing color management.
    if hasattr(sc.render, 'use_motion_blur'):
        sc.render.use_motion_blur = False
    if hasattr(sc.eevee, 'use_motion_blur'):
        sc.eevee.use_motion_blur = False


def light_scene(sc, sx):
    world = bpy.data.worlds.new('QA_ReviewWorld')
    world.use_nodes = True
    background = next(n for n in world.node_tree.nodes if n.type == 'BACKGROUND')
    background.inputs[0].default_value = (.32, .33, .36, 1.0)
    background.inputs[1].default_value = .6
    sc.world = world
    specs = [('QA_Key', (sx * .35, -.35, .45), 40.0),
             ('QA_Rim', (-sx * .3, .4, .35), 25.0), ('QA_Fill', (0, -.5, .15), 10.0)]
    for name, location, energy in specs:
        data = bpy.data.lights.new(name, 'AREA')
        data.energy, data.size = energy, .3
        obj = bpy.data.objects.new(name, data)
        sc.collection.objects.link(obj)
        obj.location = location
        obj.rotation_euler = (Vector((0, 0, .09)) - Vector(location)).to_track_quat('-Z', 'Y').to_euler()


def motion_bounds(sc, mesh, owner):
    frames = []
    for frame in RENDER_FRAMES:
        check_lock(owner)
        sc.frame_set(frame)
        bpy.context.view_layer.update()
        evaluated = mesh.evaluated_get(bpy.context.evaluated_depsgraph_get())
        corners = [evaluated.matrix_world @ Vector(v) for v in evaluated.bound_box]
        require(len(corners) == 8 and all(math.isfinite(v) for p in corners for v in p), 'Invalid evaluated mesh bounds')
        require(max((a - b).length for a in corners for b in corners) > 1e-6, 'Collapsed evaluated bounds')
        frames.append((frame, corners))
    return frames


def fitted_camera(sc, name, location, target, frames):
    rotation = (target - location).to_track_quat('-Z', 'Y')
    local = [rotation.conjugated() @ (point - location) for _, corners in frames for point in corners]
    extent = max(max(abs(p.x), abs(p.y)) for p in local)
    depths = [-p.z for p in local]
    require(min(depths) > .0002 and math.isfinite(extent) and extent > 0, 'Camera lies inside/behind motion bounds')
    data = bpy.data.cameras.new('QA_' + name)
    data.type = 'ORTHO'
    data.ortho_scale = 2 * extent / (1 - 2 * MARGIN)
    data.shift_x = data.shift_y = 0.0
    data.clip_start = max(.0001, min(depths) * .5)
    data.clip_end = max(depths) + max(.1, max(depths) * .1)
    camera = bpy.data.objects.new('QA_' + name, data)
    sc.collection.objects.link(camera)
    camera.location = location
    camera.rotation_euler = rotation.to_euler()
    sc.camera = camera
    bpy.context.view_layer.update()
    projected = []
    for frame, corners in frames:
        for point in corners:
            p = world_to_camera_view(sc, camera, point)
            require(all(math.isfinite(v) for v in p), 'Invalid camera projection')
            require(MARGIN - 1e-6 <= p.x <= 1 - MARGIN + 1e-6 and
                    MARGIN - 1e-6 <= p.y <= 1 - MARGIN + 1e-6 and
                    data.clip_start < p.z < data.clip_end, 'Bounds crop at frame ' + str(frame))
            projected.append(tuple(p))
    return camera, {'name': name, 'location': list(location), 'target': list(target),
                    'rotation_quaternion_wxyz': list(rotation), 'type': 'ORTHO', 'ortho_scale': data.ortho_scale,
                    'clip_start': data.clip_start, 'clip_end': data.clip_end, 'margin_each_edge': MARGIN,
                    'checked_frames': 91, 'checked_corners': len(projected),
                    'screen_min': [min(p[i] for p in projected) for i in (0, 1)],
                    'screen_max': [max(p[i] for p in projected) for i in (0, 1)], 'fixed_camera': True}


def png_record(path):
    with path.open('rb') as stream:
        header = stream.read(24)
    require(len(header) == 24 and header[:8] == b'\x89PNG\r\n\x1a\n' and header[12:16] == b'IHDR', 'Invalid PNG: ' + str(path))
    require(struct.unpack('>II', header[16:24]) == (SIZE, SIZE), 'Wrong PNG dimensions: ' + str(path))
    return {'file': str(path), 'bytes': path.stat().st_size, 'sha256': C.sha(path)}


def command(args):
    # No shell interpolation and no visible helper window; every output path is owned by this run.
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    result = subprocess.run(args, shell=False, check=False, capture_output=True, text=True,
                            encoding='utf-8', errors='replace', timeout=600, creationflags=flags)
    require(result.returncode == 0, 'External media tool failed: ' + result.stderr[-5000:])
    return result.stdout


def ffmpeg_arguments(exe, frames, video):
    return [exe, '-n', '-hide_banner', '-loglevel', 'error', '-framerate', str(FPS), '-start_number', '1',
            '-i', str(frames / 'f%04d.png'), '-filter_complex', FILTER, '-map', '[v]', '-an', '-c:v', 'libx264',
            '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p', '-r', str(FPS), '-frames:v', '135',
            '-movflags', '+faststart', str(video)]


def validate_video(probe):
    streams = probe.get('streams', [])
    require(len(streams) == 1 and streams[0].get('codec_type') == 'video', 'Expected one video stream and no audio')
    video = streams[0]
    require(video.get('codec_name') == 'h264', 'Expected H.264 review video')
    require((video.get('width'), video.get('height')) == (SIZE, SIZE), 'Wrong video dimensions')
    require(Fraction(video['r_frame_rate']) == FPS and Fraction(video['avg_frame_rate']) == FPS, 'Video is not exact 30 fps')
    require(int(video['nb_read_frames']) == 135 and int(video['nb_frames']) == 135, 'Video must contain exactly 135 frames')
    require(Fraction(video['duration']) == Fraction(9, 2) and
            Fraction(probe['format']['duration']) == Fraction(9, 2), 'Video must be exactly 4.5 seconds')


def encode(ctx, frames, video):
    check_lock(ctx['lock'])
    require(not video.exists(), 'Refusing existing video: ' + str(video))
    command(ffmpeg_arguments(ctx['ffmpeg'], frames, video))
    require(video.is_file() and video.stat().st_size > 0, 'FFmpeg did not produce video')
    probe = json.loads(command([ctx['ffprobe'], '-v', 'error', '-count_frames', '-show_entries',
                               'stream=index,codec_type,codec_name,width,height,r_frame_rate,avg_frame_rate,nb_frames,nb_read_frames,duration:format=duration',
                               '-of', 'json', str(video)]))
    validate_video(probe)
    check_lock(ctx['lock'])
    return {'file': str(video), 'bytes': video.stat().st_size, 'sha256': C.sha(video), 'ffprobe': probe}


def postflight(ctx):
    checks = {}
    for name, getter, expected in (
        ('files_unchanged', lambda: files_witness(ctx['work']), ctx['files']),
        ('source_signature_unchanged', C.signature, ctx['signature']),
        ('all_action_data_unchanged', lambda: C.signature(action_names=C.ORIGINAL_ACTIONS + NEW_ACTIONS), ctx['all_actions_signature']),
        ('color_management_unchanged', lambda: color_settings(ctx['scene']), ctx['color']),
        ('lock_owner_unchanged', lock_witness, ctx['lock']),
    ):
        try:
            checks[name] = {'passed': getter() == expected}
        except Exception as error:
            checks[name] = {'passed': False, 'error': str(error)}
    return checks


def main():
    ctx = preflight(arguments())
    review = ctx['review']
    review.mkdir(exist_ok=False)
    report = {'success': False, 'engine': 'BLENDER_EEVEE', 'samples': SAMPLES, 'resolution': [SIZE, SIZE],
              'fps': FPS, 'render_source_frames': [1, 91], 'video_frames': 135, 'video_seconds': 4.5,
              'video_source_frame_order': list(VIDEO_SOURCE_FRAMES), 'audio': 'none', 'saved_blend': False,
              'source_files_before': ctx['files'], 'signature_before': ctx['signature'], 'color_management': ctx['color'],
              'ffmpeg': ctx['ffmpeg'], 'ffprobe': ctx['ffprobe'], 'outputs': [],
              'scope': 'Visual review evidence only; not numeric animation QA or user art approval.'}
    failure = None
    try:
        sc, arm, mesh = ctx['scene'], ctx['arm'], ctx['mesh']
        configure_render(sc)
        if not arm.animation_data:
            arm.animation_data_create()
        arm.animation_data.action = bpy.data.actions[ACTION]
        bounds = motion_bounds(sc, mesh, ctx['lock'])
        sx = 1.0 if ctx['side'] == 'left' else -1.0
        light_scene(sc, sx)
        target = Vector((0, -.01, .10))
        views = [('cam_A_turnside', Vector((sx * .30, -.38, .17))),
                 ('cam_B_gazeside', Vector((sx * .30, .36, .19)))]
        for name, location in views:
            camera, camera_report = fitted_camera(sc, name, location, target, bounds)
            frames = review / name
            frames.mkdir(exist_ok=False)
            row = {'camera': camera_report, 'frames': [], 'stills': []}
            report['outputs'].append(row)
            for frame in RENDER_FRAMES:
                check_lock(ctx['lock'])
                sc.frame_set(frame)
                bpy.context.view_layer.update()
                require(sc.camera == camera, 'Review camera was changed')
                frame_path = frames / ('f%04d.png' % frame)
                require(not frame_path.exists(), 'Refusing existing PNG: ' + str(frame_path))
                sc.render.filepath = str(frame_path)
                require(bpy.ops.render.render(write_still=True) == {'FINISHED'}, 'PNG render failed')
                row['frames'].append({'source_frame': frame, **png_record(frame_path)})
                print('ECAT_REVIEW_FRAME', name, frame, flush=True)
            for frame in STILLS:
                source = frames / ('f%04d.png' % frame)
                still = review / ('LookBackGaze_%s_f%03d.png' % (name, frame))
                with source.open('rb') as src, still.open('xb') as dst:
                    shutil.copyfileobj(src, dst)
                copied = png_record(still)
                require(copied['sha256'] == row['frames'][frame - 1]['sha256'], 'Still copy differs from rendered frame')
                row['stills'].append({'source_frame': frame, **copied})
            row['video'] = encode(ctx, frames, review / ('LookBackGaze_' + name + '.mp4'))
    except BaseException:
        failure = traceback.format_exc()
    finally:
        checks = postflight(ctx)
        report['preservation_checks'] = checks
        report['success'] = failure is None and all(value['passed'] for value in checks.values())
        report['error'] = failure
        with (review / 'review_manifest.json').open('x', encoding='utf-8') as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2)
    require(report['success'], 'Review failed; inspect new QA/Review/review_manifest.json. ' + (failure or 'Preservation mismatch'))
    print('ECAT_REVIEW_OK', review, flush=True)


if __name__ == '__main__':
    try:
        main()
    except BaseException:
        traceback.print_exc()
        print('ECAT_REVIEW_ERROR', flush=True)
        sys.exit(1)
