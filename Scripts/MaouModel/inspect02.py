import bpy, bmesh, sys, os, json
sys.path.insert(0, os.path.dirname(__file__))
from common import *
from mathutils import Vector

bpy.ops.wm.open_mainfile(filepath=os.path.join(BLEND_DIR, "Maou_00_BaseImport.blend"))
OUT = os.path.join(ROOT, r"Saved\MaouModel\inspect02")
body = bpy.data.objects["Body"]; face = bpy.data.objects["Face"]
rep = {}
for ob in (body, face):
    me = ob.data
    cnt = {}
    for p in me.polygons:
        m = me.materials[p.material_index].name
        cnt.setdefault(m, [0, [1e9, -1e9]])
        cnt[m][0] += 1
        z = (ob.matrix_world @ p.center).z
        cnt[m][1][0] = min(cnt[m][1][0], z); cnt[m][1][1] = max(cnt[m][1][1], z)
    rep[ob.name] = cnt
# 얼굴 스킨 중 |x|>0.085 (귀 후보) 정점 수
fw = face.matrix_world
ear = [v.index for v in face.data.vertices if abs((fw @ v.co).x) > 0.085]
rep["ear_candidate_verts"] = len(ear)
arm = bpy.data.objects["Armature"]
rep["bones"] = [b.name for b in arm.data.bones]
json.dump(rep, open(os.path.join(OUT, "rep.json") if os.makedirs(OUT, exist_ok=True) is None else "", "w"), indent=1)

# 옷 제거 미리보기
bm = bmesh.new(); bm.from_mesh(body.data)
kill = [f for f in bm.faces if "CLOTH" in body.data.materials[f.material_index].name]
bmesh.ops.delete(bm, geom=kill, context='FACES')
bm.to_mesh(body.data); bm.free()
bpy.data.objects["Hair001"].hide_render = True
setup_render()
render_views(OUT, {"front": 0, "side": 90})
render_closeup(os.path.join(OUT, "head_side.png"), Vector((0, 0, 1.52)), 0.4, ang=60)
