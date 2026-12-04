"""Author the reusable watercolor wipe UI material (+ its numeric probe twin) in a NEW run folder. 2026-12-02, Claude.
Root only, under the editor lock:
  run.ps1 -Mode cmd -Script author_watercolor_wipe.py -Label wipe_author01
Creates /Game/UI/Transitions/CodexClaude_20261202/Run_<stamp>_<uuid8>/:
  M_UI_WatercolorWipe            (Domain UI, translucent; the asset widgets will use via a MID)
  M_WatercolorWipe_PreviewProbe  (Surface unlit twin, same HLSL; only for film_watercolor_wipe.py checks)
  T_WatercolorWipe_PreviewSource (optional; an existing D1 field screenshot imported ONLY as a preview picture)
Touches no existing asset/map/BP/WBP. Refuses if the run folder exists. Reports existing UI-domain / wipe-like
materials (duplicate check). Writes <run>/wipe_author_report.json and Saved/CineSets20261202/watercolor_wipe_latest.json
(pointer for the film script). Report always written; errors re-raise.
"""
import json
import os
import sys
import time
import traceback
import uuid
from pathlib import Path

import unreal as u

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'WatercolorWipe20261202'))
import wipe_graph as wg  # noqa: E402

RUN = Path(os.environ['CINESET_RUN']); RUN.mkdir(parents=True, exist_ok=True)
PROJECT = Path(u.Paths.project_dir()).resolve()
RUN_ID = time.strftime('%Y%m%d_%H%M%S') + '_' + uuid.uuid4().hex[:8]
ROOT = f'/Game/UI/Transitions/CodexClaude_20261202/Run_{RUN_ID}'
PREVIEW_PNG = PROJECT / 'Saved/CineSets20261202/atmo_preview01/shots/D1__CAM_EA_FieldDay_CatByRock.png'
EAL = u.EditorAssetLibrary
AT = u.AssetToolsHelpers.get_asset_tools()
MEL = u.MaterialEditingLibrary
report = {'run_id': RUN_ID, 'root': ROOT}


def duplicate_scan():
    reg = u.AssetRegistryHelpers.get_asset_registry()
    flt = u.ARFilter(class_paths=[u.TopLevelAssetPath('/Script/Engine', 'Material')], package_paths=['/Game'], recursive_paths=True)
    ui, named = [], []
    for ad in reg.get_assets(flt):
        name = str(ad.asset_name); path = str(ad.package_name)
        if any(k in name.lower() for k in ('wipe', 'watercolor', 'dissolve', 'transition', 'reveal')):
            named.append(path)
        if path.startswith('/Game/UI'):
            try:
                m = u.load_asset(path)
                if m and m.get_editor_property('material_domain') == u.MaterialDomain.MD_UI:
                    ui.append(path)
            except Exception:
                pass
    return {'ui_domain_materials_in_/Game/UI': sorted(ui), 'wipe_like_named_materials': sorted(named)}


def new_material(name, probe):
    path = f'{ROOT}/{name}'
    assert not EAL.does_asset_exist(path), path
    m = AT.create_asset(name, ROOT, u.Material, u.MaterialFactoryNew())
    assert m, path
    wg.build(m, probe)
    MEL.recompile_material(m)
    assert EAL.save_asset(path, only_if_is_dirty=False), path
    f = PROJECT / ('Content/' + path[len('/Game/'):] + '.uasset')
    assert f.is_file() and f.stat().st_size > 0, f
    return m, path


def import_preview():
    if not PREVIEW_PNG.is_file():
        return None
    t = u.AssetImportTask()
    t.set_editor_property('filename', str(PREVIEW_PNG)); t.set_editor_property('destination_path', ROOT)
    t.set_editor_property('destination_name', 'T_WatercolorWipe_PreviewSource')
    t.set_editor_property('automated', True); t.set_editor_property('save', True); t.set_editor_property('replace_existing', False)
    AT.import_asset_tasks([t])
    path = f'{ROOT}/T_WatercolorWipe_PreviewSource'
    return path if EAL.does_asset_exist(path) else None


def main():
    report['duplicates'] = duplicate_scan()
    assert not EAL.does_directory_exist(ROOT), ROOT
    assert EAL.does_asset_exist(wg.DEFAULT_IMAGE), wg.DEFAULT_IMAGE
    ui, ui_path = new_material('M_UI_WatercolorWipe', False)
    pr, pr_path = new_material('M_WatercolorWipe_PreviewProbe', True)
    report['ui_material'] = ui_path; report['probe_material'] = pr_path
    report['ui_domain'] = str(ui.get_editor_property('material_domain'))
    report['ui_blend'] = str(ui.get_editor_property('blend_mode'))
    assert ui.get_editor_property('material_domain') == u.MaterialDomain.MD_UI
    report['scalar_params'] = sorted(str(n) for n in MEL.get_scalar_parameter_names(ui))
    report['vector_params'] = sorted(str(n) for n in MEL.get_vector_parameter_names(ui))
    report['texture_params'] = sorted(str(n) for n in MEL.get_texture_parameter_names(ui))
    for n in list(wg.PARAMS) :
        assert n in report['scalar_params'], n
    assert 'EdgeColor' in report['vector_params'] and 'Image' in report['texture_params']
    report['preview_texture'] = import_preview()
    report['ok'] = True
    pointer = PROJECT / 'Saved/CineSets20261202/watercolor_wipe_latest.json'
    pointer.write_text(json.dumps({'run_id': RUN_ID, 'ui_material': ui_path, 'probe_material': pr_path,
                                   'preview_texture': report['preview_texture'], 'author_report': str(RUN / 'wipe_author_report.json')},
                                  indent=1), encoding='utf8')


try:
    main()
    print('CINESET_WIPE_AUTHOR_OK', RUN_ID)
except Exception:
    report['error'] = traceback.format_exc()
    print('CINESET_WIPE_AUTHOR_FAIL', report['error'])
    raise
finally:
    (RUN / 'wipe_author_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str), encoding='utf8')
