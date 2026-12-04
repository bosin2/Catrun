import os, json, unreal as u
from pathlib import Path
out = {}
for n in dir(u):
    if 'GeometryScript' in n and ('Library' in n or n.startswith('GeometryScript_')):
        c = getattr(u, n)
        out[n] = [m for m in dir(c) if not m.startswith('_') and m not in ('cast','get_class','get_default_object','static_class','get_editor_property','set_editor_property','get_fname','get_full_name','get_name','get_outer','get_outermost','get_path_name','get_typed_outer','get_world','is_package_external','modify','rename','call_method','set_editor_properties','export_text','import_text')]
Path(os.environ['CINESET_RUN'], 'gs.json').write_text(json.dumps(out, indent=0))
print('CINESET_GS_OK', len(out))
