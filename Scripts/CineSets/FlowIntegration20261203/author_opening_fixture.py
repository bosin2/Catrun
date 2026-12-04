"""Isolated diagnostic assets for real media/Slate flow tests. Never wires production maps/menu.
Test pattern is explicitly NOT opening artwork, matched I6 or a deliverable cinematic.
"""
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback
import uuid
import unreal as u

PROJECT = Path(u.Paths.project_dir()).resolve()
RUN = Path(os.environ['CINESET_RUN']).resolve()
FIXTURE = PROJECT / 'Saved/AgentCollaboration/20261202/cccc/opening_media_fixture01'
DEST = '/Game/Developers/CodexFlowTests/Opening_' + uuid.uuid4().hex[:12]
sys.path.insert(0, str(PROJECT / 'Scripts/Menu'))
AS = u.EditorAssetLibrary
AT = u.AssetToolsHelpers.get_asset_tools()
ME = u.MaterialEditingLibrary
REPORT = {'kind': 'diagnostic_only_not_production_art', 'destination': DEST, 'ok': False}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def protected():
    paths = list((PROJECT / 'Content').rglob('*.umap'))
    paths += list((PROJECT / 'Config').glob('*.ini'))
    paths += list((PROJECT / 'Saved/SaveGames').rglob('*'))
    paths += [PROJECT / 'Content/UI/WBP_MainMenu.uasset', PROJECT / 'Content/Cinematics/LS_Tutorial.uasset']
    return {str(p): sha(p) for p in paths if p.is_file()}


before = protected()
try:
    # Installed engine toolset is disabled by default. Load only in this editor process.
    u.load_module('UMGToolSet')
    assert u.load_class(None, '/Script/UMGToolSet.UMGToolSet'), 'Installed UMG toolset module unavailable'
    from menu_graph import add, widgets, properties, compile_bp
    assert not AS.does_directory_exist(DEST)
    assert (PROJECT / 'Saved/ClaudeParallel/editor.lock/owner.txt').read_text().startswith('cine-sets cmd ' + RUN.name + ' pid=')
    assert sha(FIXTURE / 'DIAGNOSTIC_ONLY.mp4') == '0f9b75fc905dce2287a0aa75b5b828811ad0e5a348f43cb7909b615b67119e9f'
    source = AT.create_asset('MS_DIAGNOSTIC_ONLY', DEST, u.FileMediaSource, u.FileMediaSourceFactoryNew())
    source.set_file_path(str(FIXTURE / 'DIAGNOSTIC_ONLY.mp4'))
    source.set_editor_property('precache_file', True)
    media_texture = AT.create_asset('MT_DiagnosticDefault', DEST, u.MediaTexture, u.MediaTextureFactoryNew())
    media_texture.set_editor_property('new_style_output', True)
    material = AT.create_asset('M_UI_Movie', DEST, u.Material, u.MaterialFactoryNew())
    material.set_editor_property('material_domain', u.MaterialDomain.MD_UI)
    material.set_editor_property('blend_mode', u.BlendMode.BLEND_OPAQUE)
    sample = ME.create_material_expression(material, u.MaterialExpressionTextureSampleParameter2D, -300, 0)
    sample.set_editor_property('parameter_name', 'MediaTexture')
    sample.set_editor_property('texture', media_texture)
    sample.set_editor_property('sampler_type', u.MaterialSamplerType.SAMPLERTYPE_COLOR)
    assert ME.connect_material_property(sample, 'RGB', u.MaterialProperty.MP_EMISSIVE_COLOR)
    ME.recompile_material(material)
    task = u.AssetImportTask()
    for key, value in {'filename': str(FIXTURE / 'DIAGNOSTIC_ONLY.png'), 'destination_path': DEST,
                       'destination_name': 'T_DIAGNOSTIC_ONLY', 'automated': True,
                       'save': True, 'replace_existing': False}.items():
        task.set_editor_property(key, value)
    AT.import_asset_tasks([task])
    image = u.load_asset(DEST + '/T_DIAGNOSTIC_ONLY')
    assert image
    pointer = json.loads((PROJECT / 'Saved/CineSets20261202/watercolor_wipe_latest.json').read_text())
    wipe = u.load_asset(pointer['ui_material'])
    assert wipe
    settings = u.get_default_object(u.load_class(None, '/Script/UMGEditor.UMGEditorProjectSettings'))
    old_root = settings.get_editor_property('DefaultRootWidget')
    old_selector = settings.get_editor_property('bUseWidgetTemplateSelector')
    factory = u.WidgetBlueprintFactory()
    factory.set_editor_property('ParentClass', u.load_class(None, '/Script/Catrun.CatrunOpeningPlayerWidget'))
    try:
        settings.set_editor_property('DefaultRootWidget', u.CanvasPanel.static_class())
        settings.set_editor_property('bUseWidgetTemplateSelector', False)
        bp = AT.create_asset('WBP_OpeningDiagnostic', DEST, u.WidgetBlueprint, factory)
    finally:
        settings.set_editor_property('DefaultRootWidget', old_root)
        settings.set_editor_property('bUseWidgetTemplateSelector', old_selector)
    tree = widgets(bp)
    root = next(w for w in tree.values() if isinstance(w, u.CanvasPanel))
    for index, (cls, name) in enumerate(((u.Image, 'MovieImage'), (u.CatrunWatercolorTransitionWidget, 'MenuReveal'))):
        child = add(bp, cls, name, root, True)
        properties(child.get_editor_property('slot'), layout_data=u.AnchorData(
            offsets=u.Margin(0, 0, 0, 0), anchors=u.Anchors(minimum=u.Vector2D(0, 0), maximum=u.Vector2D(1, 1)),
            alignment=u.Vector2D(0, 0)), z_order=index, auto_size=False)
    compile_bp(bp)
    cls = u.BlueprintEditorLibrary.generated_class(bp)
    defaults = u.get_default_object(cls)
    for key, value in {'OpeningSource': source, 'MovieMaterial': material, 'MenuMatchedImage': image,
                       'WipeMaterial': wipe, 'RevealSeconds': .8, 'MenuFadeSeconds': .4}.items():
        defaults.set_editor_property(key, value)
    compile_bp(bp)
    for asset in (source, media_texture, material, bp):
        assert AS.save_loaded_asset(asset, only_if_is_dirty=False)
    REPORT.update(ok=True, widget_class=u.BlueprintEditorLibrary.generated_class(bp).get_path_name(),
                  source=source.get_path_name(), material=material.get_path_name(),
                  fixture_video_sha256=sha(FIXTURE / 'DIAGNOSTIC_ONLY.mp4'), production_wiring=False)
except Exception:
    REPORT['error'] = traceback.format_exc()
    raise
finally:
    REPORT['protected_before'] = before
    REPORT['protected_after'] = protected()
    REPORT['protected_unchanged'] = REPORT['protected_after'] == before
    REPORT['ok'] = REPORT['ok'] and REPORT['protected_unchanged']
    (RUN / 'opening_fixture.json').write_text(json.dumps(REPORT, indent=2), encoding='utf8')
    print('OPENING_DIAGNOSTIC_AUTHOR', REPORT['ok'])
    if REPORT['ok']:
        (PROJECT / 'Saved/AgentCollaboration/20261202/cccc/opening_fixture_pointer.json').write_text(
            json.dumps({'author_report': str(RUN / 'opening_fixture.json')}, indent=2), encoding='utf8')
    if not REPORT['protected_unchanged']:
        raise RuntimeError('Protected files changed')
